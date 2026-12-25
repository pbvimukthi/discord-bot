import re
from dataclasses import dataclass
from typing import Optional, Union

import discord
from discord import app_commands
from discord.ext import commands

from src.config.config import config
from src.utils.embed_builder import confirmation_embed, error_embed
from src.utils.logger import logger

_SNOWFLAKE_RE = re.compile(r"^\d{17,20}$")
MAX_DISCORD_MESSAGE_LENGTH = 2000

MENTION_CHOICES = [
    app_commands.Choice(name="None", value="none"),
    app_commands.Choice(name="Everyone", value="everyone"),
    app_commands.Choice(name="Role", value="role"),
    app_commands.Choice(name="User", value="user"),
]


class AnnouncementError(Exception):
    """Structured user-facing validation or delivery error for announcements."""

    def __init__(self, title: str, description: str) -> None:
        super().__init__(description)
        self.title = title
        self.description = description


@dataclass(frozen=True)
class ParsedPrefixAnnouncement:
    channel_id: int
    mention_type: str
    role_id: Optional[int]
    user_id: Optional[int]
    body: str


def parse_prefix_say_raw(raw_after_command: str, prefix: str = ">") -> ParsedPrefixAnnouncement:
    """
    Parses the raw text after `>say`, preserving all newlines and blank lines in the body.

    Supported header formats:
      >say <channel_id>
      >say <channel_id> --everyone
      >say <channel_id> --role <role_id>
      >say <channel_id> --user <user_id>
    Announcement text may begin on the same line or on subsequent lines.
    """
    trimmed = raw_after_command.lstrip(" \t")
    if not trimmed.strip():
        raise AnnouncementError(
            "Missing Channel ID",
            f"Please provide a channel ID and announcement text.\n"
            f"Example:\n`{prefix}say 123456789012345678 --everyone`\n`Your announcement here...`",
        )

    if "\n" in trimmed:
        first_line, rest_lines = trimmed.split("\n", 1)
    else:
        first_line, rest_lines = trimmed, ""

    first_line = first_line.rstrip("\r")
    rest_lines = rest_lines.replace("\r\n", "\n")

    # Extract the first token (channel_id)
    ch_match = re.match(r"^(\S+)(?:[ \t]+(.*))?$", first_line)
    if not ch_match:
        raise AnnouncementError(
            "Missing Channel ID",
            f"Please provide a channel ID (e.g. `{prefix}say 123456789012345678 Hello!`).",
        )

    channel_id_str = ch_match.group(1)
    remainder = ch_match.group(2) or ""

    if not _SNOWFLAKE_RE.match(channel_id_str):
        raise AnnouncementError(
            "Invalid Channel ID",
            f"Please provide a valid numeric Discord channel ID (e.g. `{prefix}say 123456789012345678 Hello!`).",
        )

    mention_type = "none"
    role_id: Optional[int] = None
    user_id: Optional[int] = None

    # Parse optional mention flag at the start of `remainder`
    while remainder.startswith("--"):
        flag_match = re.match(r"^(--\S+)(?:[ \t]+(.*))?$", remainder)
        if not flag_match:
            break
        flag = flag_match.group(1).lower()
        after_flag = flag_match.group(2) or ""

        if mention_type != "none":
            raise AnnouncementError(
                "Conflicting Mention Options",
                "Please choose only one mention option (`--everyone`, `--role <id>`, or `--user <id>`).",
            )

        if flag == "--everyone":
            mention_type = "everyone"
            remainder = after_flag
        elif flag == "--role":
            id_match = re.match(r"^(\S+)(?:[ \t]+(.*))?$", after_flag)
            if not id_match or not _SNOWFLAKE_RE.match(id_match.group(1)):
                raise AnnouncementError(
                    "Invalid Role ID",
                    f"Please provide a valid numeric role ID after `--role` (e.g. `{prefix}say {channel_id_str} --role 123456789012345678`).",
                )
            mention_type = "role"
            role_id = int(id_match.group(1))
            remainder = id_match.group(2) or ""
        elif flag == "--user":
            id_match = re.match(r"^(\S+)(?:[ \t]+(.*))?$", after_flag)
            if not id_match or not _SNOWFLAKE_RE.match(id_match.group(1)):
                raise AnnouncementError(
                    "Invalid User ID",
                    f"Please provide a valid numeric user ID after `--user` (e.g. `{prefix}say {channel_id_str} --user 123456789012345678`).",
                )
            mention_type = "user"
            user_id = int(id_match.group(1))
            remainder = id_match.group(2) or ""
        else:
            raise AnnouncementError(
                "Unknown Mention Option",
                f"Unrecognized option `{flag}`. Use `--everyone`, `--role <role_id>`, or `--user <user_id>`.",
            )

    inline_text = remainder.strip()
    body_rest = rest_lines.strip("\n")

    if inline_text and body_rest:
        body = f"{inline_text}\n{body_rest}"
    elif inline_text:
        body = inline_text
    else:
        body = body_rest

    if not body or not body.strip():
        raise AnnouncementError(
            "Missing Message",
            "Please include your announcement message after the command header.",
        )

    return ParsedPrefixAnnouncement(
        channel_id=int(channel_id_str),
        mention_type=mention_type,
        role_id=role_id,
        user_id=user_id,
        body=body,
    )


