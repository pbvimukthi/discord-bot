from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

import discord

import src.database.db as db_module
from src.cogs.birthday import BirthdayCog
from src.cogs.events import EventsCog
from src.config.config import (
    AIConfig,
    BirthdayConfig,
    BotConfig,
    ChannelsConfig,
    TicketsConfig,
    parse_positive_int,
)
from src.database.repositories.birthday_repo import birthday_repo
from src.services.birthday_service import BirthdayService
from src.utils.embed_builder import COLORS, FOOTER_TEXT, birthday_embed


GUILD_ID = 111111111111111111
BIRTHDAY_CHANNEL_ID = 222222222222222222
BIRTHDAY_ROLE_ID = 1554823373299908618
BOT_USER_ID = 999999999999999999
COLOMBO_TZ = ZoneInfo("Asia/Colombo")


def _make_config(
    *,
    birthday_channel_id: int | None = BIRTHDAY_CHANNEL_ID,
    birthday_role_id: int | None = BIRTHDAY_ROLE_ID,
    birthday_role_raw: str = str(BIRTHDAY_ROLE_ID),
    tz_name: str = "Asia/Colombo",
) -> BotConfig:
    return BotConfig(
        token="test-token",
        prefix=">",
        sync_guild_id=None,
        channels=ChannelsConfig(
            welcome=None,
            birthday=birthday_channel_id,
            mod_log=None,
        ),
        birthday=BirthdayConfig(
            timezone=tz_name,
            role_id=birthday_role_id,
            role_id_raw=birthday_role_raw,
        ),
        tickets=TicketsConfig(category_id=None, staff_role_id=None),
        ai=AIConfig(account_id="", auth_token="", model="test-model"),
    )


def _make_role(
    role_id: int,
    guild: MagicMock,
    *,
    name: str = "Birthday",
    position: int = 5,
    managed: bool = False,
) -> MagicMock:
    role = MagicMock(spec=discord.Role)
    role.id = role_id
    role.name = name
    role.guild = guild
    role.position = position
    role.managed = managed
    role.mention = f"<@&{role_id}>"
    role.is_default = MagicMock(return_value=(role_id == guild.id))
    return role


def _make_member(
    user_id: int,
    guild: MagicMock,
    *,
    name: str | None = None,
    roles: list[MagicMock] | None = None,
    manage_roles: bool = False,
    administrator: bool = False,
    top_role: MagicMock | None = None,
) -> MagicMock:
    member = MagicMock(spec=discord.Member)
    display = name or f"User{user_id}"
    member.id = user_id
    member.name = display
    member.display_name = display
    member.bot = False
    member.guild = guild
    member.mention = f"<@{user_id}>"
    member.roles = list(roles) if roles is not None else []
    member.guild_permissions = discord.Permissions(
        manage_roles=manage_roles,
        administrator=administrator,
    )
    if top_role is not None:
        member.top_role = top_role
    elif member.roles:
        member.top_role = max(member.roles, key=lambda r: getattr(r, "position", 0))
    else:
        member.top_role = _make_role(guild.id, guild, name="@everyone", position=0)

    avatar = MagicMock()
    avatar.url = f"https://cdn.discordapp.com/avatars/{user_id}/avatar.png"
    avatar.with_size = MagicMock(return_value=avatar)
    member.display_avatar = avatar
    member.__str__ = MagicMock(return_value=f"{display}#0001")

    async def _add_roles(*added_roles: discord.Role, reason: str | None = None) -> None:
        for role in added_roles:
            if all(r.id != role.id for r in member.roles):
                member.roles.append(role)

    async def _remove_roles(*removed_roles: discord.Role, reason: str | None = None) -> None:
        removed_ids = {r.id for r in removed_roles}
        member.roles = [r for r in member.roles if r.id not in removed_ids]

    member.add_roles = AsyncMock(side_effect=_add_roles)
    member.remove_roles = AsyncMock(side_effect=_remove_roles)
    return member


def _make_channel(
    channel_id: int,
    guild: MagicMock,
    *,
    name: str = "birthdays",
    view_channel: bool = True,
    send_messages: bool = True,
    embed_links: bool = True,
) -> MagicMock:
    channel = MagicMock(spec=discord.TextChannel)
    channel.id = channel_id
    channel.name = name
    channel.mention = f"#{name}"
    channel.guild = guild
    channel.permissions_for = MagicMock(
        return_value=discord.Permissions(
            view_channel=view_channel,
            send_messages=send_messages,
            embed_links=embed_links,
        )
    )
    channel.send = AsyncMock()
    return channel


