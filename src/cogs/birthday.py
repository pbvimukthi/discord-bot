from __future__ import annotations

import discord
from discord.ext import commands

from src.config.config import config
from src.database.repositories.birthday_repo import birthday_repo
from src.utils.embed_builder import create_mimi_embed, error_embed, info_embed, success_embed
from src.utils.permissions import has_permission
from src.utils.time_utils import format_birthday, parse_birthday_input


class BirthdayCog(commands.Cog, name="birthday"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.command(
        name="birthday",
        aliases=["bday"],
        usage="?birthday [set|remove|list|help] [args]",
        help="Manage, view, and list server member birthdays.",
    )
    async def birthday_cmd(self, ctx: commands.Context, *args: str) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            return

        prefix = config.prefix
        sub = args[0].lower() if args else ""
        guild_id = ctx.guild.id
        author_id = ctx.author.id
        is_admin = has_permission(ctx.author, "manage_guild")

        # 1. ?birthday help
        if sub == "help":
            embed = create_mimi_embed(
                title="🎂 Mimi Birthday System Commands",
                description="Never miss a friend's special day! Here are the commands available:",
            )
            embed.add_field(
                name="Member Commands",
                value=(
                    f"`{prefix}birthday` — View your registered birthday.\n"
                    f"`{prefix}birthday set DD-MM` — Register or update your birthday (e.g. `{prefix}birthday set 25-12`).\n"
                    f"`{prefix}birthday remove` — Delete your registered birthday.\n"
                    f"`{prefix}birthday help` — Show this help message."
                ),
                inline=False,
            )
            embed.add_field(
                name="Admin Commands (Requires Manage Server)",
                value=(
                    f"`{prefix}birthday set @user DD-MM` — Register a birthday on behalf of another member.\n"
                    f"`{prefix}birthday remove @user` — Remove another member's birthday.\n"
                    f"`{prefix}birthday list` — View all registered server birthdays."
                ),
                inline=False,
            )
            await ctx.reply(embed=embed)
            return

        # 2. ?birthday set ...
        if sub == "set":
            mentioned = ctx.message.mentions[0] if ctx.message.mentions else None
            if mentioned is not None:
                if not is_admin:
                    await ctx.reply(
                        embed=error_embed(
                            "Permission Denied",
                            "Only server moderators/admins can set birthdays for other members! :3",
                        )
                    )
                    return

                date_str = args[2] if len(args) > 2 else None
                parsed = parse_birthday_input(date_str)
                if not parsed:
                    await ctx.reply(
                        embed=error_embed(
                            "Invalid Date Format",
                            f"Please supply a valid date as `DD-MM` (e.g. `{prefix}birthday set @user 14-11`). Leap days like `29-02` are supported!",
                        )
                    )
                    return

                day, month = parsed
                existing = birthday_repo.get_birthday(guild_id, mentioned.id)
                birthday_repo.set_birthday(guild_id, mentioned.id, day, month)

                notice = (
                    f"Updated {mentioned.name}'s birthday from **{format_birthday(existing['day'], existing['month'])}** "
                    f"to **{format_birthday(day, month)}**! 🎉"
                    if existing
                    else f"Successfully registered {mentioned.name}'s birthday as **{format_birthday(day, month)}**! 🎂"
                )
                await ctx.reply(embed=success_embed("Birthday Registered", notice))
                return

            date_str = args[1] if len(args) > 1 else None
            parsed = parse_birthday_input(date_str)
            if not parsed:
                await ctx.reply(
                    embed=error_embed(
                        "Invalid Date Format",
                        f"Please enter your birthday in `DD-MM` format (e.g., `{prefix}birthday set 24-08`). Leap days like `29-02` are valid! :3",
                    )
                )
                return

            day, month = parsed
            existing = birthday_repo.get_birthday(guild_id, author_id)
            birthday_repo.set_birthday(guild_id, author_id, day, month)

            notice = (
                f"Your birthday has been updated to **{format_birthday(day, month)}**! 🎂💕"
                if existing
                else f"Yay! I have saved your birthday as **{format_birthday(day, month)}**! I won't forget to celebrate your special day! 💕"
            )
            await ctx.reply(embed=success_embed("Birthday Saved", notice))
            return

        # 3. ?birthday remove ...
        if sub in ("remove", "delete"):
            mentioned = ctx.message.mentions[0] if ctx.message.mentions else None
            if mentioned is not None:
                if not is_admin:
                    await ctx.reply(
                        embed=error_embed(
                            "Permission Denied",
                            "Only administrators can remove other members' birthdays!",
                        )
                    )
                    return

                removed = birthday_repo.remove_birthday(guild_id, mentioned.id)
                if not removed:
                    await ctx.reply(
                        embed=info_embed("Not Found", f"{mentioned.name} doesn't have a registered birthday.")
                    )
                    return

                await ctx.reply(
                    embed=success_embed("Birthday Removed", f"Removed registered birthday for {mentioned.name}.")
                )
                return

            removed = birthday_repo.remove_birthday(guild_id, author_id)
            if not removed:
                await ctx.reply(
                    embed=info_embed(
                        "No Birthday Found",
                        f"You haven't registered a birthday yet! Use `{prefix}birthday set DD-MM` to add one.",
                    )
                )
                return

            await ctx.reply(
                embed=success_embed("Birthday Removed", "I have removed your birthday from my records! :3")
            )
            return

        # 4. ?birthday list (Admin only)
        if sub == "list":
            if not is_admin:
                await ctx.reply(
                    embed=error_embed(
                        "Permission Denied",
                        "Only server moderators/admins can view the complete birthday list!",
                    )
                )
                return

            entries = birthday_repo.list_birthdays(guild_id)
            if not entries:
                await ctx.reply(
                    embed=info_embed(
                        "No Birthdays Found",
                        "No members have registered their birthdays in this server yet!",
                    )
                )
                return

            formatted = "\n".join(
                f"**{idx}.** <@{entry['user_id']}> — 🎂 **{format_birthday(entry['day'], entry['month'])}**"
                for idx, entry in enumerate(entries[:30], start=1)
            )
            embed = create_mimi_embed(
                title=f"🎂 Registered Birthdays ({len(entries)} total)",
                description=formatted,
            )
            await ctx.reply(embed=embed)
            return

        # 5. Default: View own birthday
        saved = birthday_repo.get_birthday(guild_id, author_id)
        if not saved:
            await ctx.reply(
                embed=info_embed(
                    "No Birthday Saved",
                    f"You haven't told me your birthday yet! 🥺\nRegister it anytime with `{prefix}birthday set DD-MM` (e.g. `{prefix}birthday set 15-05`).",
                )
            )
            return

        embed = create_mimi_embed(
            title="🎂 Your Registered Birthday",
            description=(
                f"Your birthday is saved as **{format_birthday(saved['day'], saved['month'])}**! 💕\n\n"
                f"Need to update it? Use `{prefix}birthday set DD-MM`."
            ),
        )
        await ctx.reply(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(BirthdayCog(bot))
