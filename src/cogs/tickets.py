import asyncio
from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from src.config.config import config
from src.database.repositories.ticket_repo import ticket_repo
from src.services.ticket_service import TicketCloseView, TicketClosedView, ticket_service
from src.utils.embed_builder import confirmation_embed, error_embed, info_embed
from src.utils.permissions import has_permission


class TicketsCog(commands.Cog, name="tickets"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.hybrid_command(
        name="ticketpanel",
        aliases=["ticketsetup", "ticketsend"],
        usage=">ticketpanel",
        help="Deploys the interactive ticket creation panel in the current channel (Admin only).",
    )
    @commands.guild_only()
    async def ticketpanel_cmd(self, ctx: commands.Context) -> None:
        if not isinstance(ctx.author, discord.Member) or not has_permission(ctx.author, "manage_guild"):
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Manage Server** permission to deploy the ticket panel! :3",
                ),
                ephemeral=bool(ctx.interaction),
            )
            return

        try:
            await ticket_service.send_ticket_panel(ctx.channel)
            if ctx.interaction is not None:
                await ctx.send(
                    embed=confirmation_embed(
                        "Ticket Panel Deployed",
                        "The interactive ticket panel has been posted in this channel! ✨",
                    ),
                    ephemeral=True,
                )
            else:
                try:
                    await ctx.message.delete()
                except Exception:
                    pass
        except Exception as err:
            await ctx.reply(
                embed=error_embed("Setup Failed", f"Could not create ticket panel: {err}"),
                ephemeral=bool(ctx.interaction),
            )

    @commands.hybrid_command(
        name="ticket",
        usage=">ticket <close|reopen|delete>",
        help="Manage tickets via commands (close, reopen, delete).",
    )
    @commands.guild_only()
    @app_commands.describe(action="Action to perform on this ticket channel")
    async def ticket_cmd(
        self,
        ctx: commands.Context,
        action: Optional[Literal["close", "reopen", "delete"]] = None,
    ) -> None:
        if ctx.guild is None or not isinstance(ctx.channel, discord.TextChannel) or not isinstance(ctx.author, discord.Member):
            return

        prefix = config.prefix
        ticket = ticket_repo.get_ticket_by_channel(ctx.channel.id)
        if not ticket:
            await ctx.reply(
                embed=error_embed(
                    "Not a Ticket Channel",
                    "This command can only be used inside an active ticket channel! :3",
                ),
                ephemeral=bool(ctx.interaction),
            )
            return

        sub = (action or "").lower()
        if sub == "close":
            if ctx.interaction is not None:
                await ctx.defer()
            ok, err_msg, embed, file = await ticket_service.close_ticket(ctx.channel, ctx.guild, ctx.author)
            if not ok or embed is None or file is None:
                await ctx.reply(embed=error_embed("Close Failed", err_msg or "Failed to close ticket."))
                return
            if ctx.interaction is not None:
                await ctx.send(embed=embed, file=file, view=TicketClosedView())
            else:
                await ctx.channel.send(embed=embed, file=file, view=TicketClosedView())
            return

        if sub == "reopen":
            ok, err_msg, embed = await ticket_service.reopen_ticket(ctx.channel, ctx.guild, ctx.author)
            if not ok or embed is None:
                await ctx.reply(embed=error_embed("Reopen Failed", err_msg or "Failed to reopen ticket."))
                return
            if ctx.interaction is not None:
                await ctx.send(embed=embed, view=TicketCloseView())
            else:
                await ctx.channel.send(embed=embed, view=TicketCloseView())
            return

        if sub == "delete":
            if not ticket_service.can_delete_ticket(ctx.guild, ctx.author):
                await ctx.reply(
                    embed=error_embed("Permission Denied", "Only authorized staff members can delete tickets! :3"),
                    ephemeral=bool(ctx.interaction),
                )
                return
            await ctx.reply(
                embed=info_embed("Deleting Ticket", "🗑️ Deleting this ticket channel in **5 seconds**... Goodbye!")
            )
            asyncio.create_task(ticket_service.delete_ticket_channel(ctx.channel))
            return

        await ctx.reply(
            embed=info_embed(
                "Ticket Command Help",
                f"Available actions: `{prefix}ticket close`, `{prefix}ticket reopen`, `{prefix}ticket delete` (or `/ticket`).",
            )
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TicketsCog(bot))
