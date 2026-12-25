from __future__ import annotations

import asyncio
from collections import deque
import re
import signal

import discord
from discord import app_commands
from discord.ext import commands

from src.config.config import config, validate_config
from src.database.db import close_database, init_database
from src.services.ai_service import ai_service, split_discord_message
from src.services.birthday_service import birthday_service
from src.services.ticket_service import ticket_service
from src.services.voice_service import voice_service
from src.utils.embed_builder import error_embed
from src.utils.logger import logger

EXTENSIONS = [
    "src.cogs.events",
    "src.cogs.general",
    "src.cogs.birthday",
    "src.cogs.voice",
    "src.cogs.tickets",
    "src.cogs.moderation",
    "src.cogs.admin",
]


class MimiBot(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.messages = True
        intents.message_content = True
        intents.members = True
        intents.voice_states = True
        intents.moderation = True

        super().__init__(
            command_prefix=config.prefix,
            intents=intents,
            help_command=None,
            case_insensitive=True,
        )
        self._seen_message_ids: set[int] = set()
        self._seen_message_order: deque[int] = deque()
        self._tree_synced: bool = False

    def _mark_message_seen(self, message_id: int) -> bool:
        """Returns True if message_id has already been processed."""
        if message_id in self._seen_message_ids:
            return True
        self._seen_message_ids.add(message_id)
        self._seen_message_order.append(message_id)
        if len(self._seen_message_order) > 500:
            oldest = self._seen_message_order.popleft()
            self._seen_message_ids.discard(oldest)
        return False

    async def sync_command_tree(self) -> list[app_commands.AppCommand]:
        """Synchronizes Discord slash commands (guild-scoped if SYNC_GUILD_ID is set, otherwise global)."""
        if self._tree_synced:
            return []

        try:
            if config.sync_guild_id is not None:
                guild_obj = discord.Object(id=config.sync_guild_id)
                self.tree.copy_global_to(guild=guild_obj)
                synced = await self.tree.sync(guild=guild_obj)
                logger.success(
                    f"Synchronized {len(synced)} slash command(s) to dev guild {config.sync_guild_id}."
                )
            else:
                synced = await self.tree.sync()
                logger.success(f"Synchronized {len(synced)} global slash command(s).")
            self._tree_synced = True
            return synced
        except discord.HTTPException as err:
            logger.error(f"Failed to synchronize slash commands (HTTP error): {err}")
        except Exception as err:
            logger.error(f"Failed to synchronize slash commands: {err}")
        return []

    async def on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            embed = error_embed(
                "Permission Denied",
                "You don't have the required server permissions to use this command!",
            )
        elif isinstance(error, app_commands.NoPrivateMessage):
            embed = error_embed("Server Only", "This command can only be used inside a server!")
        elif isinstance(error, app_commands.CheckFailure):
            embed = error_embed("Access Denied", "You cannot use this command here.")
        else:
            original = getattr(error, "original", error)
            cmd_name = interaction.command.name if interaction.command else "unknown"
            logger.error(f"Error executing slash command [/{cmd_name}]: {original}")
            embed = error_embed(
                "Command Error",
                "Oopsie! Something went wrong while running that command! 💕",
            )

        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception:
            pass

    async def setup_hook(self) -> None:
        # Register global app_commands error handler
        self.tree.on_error = self.on_app_command_error

        # Register persistent ticket button views
        ticket_service.register_views(self)

        # Load all extension cogs
        for ext in EXTENSIONS:
            try:
                await self.load_extension(ext)
            except Exception as err:
                logger.error(f"Error loading extension {ext}: {err}")

        logger.success(f"Loaded {len(EXTENSIONS)} extension modules.")

        # Synchronize slash commands when authenticated with Discord
        if self.application_id is not None:
            await self.sync_command_tree()

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return

        if self._mark_message_seen(message.id):
            return

        if self.user is not None and self.user in message.mentions:
            content_without_mention = re.sub(
                rf"<@!?{self.user.id}>", "", message.content
            ).strip()

            if not content_without_mention:
                return

            logger.info(f"[Mimi] Mention received from {message.author}: {content_without_mention}")
            safe_mentions = discord.AllowedMentions(
                everyone=False, users=False, roles=False, replied_user=False
            )

            typing_cm = None
            try:
                typing_cm = message.channel.typing()
                await typing_cm.__aenter__()
            except Exception:
                typing_cm = None

            try:
                ai_reply = await ai_service.ask(content_without_mention, bot_id=self.user.id)
            finally:
                if typing_cm is not None:
                    try:
                        await typing_cm.__aexit__(None, None, None)
                    except Exception:
                        pass

            chunks = split_discord_message(ai_reply)
            for idx, chunk in enumerate(chunks):
                try:
                    if idx == 0:
                        await message.reply(content=chunk, allowed_mentions=safe_mentions)
                    else:
                        await message.channel.send(content=chunk, allowed_mentions=safe_mentions)
                except discord.HTTPException:
                    try:
                        await message.channel.send(content=chunk, allowed_mentions=safe_mentions)
                    except Exception as err:
                        logger.error(f"[MIMI-AI] Failed to send AI response chunk: {err}")
                        break
                except Exception as err:
                    logger.error(f"[MIMI-AI] Failed to send AI response: {err}")
                    break
            return

        await self.process_commands(message)

    async def close(self) -> None:
        logger.warn("Shutting down Mimi gracefully...")
        birthday_service.stop()
        await voice_service.flush_all_on_shutdown()
        await ai_service.close()
        await super().close()
        close_database()
        logger.success("Mimi shut down cleanly. Bye bye! :3")


async def main() -> None:
    validate_config()
    init_database()

    bot = MimiBot()

    def _handle_signal(sig: int, _frame: object) -> None:
        logger.warn(f"Received signal {sig}. Scheduling shutdown...")
        loop = asyncio.get_event_loop()
        loop.create_task(bot.close())

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    try:
        async with bot:
            await bot.start(config.token)
    except KeyboardInterrupt:
        pass
    except Exception as err:
        logger.error(f"Fatal initialization error: {err}")
        raise


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