def build_announcement_payload(
    body: str,
    mention_type: str,
    role: Optional[discord.Role] = None,
    user: Optional[discord.Member] = None,
) -> tuple[str, discord.AllowedMentions]:
    """
    Validates mention rules, formats the announcement preserving all newlines/blank lines,
    enforces the 2,000-character limit, and returns (final_content, allowed_mentions).
    """
    cleaned_body = body.replace("\r\n", "\n").strip("\n")
    if not cleaned_body or not cleaned_body.strip():
        raise AnnouncementError("Missing Message", "Announcement text cannot be empty!")

    if mention_type not in ("none", "everyone", "role", "user"):
        raise AnnouncementError("Invalid Mention Type", "Mention type must be None, Everyone, Role, or User.")

    if mention_type == "none":
        if role is not None or user is not None:
            raise AnnouncementError(
                "Conflicting Mention Selection",
                "Do not select a role or user when mention type is set to **None**.",
            )
        final_text = cleaned_body
        allowed = discord.AllowedMentions.none()

    elif mention_type == "everyone":
        if role is not None or user is not None:
            raise AnnouncementError(
                "Conflicting Mention Selection",
                "Do not select a role or user when mention type is set to **Everyone**.",
            )
        if cleaned_body.lstrip().startswith("@everyone"):
            final_text = cleaned_body
        else:
            final_text = f"@everyone\n\n{cleaned_body}"
        allowed = discord.AllowedMentions(everyone=True, users=False, roles=False)

    elif mention_type == "role":
        if role is None:
            raise AnnouncementError(
                "Missing Role",
                "Please select a role when mention type is set to **Role**.",
            )
        if user is not None:
            raise AnnouncementError(
                "Conflicting Mention Selection",
                "Do not select a user when mention type is set to **Role**.",
            )
        if role.is_default():
            raise AnnouncementError(
                "Use Everyone Mention",
                "To ping `@everyone`, select **Everyone** as the mention type instead of the `@everyone` role.",
            )
        mention_str = role.mention
        if cleaned_body.lstrip().startswith(mention_str):
            final_text = cleaned_body
        else:
            final_text = f"{mention_str}\n\n{cleaned_body}"
        allowed = discord.AllowedMentions(everyone=False, users=False, roles=[role])

    else:  # mention_type == "user"
        if user is None:
            raise AnnouncementError(
                "Missing User",
                "Please select a member when mention type is set to **User**.",
            )
        if role is not None:
            raise AnnouncementError(
                "Conflicting Mention Selection",
                "Do not select a role when mention type is set to **User**.",
            )
        mention_str = user.mention
        if cleaned_body.lstrip().startswith(mention_str):
            final_text = cleaned_body
        else:
            final_text = f"{mention_str}\n\n{cleaned_body}"
        allowed = discord.AllowedMentions(everyone=False, users=[user], roles=False)

    if len(final_text) > MAX_DISCORD_MESSAGE_LENGTH:
        raise AnnouncementError(
            "Message Too Long",
            f"Your announcement is **{len(final_text)}/{MAX_DISCORD_MESSAGE_LENGTH}** characters "
            "(including any selected mention). Discord limits messages to 2,000 characters — please shorten it.",
        )

    return final_text, allowed


