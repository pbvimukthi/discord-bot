from __future__ import annotations

import asyncio
import io
import re
from datetime import datetime, timezone

import discord

from src.database.repositories.settings_repo import settings_repo
from src.database.repositories.ticket_repo import ticket_repo
from src.utils.embed_builder import create_mimi_embed, error_embed, success_embed
from src.utils.logger import logger

TICKET_PANEL_IMAGE = (
    "https://media.discordapp.net/attachments/1545724459791683645/"
    "1571138760547242044/techyhublogo.jpg?ex=6af9a47e&is=6af852fe"
    "&hm=271ff72697cac0f2ba7cc0b8a6429b1facb4cdca4fba611765a5693eeafd224e&format=webp"
)


class TicketCreateView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Create Ticket",
        emoji="📩",
        style=discord.ButtonStyle.primary,
        custom_id="ticket_create",
    )
    async def create_ticket_btn(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await ticket_service.handle_create_ticket(interaction)


class TicketCloseView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Close Ticket",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="ticket_close",
    )
    async def close_ticket_btn(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await ticket_service.handle_close_ticket_interaction(interaction)


class TicketClosedView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Reopen",
        emoji="🔓",
        style=discord.ButtonStyle.success,
        custom_id="ticket_reopen",
    )
    async def reopen_ticket_btn(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await ticket_service.handle_reopen_ticket_interaction(interaction)

    @discord.ui.button(
        label="Delete",
        emoji="🗑️",
        style=discord.ButtonStyle.danger,
        custom_id="ticket_delete",
    )
    async def delete_ticket_btn(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ) -> None:
        await ticket_service.handle_delete_ticket_interaction(interaction)


class TicketService:
    def register_views(self, client: discord.Client) -> None:
        """Registers persistent views so ticket buttons survive bot restarts."""
        client.add_view(TicketCreateView())
        client.add_view(TicketCloseView())
        client.add_view(TicketClosedView())

    async def send_ticket_panel(self, channel: discord.abc.Messageable) -> None:
        embed = create_mimi_embed(
            title="🎫 TechyHub™ Support & Inquiries",
            description=(
                "Need assistance, want to report an issue, or speak with our staff team?\n\n"
                "Click the button below to open a private ticket! Mimi and our friendly staff will be right with you. 💕"
            ),
        )
        embed.set_image(url=TICKET_PANEL_IMAGE)
        await channel.send(embed=embed, view=TicketCreateView())

    async def handle_create_ticket(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        member = interaction.user
        if guild is None or not isinstance(member, discord.Member):
            return

        active_ticket = ticket_repo.get_active_user_ticket(guild.id, member.id)
        if active_ticket:
            await interaction.response.send_message(
                embed=error_embed(
                    "Active Ticket Already Exists",
                    f"You already have an open ticket in <#{active_ticket['channel_id']}>! "
                    "Please use that ticket or wait for it to be resolved. :3",
                ),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)

        settings = settings_repo.get_settings(guild.id)
        category_id = settings.ticket_category_id
        staff_role_id = settings.ticket_staff_role_id

        overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                attach_files=True,
                embed_links=True,
            ),
        }

        if guild.me is not None:
            overwrites[guild.me] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                manage_channels=True,
                read_message_history=True,
                attach_files=True,
                embed_links=True,
            )

        staff_role = guild.get_role(staff_role_id) if staff_role_id else None
        if staff_role is not None:
            overwrites[staff_role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True,
                attach_files=True,
                embed_links=True,
            )

        try:
            sanitized_name = re.sub(r"[^a-z0-9]", "", member.name.lower())[:15] or "user"
            channel_name = f"ticket-{sanitized_name}"

            category = guild.get_channel(category_id) if category_id else None
            if not isinstance(category, discord.CategoryChannel):
                category = None

            ticket_channel = await guild.create_text_channel(
                name=channel_name,
                category=category,
                overwrites=overwrites,
            )

            ticket_id = ticket_repo.create_ticket(guild.id, ticket_channel.id, member.id)

            welcome_embed = create_mimi_embed(
                title=f"🎫 Ticket #{ticket_id} — Support Request",
                description=(
                    f"Heyy {member.mention}! 💕 Welcome to your private support channel.\n\n"
                    "Please describe what you need help with in detail. A member of our staff team will assist you shortly!\n\n"
                    "When this inquiry is resolved, click the **Close Ticket** button below."
                ),
            )

            staff_ping = f"<@&{staff_role_id}>" if staff_role_id else ""
            await ticket_channel.send(
                content=f"{member.mention} {staff_ping}".strip(),
                embed=welcome_embed,
                view=TicketCloseView(),
            )

            await interaction.followup.send(
                content=f"Yay! Your ticket has been created here: {ticket_channel.mention} 💕",
                ephemeral=True,
            )
        except Exception as err:
            logger.error(f"Failed to create ticket channel: {err}")
            await interaction.followup.send(
                content="Failed to create your ticket channel! Please make sure I have the **Manage Channels** permission.",
                ephemeral=True,
            )

    async def close_ticket(
        self,
        channel: discord.TextChannel,
        guild: discord.Guild,
        actor: discord.abc.User,
    ) -> tuple[bool, str | None, discord.Embed | None, discord.File | None]:
        ticket = ticket_repo.get_ticket_by_channel(channel.id)
        if not ticket:
            return False, "This channel is not an active ticket in my database!", None, None
        if ticket["status"] == "closed":
            return False, "This ticket is already closed!", None, None

        ticket_repo.close_ticket(channel.id)

        creator = guild.get_member(int(ticket["user_id"]))
        if creator is not None:
            try:
                await channel.set_permissions(creator, send_messages=False, view_channel=True)
            except Exception as err:
                logger.warn(f"Could not adjust permissions for ticket user {ticket['user_id']}: {err}")

        transcript_bytes = await self.generate_transcript(channel, ticket)
        filename = f"transcript-ticket-{ticket['id']}.txt"

        closed_embed = create_mimi_embed(
            title=f"🔒 Ticket #{ticket['id']} Closed",
            description=(
                f"This ticket was closed by {actor.mention}.\n"
                "A transcript of this conversation has been saved below. Staff can reopen or delete this ticket."
            ),
        )

        # Send copy to moderation log channel if configured
        settings = settings_repo.get_settings(guild.id)
        if settings.mod_log_channel_id:
            log_chan = guild.get_channel(settings.mod_log_channel_id)
            if isinstance(log_chan, discord.abc.Messageable):
                log_embed = create_mimi_embed(title=f"📝 Ticket #{ticket['id']} Transcript Saved")
                log_embed.add_field(name="Creator", value=f"<@{ticket['user_id']}>", inline=True)
                log_embed.add_field(name="Closed By", value=actor.mention, inline=True)
                log_embed.add_field(name="Channel", value=channel.name, inline=True)
                try:
                    await log_chan.send(
                        embed=log_embed,
                        file=discord.File(io.BytesIO(transcript_bytes), filename=filename),
                    )
                except Exception:
                    pass

        return True, None, closed_embed, discord.File(io.BytesIO(transcript_bytes), filename=filename)

    async def handle_close_ticket_interaction(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.channel, discord.TextChannel) or interaction.guild is None:
            return

        ticket = ticket_repo.get_ticket_by_channel(interaction.channel.id)
        if not ticket:
            await interaction.response.send_message(
                "This channel is not an active ticket in my database!", ephemeral=True
            )
            return
        if ticket["status"] == "closed":
            await interaction.response.send_message("This ticket is already closed!", ephemeral=True)
            return

        await interaction.response.defer()
        ok, err_msg, embed, file = await self.close_ticket(
            interaction.channel, interaction.guild, interaction.user
        )
        if not ok or embed is None or file is None:
            await interaction.followup.send(err_msg or "Failed to close ticket.", ephemeral=True)
            return

        await interaction.followup.send(embed=embed, file=file, view=TicketClosedView())

    async def reopen_ticket(
        self,
        channel: discord.TextChannel,
        guild: discord.Guild,
        actor: discord.abc.User,
    ) -> tuple[bool, str | None, discord.Embed | None]:
        ticket = ticket_repo.get_ticket_by_channel(channel.id)
        if not ticket:
            return False, "This channel is not a ticket in my database!", None

        ticket_repo.reopen_ticket(channel.id)

        creator = guild.get_member(int(ticket["user_id"]))
        if creator is not None:
            try:
                await channel.set_permissions(creator, send_messages=True, view_channel=True)
            except Exception as err:
                logger.warn(f"Could not restore permissions for ticket user {ticket['user_id']}: {err}")

        reopen_embed = success_embed(
            "Ticket Reopened",
            f"This ticket was reopened by {actor.mention}. You may now continue your conversation!",
        )
        return True, None, reopen_embed

    async def handle_reopen_ticket_interaction(self, interaction: discord.Interaction) -> None:
        if not isinstance(interaction.channel, discord.TextChannel) or interaction.guild is None:
            return

        ticket = ticket_repo.get_ticket_by_channel(interaction.channel.id)
        if not ticket:
            await interaction.response.send_message(
                "This channel is not a ticket in my database!", ephemeral=True
            )
            return

        await interaction.response.defer()
        ok, err_msg, embed = await self.reopen_ticket(
            interaction.channel, interaction.guild, interaction.user
        )
        if not ok or embed is None:
            await interaction.followup.send(err_msg or "Failed to reopen ticket.", ephemeral=True)
            return

        await interaction.followup.send(embed=embed, view=TicketCloseView())

    def can_delete_ticket(self, guild: discord.Guild, member: discord.Member) -> bool:
        settings = settings_repo.get_settings(guild.id)
        is_staff = bool(
            settings.ticket_staff_role_id
            and any(r.id == settings.ticket_staff_role_id for r in member.roles)
        )
        perms = member.guild_permissions
        is_admin = perms.administrator or perms.manage_channels
        return is_staff or is_admin

    async def delete_ticket_channel(self, channel: discord.TextChannel) -> None:
        ticket_repo.delete_ticket(channel.id)
        await asyncio.sleep(5)
        try:
            await channel.delete(reason="Ticket completed and deleted by staff.")
        except Exception as err:
            logger.error(f"Failed to delete ticket channel: {err}")

    async def handle_delete_ticket_interaction(self, interaction: discord.Interaction) -> None:
        if (
            not isinstance(interaction.channel, discord.TextChannel)
            or interaction.guild is None
            or not isinstance(interaction.user, discord.Member)
        ):
            return

        if not self.can_delete_ticket(interaction.guild, interaction.user):
            await interaction.response.send_message(
                "Only authorized staff members can delete tickets! :3", ephemeral=True
            )
            return

        await interaction.response.send_message(
            "🗑️ Deleting this ticket channel in **5 seconds**... Goodbye!"
        )
        asyncio.create_task(self.delete_ticket_channel(interaction.channel))

    async def generate_transcript(self, channel: discord.TextChannel, ticket: dict) -> bytes:
        now_str = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
        lines = [
            "================================================================================",
            f"TECHYHUB™ SUPPORT TICKET TRANSCRIPT — #{ticket['id']}",
            f"User ID: {ticket['user_id']}",
            f"Channel: #{channel.name}",
            f"Date: {now_str}",
            "================================================================================",
            "",
        ]

        try:
            messages = [msg async for msg in channel.history(limit=100, oldest_first=True)]
            for msg in messages:
                time_str = msg.created_at.strftime("%Y-%m-%d %H:%M:%S")
                author = f"{msg.author} ({msg.author.id})"
                content = msg.clean_content or "[No text content]"
                lines.append(f"[{time_str}] {author}:\n  {content}\n")
        except Exception as err:
            lines.append(f"\n[Error fetching complete history: {err}]\n")

        return "\n".join(lines).encode("utf-8")


ticket_service = TicketService()
