from __future__ import annotations

import asyncio
import os
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands

from main import EXTENSIONS, MimiBot
from src.cogs.admin import (
    AnnouncementError,
    AnnouncementModal,
    build_announcement_payload,
    parse_prefix_say_raw,
)
from src.config.config import AIConfig, BotConfig, _resolve_prefix, config, validate_config
from src.config.personality import MIMI_SYSTEM_PROMPT
from src.config.voice_ranks import VOICE_MILESTONES, get_rank_progress
from src.database.db import init_database
from src.database.repositories.voice_repo import voice_repo
from src.services.ai_service import AIService, SYSTEM_PROMPT, _extract_ai_text, split_discord_message
from src.utils.embed_builder import (
    COLORS,
    FOOTER_TEXT,
    confirmation_embed,
    error_embed,
    help_embed,
    info_embed,
    server_info_embed,
    success_embed,
    user_info_embed,
    warning_embed,
    welcome_embed,
)
from src.utils.time_utils import (
    format_birthday,
    format_seconds,
    is_valid_birthday,
    parse_birthday_input,
    parse_duration,
)


def _make_fake_typing() -> MagicMock:
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=None)
    cm.__aexit__ = AsyncMock(return_value=None)
    return cm


def _make_mock_member(
    is_admin: bool = True,
    user_id: int = 1001,
    bot: bool = False,
    name: str = "TestUser",
    guild: MagicMock | None = None,
) -> MagicMock:
    member = MagicMock(spec=discord.Member)
    member.id = user_id
    member.bot = bot
    member.name = name
    member.display_name = name
    member.nick = None
    member.mention = f"<@{user_id}>"
    member.guild = guild
    member.guild_permissions = discord.Permissions(administrator=is_admin)
    member.created_at = discord.utils.snowflake_time(123456789012345678)
    member.joined_at = discord.utils.snowflake_time(123456789012345678)
    top_role = MagicMock(spec=discord.Role)
    top_role.id = 777
    top_role.mention = "<@&777>"
    member.top_role = top_role
    member.roles = [top_role]
    avatar = MagicMock()
    avatar.url = "https://cdn.discordapp.com/embed/avatars/0.png"
    avatar.with_size = MagicMock(return_value=avatar)
    member.display_avatar = avatar
    member.__str__ = MagicMock(return_value=f"{name}#0001")
    return member


def _make_mock_role(
    role_id: int,
    guild: MagicMock,
    name: str = "Announcements",
    mentionable: bool = True,
    is_default: bool = False,
) -> MagicMock:
    role = MagicMock(spec=discord.Role)
    role.id = role_id
    role.name = name
    role.guild = guild
    role.mention = f"<@&{role_id}>"
    role.mentionable = mentionable
    role.is_default = MagicMock(return_value=is_default)
    return role


def _make_mock_text_channel(
    channel_id: int,
    guild: MagicMock,
    name: str = "announcements",
    can_view: bool = True,
    can_send: bool = True,
    can_mention_everyone: bool = True,
) -> MagicMock:
    channel = MagicMock(spec=discord.TextChannel)
    channel.id = channel_id
    channel.name = name
    channel.mention = f"#{name}"
    channel.guild = guild
    channel.permissions_for = MagicMock(
        return_value=discord.Permissions(
            view_channel=can_view,
            send_messages=can_send,
            mention_everyone=can_mention_everyone,
        )
    )
    channel.send = AsyncMock()
    return channel