def validate_announcement_targets(
    guild: discord.Guild,
    actor: discord.Member,
    channel: object,
    mention_type: str,
    role: Optional[discord.Role] = None,
    user: Optional[discord.Member] = None,
) -> Union[discord.TextChannel, discord.Thread]:
    """Validates admin authorization, same-server targets, channel type, and bot permissions."""
    if not actor.guild_permissions.administrator:
        raise AnnouncementError(
            "Permission Denied",
            "You need the **Administrator** permission to send announcements!",
        )

    target_guild = getattr(channel, "guild", None)
    if target_guild is None or target_guild.id != guild.id:
        raise AnnouncementError(
            "Invalid Target Server",
            "You can only send announcements to channels belonging to this server!",
        )

    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        raise AnnouncementError(
            "Unsupported Channel Type",
            "That channel is not a supported text channel! Please choose a text channel or thread.",
        )

    if mention_type == "none" and (role is not None or user is not None):
        raise AnnouncementError(
            "Conflicting Mention Selection",
            "Do not select a role or user when mention type is set to **None**.",
        )
    if mention_type == "everyone" and (role is not None or user is not None):
        raise AnnouncementError(
            "Conflicting Mention Selection",
            "Do not select a role or user when mention type is set to **Everyone**.",
        )
    if mention_type == "role":
        if role is None:
            raise AnnouncementError("Missing Role", "Please select a role when mention type is set to **Role**.")
        if user is not None:
            raise AnnouncementError("Conflicting Mention Selection", "Do not select a user when mention type is set to **Role**.")
        if role.guild.id != guild.id:
            raise AnnouncementError("Invalid Role", "The selected role does not belong to this server!")
        if role.is_default():
            raise AnnouncementError(
                "Use Everyone Mention",
                "To ping `@everyone`, select **Everyone** as the mention type instead of the `@everyone` role.",
            )
    if mention_type == "user":
        if user is None:
            raise AnnouncementError("Missing User", "Please select a member when mention type is set to **User**.")
        if role is not None:
            raise AnnouncementError("Conflicting Mention Selection", "Do not select a role when mention type is set to **User**.")
        if user.guild.id != guild.id:
            raise AnnouncementError("Invalid User", "The selected member does not belong to this server!")

    bot_member = guild.me
    if bot_member is not None:
        perms = channel.permissions_for(bot_member)
        can_send = perms.send_messages_in_threads if isinstance(channel, discord.Thread) else perms.send_messages
        if not perms.view_channel or not can_send:
            raise AnnouncementError(
                "Missing Bot Permission",
                f"I don't have permission to view or send messages in {channel.mention}!",
            )
        if mention_type == "everyone" and not perms.mention_everyone:
            raise AnnouncementError(
                "Missing Mention Permission",
                f"I need the **Mention Everyone** permission in {channel.mention} to send an `@everyone` announcement!",
            )
        if mention_type == "role" and role is not None and not role.mentionable and not perms.mention_everyone:
            raise AnnouncementError(
                "Missing Mention Permission",
                f"I need the **Mention Everyone** permission in {channel.mention} (or the role must be mentionable) to ping {role.mention}!",
            )

    return channel


