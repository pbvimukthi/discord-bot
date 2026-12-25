import asyncio
from datetime import datetime, timedelta, timezone
import re
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from src.config.config import config
from src.database.repositories.warning_repo import warning_repo
from src.utils.embed_builder import create_mimi_embed, error_embed, info_embed, success_embed
from src.utils.mod_logger import log_mod_action
from src.utils.permissions import can_moderate, has_permission
from src.utils.time_utils import format_seconds, parse_duration

_USER_ID_RE = re.compile(r"^\d{17,20}$")


class ModerationCog(commands.Cog, name="moderation"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.hybrid_command(
        name="warn",
        usage=">warn @user [reason]",
        help="Issues an official warning to a member and records it in SQLite.",
    )
    @commands.guild_only()
    @app_commands.describe(target="Member to warn", reason="Reason for the warning")
    async def warn_cmd(
        self,
        ctx: commands.Context,
        target: Optional[discord.Member] = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

        prefix = config.prefix
        if not has_permission(ctx.author, "moderate_members"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Timeout/Moderate Members** permission to warn members!",
                )
            )
            return

        if target is None:
            await ctx.reply(
                embed=error_embed(
                    "Missing Target",
                    f"Please mention a member to warn (e.g. `{prefix}warn @user Inappropriate language`).",
                )
            )
            return

        allowed, block_reason = can_moderate(ctx.author, target, ctx.guild.me)
        if not allowed:
            await ctx.reply(embed=error_embed("Action Blocked", block_reason or "Cannot moderate user."))
            return

        warn_id = warning_repo.add_warning(ctx.guild.id, target.id, ctx.author.id, reason)
        total_warns = warning_repo.count_warnings(ctx.guild.id, target.id)

        try:
            await target.send(
                f"You received a warning in **{ctx.guild.name}**.\n"
                f"**Reason:** {reason}\nTotal warnings: **{total_warns}**"
            )
        except Exception:
            pass

        await log_mod_action(
            ctx.guild,
            "Warn",
            ctx.author,
            target.id,
            target.mention,
            reason,
            [
                ("Total Warnings", str(total_warns), True),
                ("Warning ID", f"#{warn_id}", True),
            ],
        )

        await ctx.reply(
            embed=success_embed(
                "Member Warned",
                f"Successfully warned **{target}**.\n**Reason:** {reason}\n**Total Warnings:** {total_warns}",
            )
        )

    @commands.hybrid_command(
        name="warnings",
        aliases=["warns"],
        usage=">warnings @user",
        help="View recorded warnings for a member.",
    )
    @commands.guild_only()
    @app_commands.describe(target="Member whose warnings you want to inspect")
    async def warnings_cmd(self, ctx: commands.Context, target: Optional[discord.Member] = None) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            return

        prefix = config.prefix
        if not has_permission(ctx.author, "moderate_members"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need moderator permissions to inspect member warnings!",
                )
            )
            return

        if target is None:
            await ctx.reply(
                embed=error_embed(
                    "Missing Target",
                    f"Please mention a member whose warnings you want to check (e.g. `{prefix}warnings @user`).",
                )
            )
            return

        warn_list = warning_repo.get_warnings(ctx.guild.id, target.id)
        if not warn_list:
            await ctx.reply(
                embed=info_embed(
                    "Clean Record! ✨",
                    f"**{target}** has no recorded warnings in this server.",
                )
            )
            return

        formatted = "\n\n".join(
            f"**#{w['id']}** [{str(w['created_at'])[:10]}] by <@{w['moderator_id']}>:\n  ↳ *{w['reason']}*"
            for w in warn_list[:15]
        )
        embed = create_mimi_embed(
            title=f"📋 Warnings for {target} ({len(warn_list)} total)",
            description=formatted,
        )
        await ctx.reply(embed=embed)

    @commands.hybrid_command(
        name="clearwarnings",
        aliases=["clearwarns", "resetwarns"],
        usage=">clearwarnings @user",
        help="Clears all recorded warnings for a member.",
    )
    @commands.guild_only()
    @app_commands.describe(target="Member whose warnings you want to clear")
    async def clearwarnings_cmd(self, ctx: commands.Context, target: Optional[discord.Member] = None) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            return

        prefix = config.prefix
        if not has_permission(ctx.author, "moderate_members"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need moderator permissions to clear warnings!",
                )
            )
            return

        if target is None:
            await ctx.reply(
                embed=error_embed(
                    "Missing Target",
                    f"Please mention a member whose warnings you wish to clear (e.g. `{prefix}clearwarnings @user`).",
                )
            )
            return

        cleared = warning_repo.clear_warnings(ctx.guild.id, target.id)
        if cleared == 0:
            await ctx.reply(
                embed=info_embed("No Warnings", f"**{target}** has no warnings to clear.")
            )
            return

        await log_mod_action(
            ctx.guild,
            "Clear Warnings",
            ctx.author,
            target.id,
            target.mention,
            f"Cleared {cleared} warnings.",
        )

        await ctx.reply(
            embed=success_embed(
                "Warnings Cleared",
                f"Successfully cleared **{cleared}** warning(s) for **{target}**! ✨",
            )
        )

    @commands.hybrid_command(
        name="timeout",
        aliases=["mute"],
        usage=">timeout @user <duration> [reason]",
        help="Times out a server member for a specified duration (e.g. 10m, 1h, 1d).",
    )
    @commands.guild_only()
    @app_commands.describe(
        target="Member to timeout",
        duration="Duration such as 10m, 2h, or 1d (max 28d)",
        reason="Reason for timeout",
    )
    async def timeout_cmd(
        self,
        ctx: commands.Context,
        target: Optional[discord.Member] = None,
        duration: Optional[str] = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

        prefix = config.prefix
        if not has_permission(ctx.author, "moderate_members"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Timeout Members** permission to use this command!",
                )
            )
            return

        if target is None:
            await ctx.reply(
                embed=error_embed(
                    "Missing Target",
                    f"Please mention a member to timeout (e.g. `{prefix}timeout @user 10m Spamming`).",
                )
            )
            return

        duration_sec = parse_duration(duration)
        if duration_sec is None:
            await ctx.reply(
                embed=error_embed(
                    "Invalid Duration",
                    "Please provide a valid duration like `10m` (minutes), `2h` (hours), or `1d` (days).",
                )
            )
            return

        if duration_sec > 28 * 86400:
            await ctx.reply(
                embed=error_embed(
                    "Duration Exceeded",
                    "Discord does not allow timeouts longer than 28 days!",
                )
            )
            return

        allowed, block_reason = can_moderate(ctx.author, target, ctx.guild.me)
        if not allowed:
            await ctx.reply(embed=error_embed("Action Blocked", block_reason or "Cannot moderate user."))
            return

        try:
            until = datetime.now(timezone.utc) + timedelta(seconds=duration_sec)
            await target.timeout(until, reason=f"{ctx.author}: {reason}")

            formatted_time = format_seconds(duration_sec)
            await log_mod_action(
                ctx.guild,
                "Timeout",
                ctx.author,
                target.id,
                target.mention,
                reason,
                [("Duration", formatted_time, True)],
            )
            await ctx.reply(
                embed=success_embed(
                    "Member Timed Out",
                    f"Successfully timed out **{target}** for **{formatted_time}**.\n**Reason:** {reason}",
                )
            )
        except Exception as err:
            await ctx.reply(embed=error_embed("Timeout Failed", f"An error occurred: {err}"))

    @commands.hybrid_command(
        name="untimeout",
        aliases=["unmute"],
        usage=">untimeout @user [reason]",
        help="Removes timeout from a member early.",
    )
    @commands.guild_only()
    @app_commands.describe(target="Member to remove timeout from", reason="Reason for removing timeout")
    async def untimeout_cmd(
        self,
        ctx: commands.Context,
        target: Optional[discord.Member] = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

        prefix = config.prefix
        if not has_permission(ctx.author, "moderate_members"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Timeout Members** permission to use this command!",
                )
            )
            return

        if target is None:
            await ctx.reply(
                embed=error_embed(
                    "Missing Target",
                    f"Please mention a member to remove timeout from (e.g. `{prefix}untimeout @user`).",
                )
            )
            return

        if not target.is_timed_out():
            await ctx.reply(
                embed=info_embed("Not Timed Out", f"{target.display_name} is not currently timed out.")
            )
            return

        allowed, block_reason = can_moderate(ctx.author, target, ctx.guild.me)
        if not allowed:
            await ctx.reply(embed=error_embed("Action Blocked", block_reason or "Cannot moderate user."))
            return

        try:
            await target.timeout(None, reason=f"{ctx.author}: {reason}")
            await log_mod_action(ctx.guild, "Untimeout", ctx.author, target.id, target.mention, reason)
            await ctx.reply(
                embed=success_embed("Timeout Removed", f"Successfully removed timeout for **{target}**.")
            )
        except Exception as err:
            await ctx.reply(embed=error_embed("Action Failed", f"Could not remove timeout: {err}"))

    @commands.hybrid_command(
        name="kick",
        usage=">kick @user [reason]",
        help="Kicks a member from the server.",
    )
    @commands.guild_only()
    @app_commands.describe(target="Member to kick", reason="Reason for kicking")
    async def kick_cmd(
        self,
        ctx: commands.Context,
        target: Optional[discord.Member] = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

        prefix = config.prefix
        if not has_permission(ctx.author, "kick_members"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Kick Members** permission to use this command! :3",
                )
            )
            return

        if target is None:
            await ctx.reply(
                embed=error_embed(
                    "Missing Target",
                    f"Please mention a valid member to kick (e.g. `{prefix}kick @user Inactive`).",
                )
            )
            return

        allowed, block_reason = can_moderate(ctx.author, target, ctx.guild.me)
        if not allowed:
            await ctx.reply(embed=error_embed("Action Blocked", block_reason or "Cannot moderate user."))
            return

        try:
            try:
                await target.send(f"You were kicked from **{ctx.guild.name}**.\nReason: {reason}")
            except Exception:
                pass

            await target.kick(reason=f"{ctx.author}: {reason}")
            await log_mod_action(ctx.guild, "Kick", ctx.author, target.id, target.mention, reason)
            await ctx.reply(
                embed=success_embed(
                    "Member Kicked",
                    f"Successfully kicked **{target}**.\n**Reason:** {reason}",
                )
            )
        except Exception as err:
            await ctx.reply(embed=error_embed("Kick Failed", f"An error occurred: {err}"))

    @commands.hybrid_command(
        name="ban",
        usage=">ban @user [reason]",
        help="Bans a member from the server.",
    )
    @commands.guild_only()
    @app_commands.describe(target="Member to ban", reason="Reason for banning")
    async def ban_cmd(
        self,
        ctx: commands.Context,
        target: Optional[discord.Member] = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

        prefix = config.prefix
        if not has_permission(ctx.author, "ban_members"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Ban Members** permission to use this command! :3",
                )
            )
            return

        if target is None:
            await ctx.reply(
                embed=error_embed(
                    "Missing Target",
                    f"Please mention a valid member to ban (e.g. `{prefix}ban @user Spamming`).",
                )
            )
            return

        allowed, block_reason = can_moderate(ctx.author, target, ctx.guild.me)
        if not allowed:
            await ctx.reply(embed=error_embed("Action Blocked", block_reason or "Cannot moderate user."))
            return

        try:
            try:
                await target.send(f"You have been banned from **{ctx.guild.name}**.\nReason: {reason}")
            except Exception:
                pass

            await target.ban(reason=f"{ctx.author}: {reason}")
            await log_mod_action(ctx.guild, "Ban", ctx.author, target.id, target.mention, reason)
            await ctx.reply(
                embed=success_embed(
                    "Member Banned",
                    f"Successfully banned **{target}**.\n**Reason:** {reason}",
                )
            )
        except Exception as err:
            await ctx.reply(embed=error_embed("Ban Failed", f"An error occurred: {err}"))

    @commands.hybrid_command(
        name="unban",
        usage=">unban USER_ID [reason]",
        help="Unbans a previously banned user by their Discord user ID.",
    )
    @commands.guild_only()
    @app_commands.describe(user_id="17-20 digit Discord user ID to unban", reason="Reason for unbanning")
    async def unban_cmd(
        self,
        ctx: commands.Context,
        user_id: str = "",
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            return

        prefix = config.prefix
        if not has_permission(ctx.author, "ban_members"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Ban Members** permission to unban users!",
                )
            )
            return

        if not _USER_ID_RE.match(user_id):
            await ctx.reply(
                embed=error_embed(
                    "Invalid User ID",
                    f"Please provide a valid 17-20 digit Discord User ID (e.g. `{prefix}unban 123456789012345678 Appeal approved`).",
                )
            )
            return

        parsed_id = int(user_id)
        try:
            ban_entry = await ctx.guild.fetch_ban(discord.Object(id=parsed_id))
        except discord.NotFound:
            await ctx.reply(
                embed=error_embed(
                    "User Not Banned",
                    f"User ID `{parsed_id}` does not appear to be banned in this server.",
                )
            )
            return
        except Exception as err:
            await ctx.reply(embed=error_embed("Unban Failed", f"Could not unban user: {err}"))
            return

        try:
            await ctx.guild.unban(ban_entry.user, reason=f"{ctx.author}: {reason}")
            await log_mod_action(
                ctx.guild,
                "Unban",
                ctx.author,
                ban_entry.user.id,
                ban_entry.user.mention,
                reason,
            )
            await ctx.reply(
                embed=success_embed(
                    "User Unbanned",
                    f"Successfully unbanned **{ban_entry.user}** (`{parsed_id}`).",
                )
            )
        except Exception as err:
            await ctx.reply(embed=error_embed("Unban Failed", f"Could not unban user: {err}"))

    @commands.hybrid_command(
        name="purge",
        aliases=["clear", "prune"],
        usage=">purge <amount>",
        help="Deletes a specified number of recent messages (1 to 100).",
    )
    @commands.guild_only()
    @app_commands.describe(amount="Number of recent messages to delete (1 to 100)")
    async def purge_cmd(self, ctx: commands.Context, amount: str = "") -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or not isinstance(ctx.channel, discord.TextChannel):
            return

        prefix = config.prefix
        if not has_permission(ctx.author, "manage_messages"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Manage Messages** permission to purge messages! :3",
                ),
                ephemeral=bool(ctx.interaction),
            )
            return

        if ctx.guild.me is None or not ctx.channel.permissions_for(ctx.guild.me).manage_messages:
            await ctx.reply(
                embed=error_embed(
                    "Missing Bot Permission",
                    "I do not have permission to delete messages in this channel!",
                ),
                ephemeral=bool(ctx.interaction),
            )
            return

        try:
            count = int(amount)
        except ValueError:
            count = 0

        if count < 1 or count > 100:
            await ctx.reply(
                embed=error_embed(
                    "Invalid Amount",
                    f"Please provide a number between **1** and **100** (e.g. `{prefix}purge 25`).",
                ),
                ephemeral=bool(ctx.interaction),
            )
            return

        if ctx.interaction is not None:
            await ctx.defer(ephemeral=True)
        else:
            try:
                await ctx.message.delete()
            except Exception:
                pass

        try:
            deleted = await ctx.channel.purge(limit=count)
            await log_mod_action(
                ctx.guild,
                "Purge Messages",
                ctx.author,
                ctx.channel.id,
                f"#{ctx.channel.name}",
                f"Purged {len(deleted)} messages.",
            )
            embed = success_embed(
                "Chat Cleared",
                f"Successfully purged **{len(deleted)}** message(s)! 🧹",
            )
            if ctx.interaction is not None:
                await ctx.send(embed=embed, ephemeral=True)
            else:
                reply = await ctx.channel.send(embed=embed)
                await asyncio.sleep(4)
                try:
                    await reply.delete()
                except Exception:
                    pass
        except Exception as err:
            if ctx.interaction is not None:
                await ctx.send(embed=error_embed("Purge Failed", f"An error occurred: {err}"), ephemeral=True)
            else:
                await ctx.channel.send(embed=error_embed("Purge Failed", f"An error occurred: {err}"))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ModerationCog(bot))