class TestMimiBot(unittest.TestCase):
    # --- Config & Prefix Migration Tests ---

    def test_config_prefix_is_exclusively_gt(self) -> None:
        validate_config()
        self.assertTrue(bool(config.token))
        self.assertEqual(config.prefix, ">")
        self.assertTrue(bool(config.ai.account_id))
        self.assertTrue(bool(config.ai.auth_token))
        self.assertEqual(config.ai.model, "@cf/zai-org/glm-4.7-flash")
        self.assertIsNotNone(ZoneInfo(config.birthday.timezone))

        # Legacy '?' prefix must be rejected even if present in environment
        with patch.dict(os.environ, {"PREFIX": "?"}):
            self.assertEqual(_resolve_prefix(), ">")
        with patch.dict(os.environ, {"PREFIX": ""}):
            self.assertEqual(_resolve_prefix(), ">")

    def test_prefix_routing_and_bot_ignoring(self) -> None:
        async def _check() -> None:
            bot = MimiBot()
            await bot.setup_hook()
            try:
                guild = MagicMock(spec=discord.Guild)
                guild.id = 111111111111111111
                human = _make_mock_member(is_admin=False, guild=guild)
                other_bot = _make_mock_member(is_admin=False, bot=True, user_id=2002, guild=guild)
                bot_user = MagicMock()
                bot_user.id = 999999999999999999

                # >ping, >help, >say resolve; ?ping and m!ping do NOT resolve
                with patch.object(MimiBot, "user", new=bot_user):
                    for content, expected_cmd in [
                        (">ping", "ping"),
                        (">help", "help"),
                        (">say 123456789012345678 hi", "say"),
                        ("?ping", None),
                        ("m!ping", None),
                    ]:
                        msg = MagicMock(spec=discord.Message)
                        msg.content = content
                        msg.author = human
                        msg.guild = guild
                        msg.channel = MagicMock()
                        ctx = await bot.get_context(msg)
                        actual_name = ctx.command.name if ctx.command else None
                        self.assertEqual(actual_name, expected_cmd, f"Failed for {content!r}")

                # Messages from other bots are completely ignored in on_message
                with patch.object(bot, "process_commands", new_callable=AsyncMock) as mock_proc:
                    bot_msg = MagicMock(spec=discord.Message)
                    bot_msg.id = 99001
                    bot_msg.author = other_bot
                    bot_msg.guild = guild
                    bot_msg.mentions = []
                    bot_msg.content = ">ping"
                    await bot.on_message(bot_msg)
                    mock_proc.assert_not_awaited()
            finally:
                await bot.close()

        asyncio.run(_check())

    # --- Slash Commands & Sync Tests ---

    def test_slash_commands_registered_without_duplicates_and_sync(self) -> None:
        async def _check() -> None:
            bot = MimiBot()
            await bot.setup_hook()
            try:
                self.assertEqual(len(bot.extensions), len(EXTENSIONS))

                # Prefix commands
                expected_prefix = {
                    "help", "ping", "avatar", "serverinfo", "userinfo",
                    "birthday", "setupvoice", "voicetime", "voicerank", "voicetop",
                    "ticketpanel", "ticket",
                    "warn", "warnings", "clearwarnings", "timeout", "untimeout",
                    "kick", "ban", "unban", "purge", "say",
                }
                loaded_prefix = {c.name for c in bot.commands}
                self.assertTrue(expected_prefix.issubset(loaded_prefix), f"Missing: {expected_prefix - loaded_prefix}")

                # Slash commands (no duplicates)
                app_cmds = bot.tree.get_commands()
                app_names = [c.name for c in app_cmds]
                self.assertEqual(len(app_names), len(set(app_names)), "Duplicate slash commands registered!")
                for required_slash in ("ping", "help", "say", "serverinfo", "userinfo", "avatar", "birthday", "voicetime", "voicetop", "ticketpanel", "warn"):
                    self.assertIn(required_slash, app_names)

                # Inspect /say slash command signature, choices, and admin restriction
                say_slash = bot.tree.get_command("say")
                self.assertIsInstance(say_slash, app_commands.Command)
                assert isinstance(say_slash, app_commands.Command)
                self.assertTrue(say_slash.default_permissions and say_slash.default_permissions.administrator)
                param_map = {p.name: p for p in say_slash.parameters}
                self.assertEqual(list(param_map.keys()), ["channel", "mention_type", "message", "role", "user"])
                self.assertEqual([c.name for c in param_map["mention_type"].choices], ["None", "Everyone", "Role", "User"])
                self.assertEqual(param_map["role"].type, discord.AppCommandOptionType.role)
                self.assertEqual(param_map["user"].type, discord.AppCommandOptionType.user)

                # Test global sync path
                with patch.object(bot.tree, "sync", new_callable=AsyncMock, return_value=["ok"]) as mock_sync:
                    synced = await bot.sync_command_tree()
                    self.assertEqual(synced, ["ok"])
                    mock_sync.assert_awaited_once_with()

                # Test guild sync path during dev
                bot._tree_synced = False
                dev_cfg = BotConfig(
                    token=config.token,
                    prefix=config.prefix,
                    sync_guild_id=123456789012345678,
                    channels=config.channels,
                    birthday=config.birthday,
                    tickets=config.tickets,
                    ai=config.ai,
                )
                with (
                    patch("main.config", dev_cfg),
                    patch.object(bot.tree, "copy_global_to") as mock_copy,
                    patch.object(bot.tree, "sync", new_callable=AsyncMock, return_value=["g_ok"]) as mock_sync,
                ):
                    synced = await bot.sync_command_tree()
                    self.assertEqual(synced, ["g_ok"])
                    mock_copy.assert_called_once()
                    mock_sync.assert_awaited_once()

                # Test sync failure handled gracefully (no crash)
                bot._tree_synced = False
                with patch.object(bot.tree, "sync", new_callable=AsyncMock, side_effect=discord.HTTPException(MagicMock(status=500), "fail")):
                    synced = await bot.sync_command_tree()
                    self.assertEqual(synced, [])
            finally:
                await bot.close()

        asyncio.run(_check())

    # --- Announcement System Tests (Prefix & Slash) ---

    def test_prefix_announcement_multiline_and_mentions(self) -> None:
        christmas_body = (
            "🎄✨ Merry Christmas, Pookies! ❤️🎅🏻\n\n"
            "May your Christmas be filled with **warm hugs**, *sweet smiles*, and https://example.com ☃️💗🎁\n\n"
            "Stay cute, stay happy! 🥹💕\n\n"
            "Merry Christmas, pookies!! 🎄❤️✨"
        )

        # Everyone multi-paragraph announcement
        parsed = parse_prefix_say_raw(f" 123456789012345678 --everyone\n{christmas_body}")
        self.assertEqual(parsed.channel_id, 123456789012345678)
        self.assertEqual(parsed.mention_type, "everyone")
        self.assertEqual(parsed.body, christmas_body)

        final_text, allowed = build_announcement_payload(parsed.body, "everyone")
        self.assertTrue(final_text.startswith("@everyone\n\n🎄✨ Merry Christmas"))
        self.assertIn("\n\nMay your Christmas", final_text)
        self.assertIn("\n\nStay cute", final_text)
        self.assertTrue(allowed.everyone)
        self.assertFalse(allowed.roles)
        self.assertFalse(allowed.users)

        # No mention disables embedded @everyone pings
        no_ping_text, no_ping_allowed = build_announcement_payload("Hello @everyone!", "none")
        self.assertEqual(no_ping_text, "Hello @everyone!")
        self.assertFalse(no_ping_allowed.everyone)
        self.assertFalse(no_ping_allowed.roles)
        self.assertFalse(no_ping_allowed.users)

        # Role mention enables ONLY the selected role
        guild = MagicMock(spec=discord.Guild)
        guild.id = 111
        role = _make_mock_role(555555555555555555, guild, name="VIP")
        role_text, role_allowed = build_announcement_payload("Line 1\n\nLine 2", "role", role=role)
        self.assertEqual(role_text, f"{role.mention}\n\nLine 1\n\nLine 2")
        self.assertEqual(role_allowed.roles, [role])
        self.assertFalse(role_allowed.everyone)
        self.assertFalse(role_allowed.users)

        # User mention enables ONLY the selected user
        member = _make_mock_member(is_admin=False, user_id=666666666666666666, guild=guild)
        user_text, user_allowed = build_announcement_payload("Congrats!", "user", user=member)
        self.assertEqual(user_text, f"{member.mention}\n\nCongrats!")
        self.assertEqual(user_allowed.users, [member])
        self.assertFalse(user_allowed.everyone)
        self.assertFalse(user_allowed.roles)

        # Conflicting & oversized cases raise AnnouncementError
        with self.assertRaises(AnnouncementError):
            build_announcement_payload("Hi", "role", role=None)
        with self.assertRaises(AnnouncementError):
            build_announcement_payload("Hi", "user", user=None)
        with self.assertRaises(AnnouncementError):
            build_announcement_payload("Hi", "none", role=role)
        with self.assertRaises(AnnouncementError):
            build_announcement_payload("Hi", "role", role=role, user=member)
        with self.assertRaises(AnnouncementError):
            build_announcement_payload("a" * 2001, "none")

    def test_say_slash_and_prefix_security_and_delivery(self) -> None:
        async def _check() -> None:
            bot = MimiBot()
            await bot.setup_hook()
            try:
                cog = bot.get_cog("admin")
                assert cog is not None
                say_prefix = bot.get_command("say")
                say_slash = bot.tree.get_command("say")
                assert say_prefix is not None and isinstance(say_slash, app_commands.Command)

                guild = MagicMock(spec=discord.Guild)
                guild.id = 111111111111111111
                guild.name = "TechyHub"
                guild.me = _make_mock_member(is_admin=False, user_id=999, guild=guild)

                other_guild = MagicMock(spec=discord.Guild)
                other_guild.id = 222222222222222222

                ann_chan_id = 123456789012345678
                ann_chan = _make_mock_text_channel(ann_chan_id, guild, name="announcements")
                no_perm_chan = _make_mock_text_channel(123456789012345679, guild, name="locked", can_send=False)
                other_chan = _make_mock_text_channel(123456789012345680, other_guild, name="other")
                role = _make_mock_role(444444444444444444, guild, name="Members")
                target_user = _make_mock_member(is_admin=False, user_id=555555555555555555, guild=guild)
                admin_user = _make_mock_member(is_admin=True, user_id=1001, guild=guild)
                regular_user = _make_mock_member(is_admin=False, user_id=1002, guild=guild)

                guild.get_channel_or_thread = MagicMock(
                    side_effect=lambda cid: {ann_chan.id: ann_chan, no_perm_chan.id: no_perm_chan}.get(cid)
                )
                guild.fetch_channel = AsyncMock(side_effect=discord.NotFound(MagicMock(status=404), "not found"))
                guild.get_role = MagicMock(side_effect=lambda rid: role if rid == role.id else None)
                guild.get_member = MagicMock(side_effect=lambda uid: target_user if uid == target_user.id else None)

                # 1. Slash /say with Everyone mention delivers cleanly
                inter_ok = MagicMock(spec=discord.Interaction)
                inter_ok.guild = guild
                inter_ok.user = admin_user
                inter_ok.response = MagicMock()
                inter_ok.response.send_message = AsyncMock()
                inter_ok.response.send_modal = AsyncMock()

                await say_slash.callback(
                    cog,
                    inter_ok,
                    channel=ann_chan,
                    mention_type=app_commands.Choice(name="Everyone", value="everyone"),
                    message="Paragraph 1\n\nParagraph 2 🎄",
                    role=None,
                    user=None,
                )
                ann_chan.send.assert_awaited_once()
                sent_body, sent_kw = ann_chan.send.await_args
                self.assertEqual(sent_body[0], "@everyone\n\nParagraph 1\n\nParagraph 2 🎄")
                self.assertTrue(sent_kw["allowed_mentions"].everyone)
                self.assertIn("Announcement successfully sent", inter_ok.response.send_message.await_args.kwargs["embed"].description)

                # 2. Slash /say without inline message opens multi-line AnnouncementModal
                inter_modal = MagicMock(spec=discord.Interaction)
                inter_modal.guild = guild
                inter_modal.user = admin_user
                inter_modal.response = MagicMock()
                inter_modal.response.send_modal = AsyncMock()
                inter_modal.response.send_message = AsyncMock()
                await say_slash.callback(
                    cog,
                    inter_modal,
                    channel=ann_chan,
                    mention_type=app_commands.Choice(name="Role", value="role"),
                    message=None,
                    role=role,
                    user=None,
                )
                inter_modal.response.send_modal.assert_awaited_once()
                opened_modal = inter_modal.response.send_modal.await_args.args[0]
                self.assertIsInstance(opened_modal, discord.ui.Modal)
                self.assertEqual(type(opened_modal).__name__, "AnnouncementModal")

                # 3. Slash /say rejects wrong-server channel & unauthorized user
                inter_other = MagicMock(spec=discord.Interaction)
                inter_other.guild = guild
                inter_other.user = admin_user
                inter_other.response = MagicMock()
                inter_other.response.send_message = AsyncMock()
                await say_slash.callback(
                    cog,
                    inter_other,
                    channel=other_chan,
                    mention_type=app_commands.Choice(name="None", value="none"),
                    message="Hello",
                )
                other_chan.send.assert_not_awaited()
                self.assertIn("Invalid Target Server", inter_other.response.send_message.await_args.kwargs["embed"].title)

                inter_unauth = MagicMock(spec=discord.Interaction)
                inter_unauth.guild = guild
                inter_unauth.user = regular_user
                inter_unauth.response = MagicMock()
                inter_unauth.response.send_message = AsyncMock()
                await say_slash.callback(
                    cog,
                    inter_unauth,
                    channel=ann_chan,
                    mention_type=app_commands.Choice(name="None", value="none"),
                    message="Sneaky",
                )
                self.assertIn("Permission Denied", inter_unauth.response.send_message.await_args.kwargs["embed"].title)

                # 4. Prefix >say multi-line with --role delivers cleanly
                ann_chan.send.reset_mock()
                ctx = MagicMock(spec=commands.Context)
                ctx.bot = bot
                ctx.command = say_prefix
                ctx.guild = guild
                ctx.author = admin_user
                ctx.permissions = admin_user.guild_permissions
                ctx.prefix = ">"
                ctx.invoked_with = "say"
                ctx.message = MagicMock()
                ctx.message.content = f">say {ann_chan.id} --role {role.id}\nLine 1\n\nLine 2 ✨"
                ctx.reply = AsyncMock()
                self.assertTrue(await say_prefix.can_run(ctx))
                await say_prefix.callback(cog, ctx)
                ann_chan.send.assert_awaited_once()
                self.assertEqual(ann_chan.send.await_args.args[0], f"{role.mention}\n\nLine 1\n\nLine 2 ✨")

                # 5. Prefix >say blocked for non-admin
                ctx_reg = MagicMock(spec=commands.Context)
                ctx_reg.bot = bot
                ctx_reg.command = say_prefix
                ctx_reg.guild = guild
                ctx_reg.author = regular_user
                ctx_reg.permissions = regular_user.guild_permissions
                ctx_reg.reply = AsyncMock()
                with self.assertRaises(commands.MissingPermissions):
                    await say_prefix.can_run(ctx_reg)

                # 6. Prefix >say with no bot permission in channel -> helpful error
                ctx_noperm = MagicMock(spec=commands.Context)
                ctx_noperm.bot = bot
                ctx_noperm.guild = guild
                ctx_noperm.author = admin_user
                ctx_noperm.prefix = ">"
                ctx_noperm.invoked_with = "say"
                ctx_noperm.message = MagicMock()
                ctx_noperm.message.content = f">say {no_perm_chan.id}\nHello!"
                ctx_noperm.reply = AsyncMock()
                await say_prefix.callback(cog, ctx_noperm)
                no_perm_chan.send.assert_not_awaited()
                self.assertIn("Missing Bot Permission", ctx_noperm.reply.await_args.kwargs["embed"].title)
            finally:
                await bot.close()

        asyncio.run(_check())

    # --- AI Tests ---

    def test_prerecorded_mention_module_removed_and_ai_only_routing(self) -> None:
        mention_chat_path = Path(__file__).resolve().parents[1] / "src" / "services" / "mention_chat.py"
        self.assertFalse(mention_chat_path.exists())

        async def _check() -> None:
            bot = MimiBot()
            bot_user = MagicMock()
            bot_user.id = 999999999999999999
            guild = MagicMock(spec=discord.Guild)
            guild.id = 111111111111111111
            author = _make_mock_member(is_admin=False, guild=guild)

            with (
                patch.object(MimiBot, "user", new=bot_user),
                patch("main.ai_service.ask", new_callable=AsyncMock, return_value="Hello from GLM-4.7-Flash!") as mock_ask,
                patch.object(bot, "process_commands", new_callable=AsyncMock) as mock_proc,
            ):
                for idx, prompt in enumerate(["hi", "hello", "How are you?", "tell me a joke"], start=1):
                    msg = MagicMock(spec=discord.Message)
                    msg.id = 7000 + idx
                    msg.author = author
                    msg.guild = guild
                    msg.mentions = [bot_user]
                    msg.content = f"<@{bot_user.id}> {prompt}"
                    msg.channel = MagicMock()
                    msg.channel.typing = MagicMock(return_value=_make_fake_typing())
                    msg.channel.send = AsyncMock()
                    msg.reply = AsyncMock()

                    await bot.on_message(msg)
                    mock_ask.assert_awaited_with(prompt, bot_id=bot_user.id)
                    # AI replies are sent as natural Markdown content, not inside large embeds
                    self.assertEqual(msg.reply.await_args.kwargs["content"], "Hello from GLM-4.7-Flash!")
                    self.assertNotIn("embed", msg.reply.await_args.kwargs)

                # Empty mention -> silent
                mock_ask.reset_mock()
                empty_msg = MagicMock(spec=discord.Message)
                empty_msg.id = 7100
                empty_msg.author = author
                empty_msg.guild = guild
                empty_msg.mentions = [bot_user]
                empty_msg.content = f"<@{bot_user.id}>"
                empty_msg.channel = MagicMock()
                empty_msg.reply = AsyncMock()
                await bot.on_message(empty_msg)
                mock_ask.assert_not_awaited()
                empty_msg.reply.assert_not_awaited()

                # Ordinary message -> no AI call
                ord_msg = MagicMock(spec=discord.Message)
                ord_msg.id = 7101
                ord_msg.author = author
                ord_msg.guild = guild
                ord_msg.mentions = []
                ord_msg.content = "Hello everyone!"
                ord_msg.channel = MagicMock()
                ord_msg.reply = AsyncMock()
                await bot.on_message(ord_msg)
                mock_ask.assert_not_awaited()
                mock_proc.assert_awaited_once_with(ord_msg)

            await bot.close()

        asyncio.run(_check())

    def test_ai_splitter_parser_and_credentials(self) -> None:
        self.assertEqual(split_discord_message("hello"), ["hello"])
        code = "```python\n" + ("print('hello world')\n" * 150) + "```"
        parts = split_discord_message(code)
        self.assertGreater(len(parts), 1)
        for part in parts:
            self.assertLessEqual(len(part), 2000)
            self.assertEqual(part.count("```") % 2, 0)

        self.assertEqual(_extract_ai_text({"result": {"response": "hi there"}}), "hi there")
        self.assertEqual(
            _extract_ai_text({"result": {"choices": [{"message": {"content": "from choices"}}]}}),
            "from choices",
        )
        self.assertIsNone(_extract_ai_text({"result": {}}))

        async def _check_creds() -> None:
            svc = AIService()
            no_acc = BotConfig(
                token=config.token,
                prefix=config.prefix,
                sync_guild_id=None,
                channels=config.channels,
                birthday=config.birthday,
                tickets=config.tickets,
                ai=AIConfig(account_id="", auth_token="tok", model="m"),
            )
            with patch("src.services.ai_service.config", no_acc):
                self.assertIn("Account ID", await svc.ask("hello"))
            await svc.close()

        asyncio.run(_check_creds())

    def test_mimi_personality_prompt_used_in_requests(self) -> None:
        self.assertEqual(SYSTEM_PROMPT, MIMI_SYSTEM_PROMPT)
        for marker in ("Mimi", ":3", ">w<", "♡", "💗", "```python"):
            self.assertIn(marker, MIMI_SYSTEM_PROMPT)

        async def _check_payload() -> None:
            svc = AIService()
            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.json = AsyncMock(return_value={"success": True, "result": {"response": "Hiiii!! 💗 :3"}})
            mock_cm = MagicMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_resp)
            mock_cm.__aexit__ = AsyncMock(return_value=None)
            mock_session = MagicMock()
            mock_session.closed = False
            mock_session.post = MagicMock(return_value=mock_cm)
            mock_session.close = AsyncMock()

            svc._session = mock_session
            reply = await svc.ask("hiiii")
            self.assertEqual(reply, "Hiiii!! 💗 :3")
            sent_payload = mock_session.post.call_args.kwargs["json"]
            self.assertEqual(sent_payload["messages"][0]["role"], "system")
            self.assertEqual(sent_payload["messages"][0]["content"], MIMI_SYSTEM_PROMPT)
            self.assertEqual(sent_payload["messages"][1], {"role": "user", "content": "hiiii"})
            await svc.close()

        asyncio.run(_check_payload())

    # --- Visual Design System Tests ---

    def test_shared_embed_design_system(self) -> None:
        guild = MagicMock(spec=discord.Guild)
        guild.id = 111111111111111111
        guild.name = "TechyHub™"
        guild.owner_id = 1001
        guild.member_count = 42
        owner = _make_mock_member(is_admin=True, user_id=1001, name="Founder", guild=guild)
        bot_m = _make_mock_member(is_admin=False, user_id=1002, bot=True, name="Mimi", guild=guild)
        guild.members = [owner, bot_m]
        guild.text_channels = [MagicMock(), MagicMock()]
        guild.voice_channels = [MagicMock()]
        guild.stage_channels = []
        guild.categories = [MagicMock()]
        guild.roles = [MagicMock(), MagicMock()]
        guild.verification_level = discord.VerificationLevel.medium
        guild.premium_tier = 2
        guild.premium_subscription_count = 7
        guild.created_at = discord.utils.snowflake_time(123456789012345678)
        icon = MagicMock()
        icon.url = "https://cdn.discordapp.com/icons/111/abc.png"
        icon.with_size = MagicMock(return_value=icon)
        guild.icon = icon

        srv = server_info_embed(guild, owner=owner)
        self.assertEqual(srv.color.value, COLORS["purple"])
        self.assertEqual(srv.footer.text, FOOTER_TEXT)
        self.assertEqual(
            [f.name for f in srv.fields],
            ["📋 Server Overview", "👥 Community", "💬 Channels", "✨ Server Details"],
        )
        self.assertIn("Medium", srv.fields[3].value)
        self.assertIn("Tier 2", srv.fields[3].value)

        usr = user_info_embed(owner, guild)
        self.assertEqual(usr.color.value, COLORS["mimi"])
        self.assertEqual(usr.footer.text, FOOTER_TEXT)
        self.assertEqual([f.name for f in usr.fields][:2], ["🪪 Identity", "📅 Dates"])

        for emb, expected_color in [
            (info_embed("Info", "Details"), COLORS["info"]),
            (success_embed("Done", "Yay"), COLORS["success"]),
            (confirmation_embed("Confirmed", "Sent"), COLORS["success"]),
            (warning_embed("Heads Up", "Watch out"), COLORS["warning"]),
            (error_embed("Oops", "Failed"), COLORS["error"]),
            (help_embed("Help", "Commands"), COLORS["mimi"]),
            (welcome_embed(owner, guild), COLORS["mimi"]),
        ]:
            self.assertEqual(emb.color.value, expected_color)
            self.assertEqual(emb.footer.text, FOOTER_TEXT)

    # --- Existing Database & Utility Regression Tests ---

    def test_database_time_utils_and_voice_ranks(self) -> None:
        init_database()
        self.assertIsInstance(voice_repo.get_leaderboard("0", limit=5), list)
        self.assertTrue(is_valid_birthday(29, 2))
        self.assertFalse(is_valid_birthday(30, 2))
        self.assertEqual(parse_birthday_input("14-11"), (14, 11))
        self.assertEqual(format_birthday(14, 11), "14 November")
        self.assertEqual(format_seconds(3665), "1h 1m")
        self.assertEqual(parse_duration("10m"), 600)
        self.assertEqual(len(VOICE_MILESTONES), 7)
        self.assertEqual(get_rank_progress(0).current_rank.id, "quiet_one")
        self.assertEqual(get_rank_progress(250 * 3600).current_rank.id, "yap_overlord")


if __name__ == "__main__":
    unittest.main()