class AnnouncementModal(discord.ui.Modal, title="✨ Compose Mimi Announcement"):
    """Multi-line paragraph composer modal when `/say` is invoked without inline message."""

    announcement_body = discord.ui.TextInput(
        label="Announcement Message",
        style=discord.TextStyle.paragraph,
        placeholder="Write your multi-line announcement here...\nSupports blank lines, emojis, Markdown & links!",
        required=True,
        max_length=MAX_DISCORD_MESSAGE_LENGTH,
    )

    def __init__(
        self,
        cog: "AdminCog",
        channel: Union[discord.TextChannel, discord.Thread],
        mention_type: str,
        role: Optional[discord.Role],
        user: Optional[discord.Member],
    ) -> None:
        super().__init__()
        self.cog = cog
        self.target_channel = channel
        self.mention_type = mention_type
        self.role = role
        self.user = user

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                embed=error_embed("Server Only", "This command can only be used inside a server!"),
                ephemeral=True,
            )
            return

        try:
            embed = await self.cog.deliver_announcement(
                guild=interaction.guild,
                actor=interaction.user,
                channel=self.target_channel,
                body=str(self.announcement_body.value),
                mention_type=self.mention_type,
                role=self.role,
                user=self.user,
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except AnnouncementError as err:
            await interaction.response.send_message(
                embed=error_embed(err.title, err.description),
                ephemeral=True,
            )


class AdminCog(commands.Cog, name="admin"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def deliver_announcement(
        self,
        guild: discord.Guild,
        actor: discord.Member,
        channel: object,
        body: str,
        mention_type: str,
        role: Optional[discord.Role] = None,
        user: Optional[discord.Member] = None,
    ) -> discord.Embed:
        """Validates permissions/targets, sends the announcement safely, and returns a confirmation embed."""
        target_channel = validate_announcement_targets(
            guild=guild,
            actor=actor,
            channel=channel,
            mention_type=mention_type,
            role=role,
            user=user,
        )
        final_text, allowed_mentions = build_announcement_payload(
            body=body,
            mention_type=mention_type,
            role=role,
            user=user,
        )

        try:
            await target_channel.send(final_text, allowed_mentions=allowed_mentions)
        except discord.Forbidden:
            raise AnnouncementError(
                "Missing Bot Permission",
                f"I don't have permission to send messages in {target_channel.mention}!",
            )
        except discord.HTTPException as err:
            logger.error(f"[Admin] Failed to send announcement to {target_channel.id}: {err}")
            raise AnnouncementError(
                "Send Failed",
                "Failed to deliver the announcement due to a Discord API error. Please try again.",
            )

        logger.info(
            f"[Admin] {actor} sent announcement (mention={mention_type}) to #{target_channel.name} ({target_channel.id}) in {guild.name}."
        )
        return confirmation_embed(
            "Announcement Sent",
            f"✨ Announcement successfully sent to {target_channel.mention}!",
        )

    @app_commands.command(
        name="say",
        description="Send a formatted multi-line announcement to a channel in this server (Admin only).",
    )
    @app_commands.guild_only()
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.describe(
        channel="Target text channel or thread in this server",
        mention_type="Who to mention at the top of the announcement",
        message="Announcement text (paste multi-line text, or leave blank to open the multi-line composer)",
        role="Select a server role (required only when Mention Type is Role)",
        user="Select a server member (required only when Mention Type is User)",
    )
    @app_commands.choices(mention_type=MENTION_CHOICES)
    async def say_slash(
        self,
        interaction: discord.Interaction,
        channel: Union[discord.TextChannel, discord.Thread],
        mention_type: app_commands.Choice[str],
        message: Optional[str] = None,
        role: Optional[discord.Role] = None,
        user: Optional[discord.Member] = None,
    ) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                embed=error_embed("Server Only", "This command can only be used inside a server!"),
                ephemeral=True,
            )
            return

        m_type = mention_type.value

        try:
            validated_channel = validate_announcement_targets(
                guild=interaction.guild,
                actor=interaction.user,
                channel=channel,
                mention_type=m_type,
                role=role,
                user=user,
            )
        except AnnouncementError as err:
            await interaction.response.send_message(
                embed=error_embed(err.title, err.description),
                ephemeral=True,
            )
            return

        # If no inline message was supplied, open the native multi-line paragraph composer modal
        if message is None:
            modal = AnnouncementModal(
                cog=self,
                channel=validated_channel,
                mention_type=m_type,
                role=role,
                user=user,
            )
            await interaction.response.send_modal(modal)
            return

        try:
            embed = await self.deliver_announcement(
                guild=interaction.guild,
                actor=interaction.user,
                channel=validated_channel,
                body=message,
                mention_type=m_type,
                role=role,
                user=user,
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except AnnouncementError as err:
            await interaction.response.send_message(
                embed=error_embed(err.title, err.description),
                ephemeral=True,
            )

    @say_slash.error
    async def say_slash_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            embed = error_embed(
                "Permission Denied",
                "You need the **Administrator** permission to use `/say`!",
            )
        elif isinstance(error, app_commands.NoPrivateMessage):
            embed = error_embed("Server Only", "This command can only be used inside a server!")
        else:
            original = getattr(error, "original", error)
            logger.error(f"[Admin] Unexpected error in /say: {original}")
            embed = error_embed(
                "Command Error",
                "Something went wrong while running `/say`. Please try again!",
            )

        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)

    @commands.command(
        name="say",
        usage=">say <channel_id> [--everyone | --role <role_id> | --user <user_id>]\\n<message>",
        help="Send a multi-line announcement to a channel in this server (Administrator only).",
    )
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def say_prefix(self, ctx: commands.Context) -> None:
        prefix = config.prefix

        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            await ctx.reply(
                embed=error_embed("Server Only", "This command can only be used inside a server!")
            )
            return

        if not ctx.author.guild_permissions.administrator:
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Administrator** permission to use this command!",
                )
            )
            return

        # Extract everything after `<prefix>say` directly from raw message content to preserve blank lines
        raw_content = ctx.message.content
        invoked_prefix = ctx.prefix or prefix
        invoked_with = ctx.invoked_with or "say"
        header_prefix_len = len(invoked_prefix) + len(invoked_with)
        raw_after = raw_content[header_prefix_len:]

        try:
            parsed = parse_prefix_say_raw(raw_after, prefix=prefix)
        except AnnouncementError as err:
            await ctx.reply(embed=error_embed(err.title, err.description))
            return

        # Resolve target channel strictly within the current guild
        channel = ctx.guild.get_channel_or_thread(parsed.channel_id)
        if channel is None:
            other_channel = self.bot.get_channel(parsed.channel_id)
            if other_channel is not None:
                other_guild = getattr(other_channel, "guild", None)
                if other_guild is None or other_guild.id != ctx.guild.id:
                    await ctx.reply(
                        embed=error_embed(
                            "Invalid Target Server",
                            "You can only send announcements to channels belonging to this server!",
                        )
                    )
                    return

            try:
                channel = await ctx.guild.fetch_channel(parsed.channel_id)
            except discord.NotFound:
                await ctx.reply(
                    embed=error_embed(
                        "Channel Not Found",
                        f"I couldn't find a channel with ID `{parsed.channel_id}` in this server.",
                    )
                )
                return
            except discord.InvalidData:
                await ctx.reply(
                    embed=error_embed(
                        "Invalid Target Server",
                        "You can only send announcements to channels belonging to this server!",
                    )
                )
                return
            except discord.Forbidden:
                await ctx.reply(
                    embed=error_embed(
                        "Missing Permission",
                        f"I don't have permission to access channel `{parsed.channel_id}`!",
                    )
                )
                return
            except discord.HTTPException as err:
                logger.error(f"[Admin] Failed to fetch channel {parsed.channel_id}: {err}")
                await ctx.reply(
                    embed=error_embed(
                        "Discord API Error",
                        "Could not look up that channel right now. Please try again.",
                    )
                )
                return

        # Resolve optional role or member strictly within the current guild
        role: Optional[discord.Role] = None
        if parsed.role_id is not None:
            role = ctx.guild.get_role(parsed.role_id)
            if role is None:
                await ctx.reply(
                    embed=error_embed(
                        "Role Not Found",
                        f"I couldn't find a role with ID `{parsed.role_id}` in this server.",
                    )
                )
                return

        user: Optional[discord.Member] = None
        if parsed.user_id is not None:
            user = ctx.guild.get_member(parsed.user_id)
            if user is None:
                try:
                    user = await ctx.guild.fetch_member(parsed.user_id)
                except Exception:
                    user = None
            if user is None:
                await ctx.reply(
                    embed=error_embed(
                        "Member Not Found",
                        f"I couldn't find a member with ID `{parsed.user_id}` in this server.",
                    )
                )
                return

        try:
            embed = await self.deliver_announcement(
                guild=ctx.guild,
                actor=ctx.author,
                channel=channel,
                body=parsed.body,
                mention_type=parsed.mention_type,
                role=role,
                user=user,
            )
            await ctx.reply(embed=embed)
        except AnnouncementError as err:
            await ctx.reply(embed=error_embed(err.title, err.description))

    @say_prefix.error
    async def say_prefix_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.MissingPermissions):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Administrator** permission to use this command!",
                )
            )
            return

        if isinstance(error, commands.NoPrivateMessage):
            await ctx.reply(
                embed=error_embed("Server Only", "This command can only be used inside a server!")
            )
            return

        original = getattr(error, "original", error)
        logger.error(f"[Admin] Unexpected error in >say: {original}")
        await ctx.reply(
            embed=error_embed(
                "Command Error",
                "Something went wrong while running `>say`. Please try again!",
            )
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
