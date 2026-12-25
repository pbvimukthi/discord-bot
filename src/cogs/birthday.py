from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from src.config.config import config
from src.database.repositories.birthday_repo import birthday_repo
from src.utils.embed_builder import (
    create_mimi_embed,
    error_embed,
    help_embed,
    info_embed,
    success_embed,
)
from src.utils.permissions import has_permission
from src.utils.time_utils import format_birthday, parse_birthday_input


class BirthdayCog(commands.Cog, name="birthday"):
    birthday_group = app_commands.Group(
        name="birthday",
        description="Manage, view, and list server member birthdays.",
        guild_only=True,
    )

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _build_help_embed(self) -> discord.Embed:
        prefix = config.prefix
        embed = help_embed(
            title="Mimi Birthday System Commands",
            description="Never miss a friend's special day! Available via prefix or `/birthday` slash commands:",
        )
        embed.add_field(
            name="Member Commands",
            value=(
                f"`{prefix}birthday` • `/birthday view` — View your registered birthday.\n"
                f"`{prefix}birthday set DD-MM` • `/birthday set` — Register or update your birthday (e.g. `25-12`).\n"
                f"`{prefix}birthday remove` • `/birthday remove` — Delete your registered birthday.\n"
                f"`{prefix}birthday help` • `/birthday help` — Show this help message."
            ),
            inline=False,
        )
        embed.add_field(
            name="Admin Commands (Requires Manage Server)",
            value=(
                f"`{prefix}birthday set @user DD-MM` • `/birthday set date member` — Register another member's birthday.\n"
                f"`{prefix}birthday remove @user` • `/birthday remove member` — Remove another member's birthday.\n"
                f"`{prefix}birthday list` • `/birthday list` — View all registered server birthdays."
            ),
            inline=False,
        )
        return embed

    def _build_view_embed(self, guild_id: int, user_id: int) -> discord.Embed:
        prefix = config.prefix
        saved = birthday_repo.get_birthday(guild_id, user_id)
        if not saved:
            return info_embed(
                "No Birthday Saved",
                f"You haven't told me your birthday yet! 🥺\n"
                f"Register it anytime with `{prefix}birthday set DD-MM` or `/birthday set` (e.g. `15-05`).",
            )

        return create_mimi_embed(
            title="🎂 Your Registered Birthday",
            description=(
                f"Your birthday is saved as **{format_birthday(saved['day'], saved['month'])}**! 💕\n\n"
                f"Need to update it? Use `{prefix}birthday set DD-MM` or `/birthday set`."
            ),
        )

    def _handle_set(
        self,
        guild_id: int,
        actor: discord.Member,
        date_str: Optional[str],
        target: Optional[discord.Member],
    ) -> discord.Embed:
        prefix = config.prefix
        is_admin = has_permission(actor, "manage_guild")

        if target is not None and target.id != actor.id:
            if not is_admin:
                return error_embed(
                    "Permission Denied",
                    "Only server moderators/admins can set birthdays for other members! :3",
                )
            parsed = parse_birthday_input(date_str)
            if not parsed:
                return error_embed(
                    "Invalid Date Format",
                    f"Please supply a valid date as `DD-MM` (e.g. `{prefix}birthday set @user 14-11`). Leap days like `29-02` are supported!",
                )
            day, month = parsed
            existing = birthday_repo.get_birthday(guild_id, target.id)
            birthday_repo.set_birthday(guild_id, target.id, day, month)
            notice = (
                f"Updated {target.display_name}'s birthday from **{format_birthday(existing['day'], existing['month'])}** "
                f"to **{format_birthday(day, month)}**! 🎉"
                if existing
                else f"Successfully registered {target.display_name}'s birthday as **{format_birthday(day, month)}**! 🎂"
            )
            return success_embed("Birthday Registered", notice)

        parsed = parse_birthday_input(date_str)
        if not parsed:
            return error_embed(
                "Invalid Date Format",
                f"Please enter your birthday in `DD-MM` format (e.g. `{prefix}birthday set 24-08`). Leap days like `29-02` are valid! :3",
            )

        day, month = parsed
        existing = birthday_repo.get_birthday(guild_id, actor.id)
        birthday_repo.set_birthday(guild_id, actor.id, day, month)
        notice = (
            f"Your birthday has been updated to **{format_birthday(day, month)}**! 🎂💕"
            if existing
            else f"Yay! I have saved your birthday as **{format_birthday(day, month)}**! I won't forget to celebrate your special day! 💕"
        )
        return success_embed("Birthday Saved", notice)

    def _handle_remove(
        self,
        guild_id: int,
        actor: discord.Member,
        target: Optional[discord.Member],
    ) -> discord.Embed:
        prefix = config.prefix
        is_admin = has_permission(actor, "manage_guild")

        if target is not None and target.id != actor.id:
            if not is_admin:
                return error_embed(
                    "Permission Denied",
                    "Only administrators can remove other members' birthdays!",
                )
            removed = birthday_repo.remove_birthday(guild_id, target.id)
            if not removed:
                return info_embed("Not Found", f"{target.display_name} doesn't have a registered birthday.")
            return success_embed("Birthday Removed", f"Removed registered birthday for {target.display_name}.")

        removed = birthday_repo.remove_birthday(guild_id, actor.id)
        if not removed:
            return info_embed(
                "No Birthday Found",
                f"You haven't registered a birthday yet! Use `{prefix}birthday set DD-MM` or `/birthday set` to add one.",
            )
        return success_embed("Birthday Removed", "I have removed your birthday from my records! :3")

    def _handle_list(self, guild_id: int, actor: discord.Member) -> discord.Embed:
        if not has_permission(actor, "manage_guild"):
            return error_embed(
                "Permission Denied",
                "Only server moderators/admins can view the complete birthday list!",
            )

        entries = birthday_repo.list_birthdays(guild_id)
        if not entries:
            return info_embed(
                "No Birthdays Found",
                "No members have registered their birthdays in this server yet!",
            )

        formatted = "\n".join(
            f"**{idx}.** <@{entry['user_id']}> — 🎂 **{format_birthday(entry['day'], entry['month'])}**"
            for idx, entry in enumerate(entries[:30], start=1)
        )
        return create_mimi_embed(
            title=f"🎂 Registered Birthdays ({len(entries)} total)",
            description=formatted,
        )

    # --- Slash Commands (/birthday ...) ---

    @birthday_group.command(name="view", description="View your registered birthday.")
    async def slash_view(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            return
        await interaction.response.send_message(
            embed=self._build_view_embed(interaction.guild.id, interaction.user.id)
        )

    @birthday_group.command(name="set", description="Register or update a birthday in DD-MM format.")
    @app_commands.describe(
        date="Birthday date in DD-MM format (e.g. 25-12)",
        member="(Admin only) Member to set a birthday for",
    )
    async def slash_set(
        self,
        interaction: discord.Interaction,
        date: str,
        member: Optional[discord.Member] = None,
    ) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            return
        await interaction.response.send_message(
            embed=self._handle_set(interaction.guild.id, interaction.user, date, member)
        )

    @birthday_group.command(name="remove", description="Remove your (or another member's) registered birthday.")
    @app_commands.describe(member="(Admin only) Member whose birthday to remove")
    async def slash_remove(
        self,
        interaction: discord.Interaction,
        member: Optional[discord.Member] = None,
    ) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            return
        await interaction.response.send_message(
            embed=self._handle_remove(interaction.guild.id, interaction.user, member)
        )

    @birthday_group.command(name="list", description="(Admin) View all registered birthdays in this server.")
    async def slash_list(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            return
        await interaction.response.send_message(
            embed=self._handle_list(interaction.guild.id, interaction.user)
        )

    @birthday_group.command(name="help", description="Show birthday system command instructions.")
    async def slash_help(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(embed=self._build_help_embed())

    # --- Prefix Command (>birthday ...) ---

    @commands.command(
        name="birthday",
        aliases=["bday"],
        usage=">birthday [set|remove|list|help] [args]",
        help="Manage, view, and list server member birthdays.",
    )
    @commands.guild_only()
    async def birthday_cmd(self, ctx: commands.Context, *args: str) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            return

        sub = args[0].lower() if args else ""
        guild_id = ctx.guild.id

        if sub == "help":
            await ctx.reply(embed=self._build_help_embed())
            return

        if sub == "set":
            mentioned = ctx.message.mentions[0] if ctx.message.mentions else None
            target = mentioned if isinstance(mentioned, discord.Member) else None
            date_str = (args[2] if len(args) > 2 else None) if target is not None else (args[1] if len(args) > 1 else None)
            await ctx.reply(embed=self._handle_set(guild_id, ctx.author, date_str, target))
            return

        if sub in ("remove", "delete"):
            mentioned = ctx.message.mentions[0] if ctx.message.mentions else None
            target = mentioned if isinstance(mentioned, discord.Member) else None
            await ctx.reply(embed=self._handle_remove(guild_id, ctx.author, target))
            return

        if sub == "list":
            await ctx.reply(embed=self._handle_list(guild_id, ctx.author))
            return

        await ctx.reply(embed=self._build_view_embed(guild_id, ctx.author.id))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(BirthdayCog(bot))
