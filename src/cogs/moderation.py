from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import re

import discord
from discord.ext import commands

from src.database.repositories.warning_repo import warning_repo
from src.utils.embed_builder import create_mimi_embed, error_embed, info_embed, success_embed
from src.utils.mod_logger import log_mod_action
from src.utils.permissions import can_moderate, has_permission
from src.utils.time_utils import format_seconds, parse_duration

_USER_ID_RE = re.compile(r"^\d{17,20}$")


class ModerationCog(commands.Cog, name="moderation"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.command(
        name="warn",
        usage="?warn @user [reason]",
        help="Issues an official warning to a member and records it in SQLite.",
    )
    async def warn_cmd(
        self,
        ctx: commands.Context,
        target: discord.Member | None = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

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
                    "Please mention a member to warn (e.g. `?warn @user Inappropriate language`).",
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

    @commands.command(
        name="warnings",
        aliases=["warns"],
        usage="?warnings @user",
        help="View recorded warnings for a member.",
    )
    async def warnings_cmd(self, ctx: commands.Context, target: discord.Member | None = None) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            return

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
                    "Please mention a member whose warnings you want to check (e.g. `?warnings @user`).",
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

    @commands.command(
        name="clearwarnings",
        aliases=["clearwarns", "resetwarns"],
        usage="?clearwarnings @user",
        help="Clears all recorded warnings for a member.",
    )
    async def clearwarnings_cmd(self, ctx: commands.Context, target: discord.Member | None = None) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            return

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
                    "Please mention a member whose warnings you wish to clear (e.g. `?clearwarnings @user`).",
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

    @commands.command(
        name="timeout",
        aliases=["mute"],
        usage="?timeout @user <duration> [reason]",
        help="Times out a server member for a specified duration (e.g. 10m, 1h, 1d).",
    )
    async def timeout_cmd(
        self,
        ctx: commands.Context,
        target: discord.Member | None = None,
        duration_str: str | None = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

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
                    "Please mention a member to timeout (e.g. `?timeout @user 10m Spamming`).",
                )
            )
            return

        duration_sec = parse_duration(duration_str)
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

    @commands.command(
        name="untimeout",
        aliases=["unmute"],
        usage="?untimeout @user [reason]",
        help="Removes timeout from a member early.",
    )
    async def untimeout_cmd(
        self,
        ctx: commands.Context,
        target: discord.Member | None = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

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
                    "Please mention a member to remove timeout from (e.g. `?untimeout @user`).",
                )
            )
            return

        if not target.is_timed_out():
            await ctx.reply(
                embed=info_embed("Not Timed Out", f"{target.name} is not currently timed out.")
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

    @commands.command(
        name="kick",
        usage="?kick @user [reason]",
        help="Kicks a member from the server.",
    )
    async def kick_cmd(
        self,
        ctx: commands.Context,
        target: discord.Member | None = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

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
                    "Please mention a valid member to kick (e.g. `?kick @user Inactive`).",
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

    @commands.command(
        name="ban",
        usage="?ban @user [reason]",
        help="Bans a member from the server.",
    )
    async def ban_cmd(
        self,
        ctx: commands.Context,
        target: discord.Member | None = None,
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or ctx.guild.me is None:
            return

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
                    "Please mention a valid member to ban (e.g. `?ban @user Spamming`).",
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

    @commands.command(
        name="unban",
        usage="?unban USER_ID [reason]",
        help="Unbans a previously banned user by their Discord user ID.",
    )
    async def unban_cmd(
        self,
        ctx: commands.Context,
        user_id_str: str = "",
        *,
        reason: str = "No reason provided",
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            return

        if not has_permission(ctx.author, "ban_members"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Ban Members** permission to unban users!",
                )
            )
            return

        if not _USER_ID_RE.match(user_id_str):
            await ctx.reply(
                embed=error_embed(
                    "Invalid User ID",
                    "Please provide a valid 17-20 digit Discord User ID (e.g. `?unban 123456789012345678 Appeal approved`).",
                )
            )
            return

        user_id = int(user_id_str)
        try:
            ban_entry = await ctx.guild.fetch_ban(discord.Object(id=user_id))
        except discord.NotFound:
            await ctx.reply(
                embed=error_embed(
                    "User Not Banned",
                    f"User ID `{user_id}` does not appear to be banned in this server.",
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
                    f"Successfully unbanned **{ban_entry.user}** (`{user_id}`).",
                )
            )
        except Exception as err:
            await ctx.reply(embed=error_embed("Unban Failed", f"Could not unban user: {err}"))

    @commands.command(
        name="purge",
        aliases=["clear", "prune"],
        usage="?purge <amount>",
        help="Deletes a specified number of recent messages (1 to 100).",
    )
    async def purge_cmd(self, ctx: commands.Context, amount_str: str = "") -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member) or not isinstance(ctx.channel, discord.TextChannel):
            return

        if not has_permission(ctx.author, "manage_messages"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Manage Messages** permission to purge messages! :3",
                )
            )
            return

        if ctx.guild.me is None or not ctx.channel.permissions_for(ctx.guild.me).manage_messages:
            await ctx.reply(
                embed=error_embed(
                    "Missing Bot Permission",
                    "I do not have permission to delete messages in this channel!",
                )
            )
            return

        try:
            amount = int(amount_str)
        except ValueError:
            amount = 0

        if amount < 1 or amount > 100:
            await ctx.reply(
                embed=error_embed(
                    "Invalid Amount",
                    "Please provide a number between **1** and **100** (e.g. `?purge 25`).",
                )
            )
            return

        try:
            await ctx.message.delete()
        except Exception:
            pass

        try:
            deleted = await ctx.channel.purge(limit=amount)
            await log_mod_action(
                ctx.guild,
                "Purge Messages",
                ctx.author,
                ctx.channel.id,
                f"#{ctx.channel.name}",
                f"Purged {len(deleted)} messages.",
            )
            reply = await ctx.channel.send(
                embed=success_embed(
                    "Chat Cleared",
                    f"Successfully purged **{len(deleted)}** message(s)! 🧹",
                )
            )
            await asyncio.sleep(4)
            try:
                await reply.delete()
            except Exception:
                pass
        except Exception as err:
            await ctx.channel.send(embed=error_embed("Purge Failed", f"An error occurred: {err}"))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ModerationCog(bot))
