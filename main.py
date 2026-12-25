from __future__ import annotations

import asyncio
import re
import signal

import discord
from discord.ext import commands

from src.config.config import config, validate_config
from src.database.db import close_database, init_database
from src.services.birthday_service import birthday_service
from src.services.mention_chat import get_mention_response
from src.services.ticket_service import ticket_service
from src.services.voice_service import voice_service
from src.utils.logger import logger

EXTENSIONS = [
    "src.cogs.events",
    "src.cogs.general",
    "src.cogs.birthday",
    "src.cogs.voice",
    "src.cogs.tickets",
    "src.cogs.moderation",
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

    async def setup_hook(self) -> None:
        # Register persistent ticket button views
        ticket_service.register_views(self)

        # Load all extension cogs
        for ext in EXTENSIONS:
            try:
                await self.load_extension(ext)
            except Exception as err:
                logger.error(f"Error loading extension {ext}: {err}")

        logger.success(f"Loaded {len(EXTENSIONS)} extension modules.")

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return

        if self.user is not None and self.user in message.mentions:
            content_without_mention = re.sub(
                rf"<@!?{self.user.id}>", "", message.content
            ).strip()

            logger.info(f"[Mimi] Mention received from {message.author}: {content_without_mention}")
            response = get_mention_response(content_without_mention)
            if response:
                try:
                    await message.reply(
                        content=response,
                        allowed_mentions=discord.AllowedMentions(replied_user=False),
                    )
                except Exception as err:
                    logger.error(f"[Mimi] Failed to send mention response: {err}")
                return

        await self.process_commands(message)

    async def close(self) -> None:
        logger.warn("Shutting down Mimi gracefully...")
        birthday_service.stop()
        await voice_service.flush_all_on_shutdown()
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