class _MockServerHarness:
    """Self-contained mocked Discord client + guild + channel + role environment."""

    def __init__(
        self,
        *,
        guild_id: int = GUILD_ID,
        role_id: int | None = BIRTHDAY_ROLE_ID,
        channel_id: int | None = BIRTHDAY_CHANNEL_ID,
        bot_top_role_pos: int = 10,
        birthday_role_pos: int = 5,
        bot_manage_roles: bool = True,
        channel_view: bool = True,
        channel_send: bool = True,
        channel_embed: bool = True,
    ) -> None:
        self.guild = MagicMock(spec=discord.Guild)
        self.guild.id = guild_id
        self.guild.name = "TechyHub™"

        self.everyone_role = _make_role(guild_id, self.guild, name="@everyone", position=0)
        self.bot_role = _make_role(888888, self.guild, name="Mimi", position=bot_top_role_pos)
        self.birthday_role = (
            _make_role(role_id, self.guild, name="Birthday", position=birthday_role_pos)
            if role_id is not None
            else None
        )

        self.bot_member = _make_member(
            BOT_USER_ID,
            self.guild,
            name="Mimi",
            roles=[self.everyone_role, self.bot_role],
            manage_roles=bot_manage_roles,
            top_role=self.bot_role,
        )
        self.bot_member.bot = True
        self.guild.me = self.bot_member

        self.channel = (
            _make_channel(
                channel_id,
                self.guild,
                name="birthdays",
                view_channel=channel_view,
                send_messages=channel_send,
                embed_links=channel_embed,
            )
            if channel_id is not None
            else None
        )

        self.members: dict[int, MagicMock] = {BOT_USER_ID: self.bot_member}
        self.roles: dict[int, MagicMock] = {
            self.everyone_role.id: self.everyone_role,
            self.bot_role.id: self.bot_role,
        }
        if self.birthday_role is not None:
            self.roles[self.birthday_role.id] = self.birthday_role

        self.channels: dict[int, MagicMock] = {}
        if self.channel is not None:
            self.channels[self.channel.id] = self.channel

        self.guild.get_member = MagicMock(side_effect=lambda uid: self.members.get(uid))
        self.guild.fetch_member = AsyncMock(side_effect=self._fetch_member)
        self.guild.get_role = MagicMock(side_effect=lambda rid: self.roles.get(rid))
        self.guild.fetch_roles = AsyncMock(side_effect=lambda: list(self.roles.values()))
        self.guild.get_channel = MagicMock(side_effect=lambda cid: self.channels.get(cid))
        self.guild.fetch_channel = AsyncMock(side_effect=self._fetch_channel)

        self.client = MagicMock(spec=discord.Client)
        self.client.user = self.bot_member
        self.client.guilds = [self.guild]
        self.client.get_guild = MagicMock(side_effect=lambda gid: self.guild if gid == self.guild.id else None)
        self.client.fetch_guild = AsyncMock(side_effect=self._fetch_guild)

    async def _fetch_guild(self, guild_id: int) -> MagicMock:
        if guild_id == self.guild.id:
            return self.guild
        raise discord.NotFound(MagicMock(status=404), "Unknown Guild")

    async def _fetch_member(self, user_id: int) -> MagicMock:
        if user_id in self.members:
            return self.members[user_id]
        raise discord.NotFound(MagicMock(status=404), "Unknown Member")

    async def _fetch_channel(self, channel_id: int) -> MagicMock:
        if channel_id in self.channels:
            return self.channels[channel_id]
        raise discord.NotFound(MagicMock(status=404), "Unknown Channel")

    def add_member(
        self,
        user_id: int,
        name: str | None = None,
        *,
        with_birthday_role: bool = False,
    ) -> MagicMock:
        roles = [self.everyone_role]
        if with_birthday_role and self.birthday_role is not None:
            roles.append(self.birthday_role)
        member = _make_member(user_id, self.guild, name=name, roles=roles)
        self.members[user_id] = member
        return member

    def remove_member(self, user_id: int) -> None:
        self.members.pop(user_id, None)


