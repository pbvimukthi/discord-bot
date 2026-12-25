from __future__ import annotations

import discord
from discord.ext import commands

from src.config.config import config
from src.database.repositories.settings_repo import settings_repo
from src.services.birthday_service import birthday_service
from src.services.voice_service import voice_service
from src.utils.embed_builder import error_embed, welcome_embed
from src.utils.logger import logger


class EventsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._ready_once = False

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._ready_once:
            return
        self._ready_once = True

        if self.bot.user is None:
            return

        logger.success(f"Logged in as {self.bot.user} (ID: {self.bot.user.id})!")
        logger.info(f"Connected to {len(self.bot.guilds)} server(s).")

        await self.bot.change_presence(
            status=discord.Status.online,
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name=f"TechyHub™ | {config.prefix}help & /help ✨",
            ),
        )

        # Fallback slash sync if setup_hook did not run with application_id
        sync_fn = getattr(self.bot, "sync_command_tree", None)
        if callable(sync_fn):
            await sync_fn()

        birthday_service.start(self.bot)
        voice_service.start(self.bot)

        logger.success("Mimi is fully online, loaded, and ready to assist! 🌸")

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return

        guild = member.guild
        settings = settings_repo.get_settings(guild.id)
        welcome_channel_id = settings.welcome_channel_id
        if not welcome_channel_id:
            return

        channel = guild.get_channel(welcome_channel_id)
        if channel is None:
            try:
                channel = await guild.fetch_channel(welcome_channel_id)
            except Exception:
                channel = None

        if not isinstance(channel, discord.abc.Messageable):
            logger.warn(
                f"Welcome channel {welcome_channel_id} was not found or is not text-based in {guild.name}."
            )
            return

        if isinstance(channel, discord.TextChannel) and guild.me is not None:
            perms = channel.permissions_for(guild.me)
            if not (perms.send_messages and perms.view_channel):
                logger.warn(f"Missing permissions to send welcome message in #{channel.name}.")
                return

        try:
            embed = welcome_embed(member, guild)
            await channel.send(content=f"Welcome {member.mention}! 🌸", embed=embed)
            logger.info(f"Sent welcome greeting for new member {member} in {guild.name}.")
        except Exception as err:
            logger.error(f"Error sending welcome message for {member}: {err}")

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        try:
            await voice_service.handle_voice_state_update(member, before, after)
        except Exception as err:
            logger.error(f"Error handling voice_state_update event: {err}")

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError) -> None:
        if isinstance(error, commands.CommandNotFound):
            return

        # Skip global fallback if the command defines its own error handler
        if ctx.command is not None and ctx.command.has_error_handler():
            return

        if isinstance(error, commands.MissingPermissions):
            try:
                await ctx.reply(
                    embed=error_embed(
                        "Permission Denied",
                        "You don't have the required server permissions to use this command!",
                    )
                )
            except Exception:
                pass
            return

        if isinstance(error, commands.NoPrivateMessage):
            try:
                await ctx.reply(
                    embed=error_embed(
                        "Server Only",
                        "This command can only be used inside a server!",
                    )
                )
            except Exception:
                pass
            return

        original = getattr(error, "original", error)
        cmd_name = ctx.command.name if ctx.command else "unknown"
        logger.error(f"Error executing command [{cmd_name}]: {original}")

        try:
            await ctx.reply(
                embed=error_embed(
                    "Command Error",
                    "Oopsie! Something went wrong while running that command! 💕",
                )
            )
        except Exception:
            pass


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(EventsCog(bot))