class TestBirthdayAutomation(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self._orig_db_path = db_module._DB_PATH
        self._orig_conn = db_module._connection
        db_module._connection = None
        db_module._DB_PATH = Path(self._tmpdir.name) / "test_mimi.sqlite"
        db_module.init_database()

    def tearDown(self) -> None:
        db_module.close_database()
        db_module._DB_PATH = self._orig_db_path
        db_module._connection = self._orig_conn
        self._tmpdir.cleanup()

    def _patch_cfg(self, cfg: BotConfig):
        return (
            patch("src.services.birthday_service.config", cfg),
            patch("src.database.repositories.settings_repo.config", cfg),
        )

    def _run_service_check(
        self,
        service: BirthdayService,
        cfg: BotConfig,
        now: datetime,
    ) -> None:
        p1, p2 = self._patch_cfg(cfg)
        with p1, p2:
            asyncio.run(service.check_and_announce_birthdays(now=now))

    # --- 1. Single Birthday ---

    def test_single_birthday_assigns_role_and_sends_individual_announcement(self) -> None:
        harness = _MockServerHarness()
        alice = harness.add_member(101, "Alice")
        birthday_repo.set_birthday(GUILD_ID, alice.id, 15, 5)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness.client

        self._run_service_check(service, cfg, datetime(2026, 5, 15, 0, 0, tzinfo=COLOMBO_TZ))

        # Role assigned and persisted in SQLite
        alice.add_roles.assert_awaited_once()
        self.assertIn(harness.birthday_role, alice.roles)
        tracked = birthday_repo.get_role_assignment(GUILD_ID, alice.id, BIRTHDAY_ROLE_ID)
        self.assertIsNotNone(tracked)
        assert tracked is not None
        self.assertEqual(tracked["birthday_date"], "2026-05-15")

        # Exactly one announcement mentioning Alice with lavender embed and safe AllowedMentions
        assert harness.channel is not None
        harness.channel.send.assert_awaited_once()
        send_kwargs = harness.channel.send.await_args.kwargs
        self.assertIn(alice.mention, send_kwargs["content"])
        embed = send_kwargs["embed"]
        self.assertIsInstance(embed, discord.Embed)
        self.assertEqual(embed.color.value, COLORS["mimi"])
        self.assertEqual(embed.footer.text, FOOTER_TEXT)
        self.assertIn("Alice", embed.title)
        self.assertIn(alice.mention, embed.description)

        allowed = send_kwargs["allowed_mentions"]
        self.assertFalse(allowed.everyone)
        self.assertFalse(allowed.roles)
        self.assertEqual(allowed.users, [alice])
        self.assertTrue(birthday_repo.has_wish_been_sent(GUILD_ID, alice.id, 2026))

    # --- 2. Two Birthdays on the Same Day ---

    def test_two_birthdays_same_day_both_get_role_and_separate_announcements(self) -> None:
        harness = _MockServerHarness()
        alice = harness.add_member(101, "Alice")
        bob = harness.add_member(102, "Bob")
        birthday_repo.set_birthday(GUILD_ID, alice.id, 15, 5)
        birthday_repo.set_birthday(GUILD_ID, bob.id, 15, 5)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness.client

        self._run_service_check(service, cfg, datetime(2026, 5, 15, 0, 0, tzinfo=COLOMBO_TZ))

        # Both members received the Birthday role
        alice.add_roles.assert_awaited_once()
        bob.add_roles.assert_awaited_once()
        self.assertIn(harness.birthday_role, alice.roles)
        self.assertIn(harness.birthday_role, bob.roles)

        # Two SEPARATE announcements: first mentions Alice only, second mentions Bob only
        assert harness.channel is not None
        self.assertEqual(harness.channel.send.await_count, 2)
        first_call = harness.channel.send.await_args_list[0].kwargs
        second_call = harness.channel.send.await_args_list[1].kwargs

        self.assertIn(alice.mention, first_call["content"])
        self.assertNotIn(bob.mention, first_call["content"])
        self.assertEqual(first_call["allowed_mentions"].users, [alice])

        self.assertIn(bob.mention, second_call["content"])
        self.assertNotIn(alice.mention, second_call["content"])
        self.assertEqual(second_call["allowed_mentions"].users, [bob])

    # --- 3, 4, 5. Five Birthdays on the Same Day ---

    def test_five_birthdays_same_day_all_get_roles_and_five_separate_announcements(self) -> None:
        harness = _MockServerHarness()
        members = [harness.add_member(200 + i, f"Member{i}") for i in range(1, 6)]
        for member in members:
            birthday_repo.set_birthday(GUILD_ID, member.id, 20, 7)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness.client

        self._run_service_check(service, cfg, datetime(2026, 7, 20, 0, 0, tzinfo=COLOMBO_TZ))

        assert harness.channel is not None
        self.assertEqual(harness.channel.send.await_count, 5)

        sent_mentions_order: list[str] = []
        for idx, member in enumerate(members):
            member.add_roles.assert_awaited_once()
            self.assertIn(harness.birthday_role, member.roles)
            self.assertIsNotNone(birthday_repo.get_role_assignment(GUILD_ID, member.id, BIRTHDAY_ROLE_ID))

            call_kwargs = harness.channel.send.await_args_list[idx].kwargs
            sent_mentions_order.append(call_kwargs["content"])
            self.assertIn(member.mention, call_kwargs["content"])
            self.assertEqual(call_kwargs["allowed_mentions"].users, [member])
            self.assertFalse(call_kwargs["allowed_mentions"].everyone)
            self.assertFalse(call_kwargs["allowed_mentions"].roles)
            for other in members:
                if other.id != member.id:
                    self.assertNotIn(other.mention, call_kwargs["content"])

        self.assertEqual(len(sent_mentions_order), 5)

    # --- 6 & 7. Role Removal After Birthday Ends + Independent Tracking + Midnight Boundary ---

    def test_role_removal_after_birthday_ends_and_does_not_affect_active_or_manual_roles(self) -> None:
        harness = _MockServerHarness()
        alice = harness.add_member(301, "Alice")
        bob = harness.add_member(302, "Bob")
        carol = harness.add_member(303, "Carol")
        manual_vip = harness.add_member(304, "ManualHolder", with_birthday_role=True)

        # Alice & Bob share May 15; Carol has May 16
        birthday_repo.set_birthday(GUILD_ID, alice.id, 15, 5)
        birthday_repo.set_birthday(GUILD_ID, bob.id, 15, 5)
        birthday_repo.set_birthday(GUILD_ID, carol.id, 16, 5)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness.client

        # May 15 00:00 — assign Alice & Bob
        self._run_service_check(service, cfg, datetime(2026, 5, 15, 0, 0, tzinfo=COLOMBO_TZ))
        self.assertIn(harness.birthday_role, alice.roles)
        self.assertIn(harness.birthday_role, bob.roles)
        self.assertNotIn(harness.birthday_role, carol.roles)
        self.assertIn(harness.birthday_role, manual_vip.roles)

        # Midnight boundary safety: 5 seconds later on May 15 00:00:05 must NOT remove roles or resend
        self._run_service_check(service, cfg, datetime(2026, 5, 15, 0, 0, 5, tzinfo=COLOMBO_TZ))
        alice.remove_roles.assert_not_awaited()
        bob.remove_roles.assert_not_awaited()
        self.assertIn(harness.birthday_role, alice.roles)
        self.assertIn(harness.birthday_role, bob.roles)
        assert harness.channel is not None
        self.assertEqual(harness.channel.send.await_count, 2)

        # May 16 00:00 — Alice & Bob roles removed, Carol receives role & announcement, ManualHolder untouched!
        self._run_service_check(service, cfg, datetime(2026, 5, 16, 0, 0, tzinfo=COLOMBO_TZ))

        alice.remove_roles.assert_awaited_once()
        bob.remove_roles.assert_awaited_once()
        self.assertNotIn(harness.birthday_role, alice.roles)
        self.assertNotIn(harness.birthday_role, bob.roles)
        self.assertIsNone(birthday_repo.get_role_assignment(GUILD_ID, alice.id, BIRTHDAY_ROLE_ID))
        self.assertIsNone(birthday_repo.get_role_assignment(GUILD_ID, bob.id, BIRTHDAY_ROLE_ID))

        # Carol received the role and was NOT removed
        carol.add_roles.assert_awaited_once()
        carol.remove_roles.assert_not_awaited()
        self.assertIn(harness.birthday_role, carol.roles)
        self.assertEqual(harness.channel.send.await_count, 3)
        self.assertIn(carol.mention, harness.channel.send.await_args_list[2].kwargs["content"])

        # Manual holder (not assigned by Mimi) was NEVER stripped of the role
        manual_vip.remove_roles.assert_not_awaited()
        self.assertIn(harness.birthday_role, manual_vip.roles)

    def test_removing_expired_role_failure_on_one_member_does_not_block_other_member(self) -> None:
        harness = _MockServerHarness()
        alice = harness.add_member(311, "Alice")
        bob = harness.add_member(312, "Bob")
        birthday_repo.set_birthday(GUILD_ID, alice.id, 15, 5)
        birthday_repo.set_birthday(GUILD_ID, bob.id, 15, 5)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness.client

        self._run_service_check(service, cfg, datetime(2026, 5, 15, 0, 0, tzinfo=COLOMBO_TZ))

        # Simulate transient HTTP error when removing Alice's role
        alice.remove_roles = AsyncMock(side_effect=discord.HTTPException(MagicMock(status=503), "unavailable"))

        self._run_service_check(service, cfg, datetime(2026, 5, 16, 0, 0, tzinfo=COLOMBO_TZ))

        # Bob's role was still removed independently; Alice's tracking row stays for retry
        bob.remove_roles.assert_awaited_once()
        self.assertNotIn(harness.birthday_role, bob.roles)
        self.assertIsNone(birthday_repo.get_role_assignment(GUILD_ID, bob.id, BIRTHDAY_ROLE_ID))
        self.assertIsNotNone(birthday_repo.get_role_assignment(GUILD_ID, alice.id, BIRTHDAY_ROLE_ID))

    # --- 8. Existing Roles Not Unnecessarily Reassigned ---

    def test_existing_role_not_unnecessarily_reassigned_and_manual_role_not_removed(self) -> None:
        harness = _MockServerHarness()
        alice = harness.add_member(401, "Alice", with_birthday_role=True)
        bob = harness.add_member(402, "Bob")
        birthday_repo.set_birthday(GUILD_ID, alice.id, 10, 6)
        birthday_repo.set_birthday(GUILD_ID, bob.id, 10, 6)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness.client

        # First check: Alice already has the role (untracked/manual), Bob gets assigned
        self._run_service_check(service, cfg, datetime(2026, 6, 10, 0, 0, tzinfo=COLOMBO_TZ))
        alice.add_roles.assert_not_awaited()
        bob.add_roles.assert_awaited_once()
        self.assertIsNone(birthday_repo.get_role_assignment(GUILD_ID, alice.id, BIRTHDAY_ROLE_ID))
        self.assertIsNotNone(birthday_repo.get_role_assignment(GUILD_ID, bob.id, BIRTHDAY_ROLE_ID))

        # Second check same day: Bob already has the role (tracked), so no duplicate add_roles call
        self._run_service_check(service, cfg, datetime(2026, 6, 10, 12, 0, tzinfo=COLOMBO_TZ))
        alice.add_roles.assert_not_awaited()
        bob.add_roles.assert_awaited_once()

        # Next day: Bob's bot-assigned role IS removed, Alice's manually-held role is NOT removed
        self._run_service_check(service, cfg, datetime(2026, 6, 11, 0, 0, tzinfo=COLOMBO_TZ))
        bob.remove_roles.assert_awaited_once()
        self.assertNotIn(harness.birthday_role, bob.roles)
        alice.remove_roles.assert_not_awaited()
        self.assertIn(harness.birthday_role, alice.roles)

    # --- 9 & 11. Restart During Active Birthday Restores Missing Role Without Re-Announcing ---

    def test_bot_restart_during_active_birthday_restores_role_without_resending_announcement(self) -> None:
        harness = _MockServerHarness()
        alice = harness.add_member(501, "Alice")
        birthday_repo.set_birthday(GUILD_ID, alice.id, 12, 8)

        cfg = _make_config()

        # Initial run at midnight assigns role & sends announcement
        service_before_restart = BirthdayService()
        service_before_restart.client = harness.client
        self._run_service_check(
            service_before_restart,
            cfg,
            datetime(2026, 8, 12, 0, 0, tzinfo=COLOMBO_TZ),
        )
        assert harness.channel is not None
        self.assertEqual(harness.channel.send.await_count, 1)
        self.assertIn(harness.birthday_role, alice.roles)

        # Simulate role missing after bot offline/restart while birthday is still active
        alice.roles = [harness.everyone_role]
        alice.add_roles.reset_mock()

        service_after_restart = BirthdayService()
        service_after_restart.client = harness.client
        self._run_service_check(
            service_after_restart,
            cfg,
            datetime(2026, 8, 12, 14, 30, tzinfo=COLOMBO_TZ),
        )

        # Missing role is restored, announcement is NOT sent again
        alice.add_roles.assert_awaited_once()
        self.assertIn(harness.birthday_role, alice.roles)
        self.assertEqual(harness.channel.send.await_count, 1)

        # Next year (2027) DOES announce again
        self._run_service_check(
            service_after_restart,
            cfg,
            datetime(2027, 8, 12, 0, 0, tzinfo=COLOMBO_TZ),
        )
        self.assertEqual(harness.channel.send.await_count, 2)

    # --- 10. Bot Restart After Birthday Removes Expired Roles ---

    def test_bot_restart_after_birthday_removes_expired_roles(self) -> None:
        harness = _MockServerHarness()
        alice = harness.add_member(601, "Alice")
        bob = harness.add_member(602, "Bob")
        birthday_repo.set_birthday(GUILD_ID, alice.id, 18, 9)
        birthday_repo.set_birthday(GUILD_ID, bob.id, 18, 9)

        cfg = _make_config()

        # Pre-restart run on Sep 18 assigns roles to both
        service_before = BirthdayService()
        service_before.client = harness.client
        self._run_service_check(service_before, cfg, datetime(2026, 9, 18, 0, 0, tzinfo=COLOMBO_TZ))
        self.assertIn(harness.birthday_role, alice.roles)
        self.assertIn(harness.birthday_role, bob.roles)

        # Bot was offline across midnight and restarts on Sep 19 at 10:15
        service_after = BirthdayService()
        service_after.client = harness.client
        self._run_service_check(service_after, cfg, datetime(2026, 9, 19, 10, 15, tzinfo=COLOMBO_TZ))

        alice.remove_roles.assert_awaited_once()
        bob.remove_roles.assert_awaited_once()
        self.assertNotIn(harness.birthday_role, alice.roles)
        self.assertNotIn(harness.birthday_role, bob.roles)
        self.assertEqual(birthday_repo.get_active_role_assignments(), [])

    # --- 12. Missing Role / Channel / Invalid Config / Permissions / Hierarchy ---

    def test_missing_or_invalid_birthday_role_env_disables_role_automation_without_crashing(self) -> None:
        self.assertIsNone(parse_positive_int(""))
        self.assertIsNone(parse_positive_int("not-an-id"))
        self.assertIsNone(parse_positive_int("0"))
        self.assertIsNone(parse_positive_int("-12345"))
        self.assertEqual(parse_positive_int("1554823373299908618"), 1554823373299908618)

        for role_id, raw_text in [(None, ""), (None, "invalid_role_id")]:
            harness = _MockServerHarness()
            alice = harness.add_member(701, "Alice")
            birthday_repo.set_birthday(GUILD_ID, alice.id, 1, 10)
            # Clear wish log between sub-cases
            db_module.get_db().execute("DELETE FROM birthday_logs")
            db_module.get_db().commit()

            cfg = _make_config(birthday_role_id=role_id, birthday_role_raw=raw_text)
            service = BirthdayService()
            service.client = harness.client

            with patch("src.services.birthday_service.logger.warn") as mock_warn:
                self._run_service_check(service, cfg, datetime(2026, 10, 1, 0, 0, tzinfo=COLOMBO_TZ))
                mock_warn.assert_called()

            # Role automation disabled, announcement STILL succeeds
            alice.add_roles.assert_not_awaited()
            assert harness.channel is not None
            harness.channel.send.assert_awaited_once()

    def test_missing_role_in_guild_and_missing_channel_do_not_crash(self) -> None:
        # Case A: Role missing from guild -> announcements still work
        harness_no_role = _MockServerHarness(role_id=None)
        alice = harness_no_role.add_member(711, "Alice")
        birthday_repo.set_birthday(GUILD_ID, alice.id, 5, 10)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness_no_role.client
        self._run_service_check(service, cfg, datetime(2026, 10, 5, 0, 0, tzinfo=COLOMBO_TZ))

        alice.add_roles.assert_not_awaited()
        assert harness_no_role.channel is not None
        harness_no_role.channel.send.assert_awaited_once()

        # Case B: Announcement channel missing -> role assignment still works
        harness_no_chan = _MockServerHarness(channel_id=None)
        bob = harness_no_chan.add_member(712, "Bob")
        birthday_repo.set_birthday(GUILD_ID, bob.id, 6, 10)

        cfg_no_chan = _make_config(birthday_channel_id=None)
        service2 = BirthdayService()
        service2.client = harness_no_chan.client
        self._run_service_check(service2, cfg_no_chan, datetime(2026, 10, 6, 0, 0, tzinfo=COLOMBO_TZ))

        bob.add_roles.assert_awaited_once()
        self.assertIn(harness_no_chan.birthday_role, bob.roles)
        self.assertFalse(birthday_repo.has_wish_been_sent(GUILD_ID, bob.id, 2026))

    def test_role_hierarchy_and_permissions_are_enforced_gracefully(self) -> None:
        # Case A: Bot's highest role is BELOW or EQUAL to Birthday role
        harness_low = _MockServerHarness(bot_top_role_pos=5, birthday_role_pos=5)
        alice = harness_low.add_member(721, "Alice")
        birthday_repo.set_birthday(GUILD_ID, alice.id, 11, 11)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness_low.client

        with patch("src.services.birthday_service.logger.error") as mock_err:
            self._run_service_check(service, cfg, datetime(2026, 11, 11, 0, 0, tzinfo=COLOMBO_TZ))
            mock_err.assert_called()
        alice.add_roles.assert_not_awaited()
        assert harness_low.channel is not None
        harness_low.channel.send.assert_awaited_once()

        # Case B: Bot is missing Manage Roles permission
        harness_no_perm = _MockServerHarness(bot_manage_roles=False)
        bob = harness_no_perm.add_member(722, "Bob")
        birthday_repo.set_birthday(GUILD_ID, bob.id, 12, 11)

        service2 = BirthdayService()
        service2.client = harness_no_perm.client
        with patch("src.services.birthday_service.logger.error") as mock_err:
            self._run_service_check(service2, cfg, datetime(2026, 11, 12, 0, 0, tzinfo=COLOMBO_TZ))
            mock_err.assert_called()
        bob.add_roles.assert_not_awaited()
        assert harness_no_perm.channel is not None
        harness_no_perm.channel.send.assert_awaited_once()

        # Case C: Channel missing Send Messages -> logs error, does not mark wish sent
        harness_no_send = _MockServerHarness(channel_send=False)
        carol = harness_no_send.add_member(723, "Carol")
        birthday_repo.set_birthday(GUILD_ID, carol.id, 13, 11)

        service3 = BirthdayService()
        service3.client = harness_no_send.client
        with patch("src.services.birthday_service.logger.error") as mock_err:
            self._run_service_check(service3, cfg, datetime(2026, 11, 13, 0, 0, tzinfo=COLOMBO_TZ))
            mock_err.assert_called()
        carol.add_roles.assert_awaited_once()
        assert harness_no_send.channel is not None
        harness_no_send.channel.send.assert_not_awaited()
        self.assertFalse(birthday_repo.has_wish_been_sent(GUILD_ID, carol.id, 2026))

        # Case D: Channel missing Embed Links -> logs warning and sends plain-text announcement
        harness_no_embed = _MockServerHarness(channel_embed=False)
        dave = harness_no_embed.add_member(724, "Dave")
        birthday_repo.set_birthday(GUILD_ID, dave.id, 14, 11)

        service4 = BirthdayService()
        service4.client = harness_no_embed.client
        with patch("src.services.birthday_service.logger.warn") as mock_warn:
            self._run_service_check(service4, cfg, datetime(2026, 11, 14, 0, 0, tzinfo=COLOMBO_TZ))
            mock_warn.assert_called()
        assert harness_no_embed.channel is not None
        harness_no_embed.channel.send.assert_awaited_once()
        sent_kwargs = harness_no_embed.channel.send.await_args.kwargs
        self.assertIn(dave.mention, sent_kwargs["content"])
        self.assertNotIn("embed", sent_kwargs)

    # --- 13. Leap-Day Birthdays (29-02) ---

    def test_leap_day_birthdays_non_leap_and_leap_years(self) -> None:
        harness = _MockServerHarness()
        leap_member = harness.add_member(801, "LeapKid")
        feb28_member = harness.add_member(802, "Feb28Kid")
        birthday_repo.set_birthday(GUILD_ID, leap_member.id, 29, 2)
        birthday_repo.set_birthday(GUILD_ID, feb28_member.id, 28, 2)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness.client

        # Non-leap year (2026): Both Feb 28 and Feb 29 celebrate on Feb 28
        self._run_service_check(service, cfg, datetime(2026, 2, 28, 0, 0, tzinfo=COLOMBO_TZ))
        self.assertIn(harness.birthday_role, leap_member.roles)
        self.assertIn(harness.birthday_role, feb28_member.roles)
        assert harness.channel is not None
        self.assertEqual(harness.channel.send.await_count, 2)

        # Mar 1 (2026): Both roles removed
        self._run_service_check(service, cfg, datetime(2026, 3, 1, 0, 0, tzinfo=COLOMBO_TZ))
        self.assertNotIn(harness.birthday_role, leap_member.roles)
        self.assertNotIn(harness.birthday_role, feb28_member.roles)

        # Leap year (2028): Feb 28 celebrates ONLY feb28_member
        harness.channel.send.reset_mock()
        self._run_service_check(service, cfg, datetime(2028, 2, 28, 0, 0, tzinfo=COLOMBO_TZ))
        self.assertIn(harness.birthday_role, feb28_member.roles)
        self.assertNotIn(harness.birthday_role, leap_member.roles)
        self.assertEqual(harness.channel.send.await_count, 1)
        self.assertIn(feb28_member.mention, harness.channel.send.await_args.kwargs["content"])

        # Leap year (2028): Feb 29 removes feb28_member's role and celebrates leap_member
        self._run_service_check(service, cfg, datetime(2028, 2, 29, 0, 0, tzinfo=COLOMBO_TZ))
        self.assertNotIn(harness.birthday_role, feb28_member.roles)
        self.assertIn(harness.birthday_role, leap_member.roles)
        self.assertEqual(harness.channel.send.await_count, 2)
        self.assertIn(leap_member.mention, harness.channel.send.await_args_list[1].kwargs["content"])

        # Leap year (2028): Mar 1 removes leap_member's role
        self._run_service_check(service, cfg, datetime(2028, 3, 1, 0, 0, tzinfo=COLOMBO_TZ))
        self.assertNotIn(harness.birthday_role, leap_member.roles)

    # --- 14. Members Who Leave the Server ---

    def test_members_who_leave_server_are_handled_safely_during_assignment_and_removal(self) -> None:
        harness = _MockServerHarness()
        staying = harness.add_member(901, "StayingMember")
        leaving_before = harness.add_member(902, "LeftBeforeBirthday")
        leaving_after = harness.add_member(903, "LeftAfterBirthday")

        birthday_repo.set_birthday(GUILD_ID, staying.id, 25, 12)
        birthday_repo.set_birthday(GUILD_ID, leaving_before.id, 25, 12)
        birthday_repo.set_birthday(GUILD_ID, leaving_after.id, 25, 12)

        # leaving_before leaves before their birthday
        harness.remove_member(leaving_before.id)

        cfg = _make_config()
        service = BirthdayService()
        service.client = harness.client

        self._run_service_check(service, cfg, datetime(2026, 12, 25, 0, 0, tzinfo=COLOMBO_TZ))

        # Staying and leaving_after both succeeded; leaving_before skipped without crashing
        self.assertIn(harness.birthday_role, staying.roles)
        self.assertIn(harness.birthday_role, leaving_after.roles)
        assert harness.channel is not None
        self.assertEqual(harness.channel.send.await_count, 2)

        # Now leaving_after leaves before midnight cleanup
        harness.remove_member(leaving_after.id)

        self._run_service_check(service, cfg, datetime(2026, 12, 26, 0, 0, tzinfo=COLOMBO_TZ))

        # Staying member's role removed cleanly, departed member's stale DB record cleaned up
        self.assertNotIn(harness.birthday_role, staying.roles)
        self.assertEqual(birthday_repo.get_active_role_assignments(), [])

    # --- Timezone Consistency, Scheduler Duplicate Task Guard & Commands ---

    def test_iana_timezone_conversion_at_midnight_boundary(self) -> None:
        harness = _MockServerHarness()
        alice = harness.add_member(951, "ColomboAlice")
        birthday_repo.set_birthday(GUILD_ID, alice.id, 15, 5)

        cfg = _make_config(tz_name="Asia/Colombo")
        service = BirthdayService()
        service.client = harness.client

        # 2026-05-14 19:00 UTC == 2026-05-15 00:30 Asia/Colombo -> IS May 15 in Asia/Colombo
        utc_time = datetime(2026, 5, 14, 19, 0, tzinfo=timezone.utc)
        self._run_service_check(service, cfg, utc_time)

        alice.add_roles.assert_awaited_once()
        assert harness.channel is not None
        harness.channel.send.assert_awaited_once()
        tracked = birthday_repo.get_role_assignment(GUILD_ID, alice.id, BIRTHDAY_ROLE_ID)
        self.assertIsNotNone(tracked)
        assert tracked is not None
        self.assertEqual(tracked["birthday_date"], "2026-05-15")

    def test_scheduler_does_not_create_duplicate_tasks_on_repeated_start_or_on_ready(self) -> None:
        async def _check() -> None:
            real_sleep = asyncio.sleep
            service = BirthdayService()
            harness = _MockServerHarness()
            cfg = _make_config()

            with (
                patch("src.services.birthday_service.config", cfg),
                patch("src.services.birthday_service.asyncio.sleep", new_callable=AsyncMock),
            ):
                service.start(harness.client)
                first_startup_task = service._startup_task
                self.assertIsNotNone(first_startup_task)
                self.assertTrue(service._daily_check_loop.is_running())

                # Calling start() again (e.g. reconnect / second on_ready) must NOT spawn duplicate tasks
                service.start(harness.client)
                self.assertIs(service._startup_task, first_startup_task)
                self.assertTrue(service._daily_check_loop.is_running())

                service.stop()
                await real_sleep(0)
                self.assertFalse(service._started)
                self.assertFalse(service._daily_check_loop.is_running())
                self.assertIsNone(service._startup_task)

            # Verify EventsCog.on_ready also invokes birthday_service.start only once
            mock_bot = MagicMock()
            mock_bot.user = harness.bot_member
            mock_bot.guilds = [harness.guild]
            mock_bot.change_presence = AsyncMock()
            mock_bot.sync_command_tree = AsyncMock()
            events_cog = EventsCog(mock_bot)

            with (
                patch("src.cogs.events.birthday_service.start") as mock_bday_start,
                patch("src.cogs.events.voice_service.start") as mock_voice_start,
            ):
                await events_cog.on_ready()
                await events_cog.on_ready()
                mock_bday_start.assert_called_once_with(mock_bot)
                mock_voice_start.assert_called_once_with(mock_bot)

        asyncio.run(_check())

    def test_birthday_embed_and_commands_remain_functional(self) -> None:
        harness = _MockServerHarness()
        alice = harness.add_member(991, "Alice")
        alice.guild_permissions = discord.Permissions(manage_guild=True)

        emb = birthday_embed(alice, harness.guild)
        self.assertEqual(emb.color.value, COLORS["mimi"])
        self.assertEqual(emb.footer.text, FOOTER_TEXT)
        self.assertIn("Alice", emb.title)

        cog = BirthdayCog(MagicMock())
        set_emb = cog._handle_set(GUILD_ID, alice, "29-02", None)
        self.assertEqual(set_emb.color.value, COLORS["success"])

        view_emb = cog._build_view_embed(GUILD_ID, alice.id)
        self.assertIn("29 February", view_emb.description)

        list_emb = cog._handle_list(GUILD_ID, alice)
        self.assertIn(f"<@{alice.id}>", list_emb.description)

        rem_emb = cog._handle_remove(GUILD_ID, alice, None)
        self.assertEqual(rem_emb.color.value, COLORS["success"])
        self.assertIsNone(birthday_repo.get_birthday(GUILD_ID, alice.id))


if __name__ == "__main__":
    unittest.main()
