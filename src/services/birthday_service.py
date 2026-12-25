from __future__ import annotations

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import discord
from discord.ext import tasks

from src.config.config import config
from src.database.repositories.birthday_repo import birthday_repo
from src.database.repositories.settings_repo import settings_repo
from src.utils.logger import logger


class BirthdayService:
    def __init__(self) -> None:
        self.client: discord.Client | None = None
        self._last_checked_date: tuple[int, int, int] | None = None

    def start(self, client: discord.Client) -> None:
        """Initializes the scheduler with the Discord client."""
        self.client = client
        timezone_name = config.birthday.timezone or "Asia/Colombo"

        if not self._daily_check_loop.is_running():
            self._daily_check_loop.start()

        logger.success(f"Birthday scheduler active with timezone [{timezone_name}].")

        # Run a check 5 seconds after startup to catch any missed wishes
        asyncio.create_task(self._startup_check())

    def stop(self) -> None:
        if self._daily_check_loop.is_running():
            self._daily_check_loop.cancel()

    async def _startup_check(self) -> None:
        await asyncio.sleep(5)
        try:
            await self.check_and_announce_birthdays()
        except Exception as err:
            logger.error(f"Error during initial startup birthday check: {err}")

    @tasks.loop(minutes=1)
    async def _daily_check_loop(self) -> None:
        timezone_name = config.birthday.timezone or "Asia/Colombo"
        try:
            tz = ZoneInfo(timezone_name)
        except Exception:
            tz = ZoneInfo("UTC")

        now = datetime.now(tz)
        today_key = (now.year, now.month, now.day)

        if now.hour == 0 and now.minute == 0 and self._last_checked_date != today_key:
            self._last_checked_date = today_key
            logger.info(f"Running scheduled daily birthday check ({timezone_name})...")
            await self.check_and_announce_birthdays()

    async def check_and_announce_birthdays(self) -> None:
        """Checks for members with birthdays today and sends announcements."""
        if self.client is None:
            return

        timezone_name = config.birthday.timezone or "Asia/Colombo"
        try:
            tz = ZoneInfo(timezone_name)
        except Exception:
            tz = ZoneInfo("UTC")

        now = datetime.now(tz)
        day, month, year = now.day, now.month, now.year
        is_leap_year = (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)

        matching_records = birthday_repo.get_matching_birthdays(day, month)

        # If it's Feb 28 on a non-leap year, also celebrate Feb 29 birthdays
        if not is_leap_year and month == 2 and day == 28:
            matching_records.extend(birthday_repo.get_matching_birthdays(29, 2))

        if not matching_records:
            return

        for record in matching_records:
            guild_id = int(record["guild_id"])
            user_id = int(record["user_id"])

            if birthday_repo.has_wish_been_sent(guild_id, user_id, year):
                continue

            try:
                guild = self.client.get_guild(guild_id) or await self.client.fetch_guild(guild_id)
            except Exception:
                guild = None
            if guild is None:
                continue

            try:
                member = guild.get_member(user_id) or await guild.fetch_member(user_id)
            except Exception:
                member = None
            if member is None:
                logger.info(f"Birthday member {user_id} is no longer in guild {guild_id}; skipping.")
                continue

            settings = settings_repo.get_settings(guild_id)
            channel_id = settings.birthday_channel_id
            if not channel_id:
                logger.warn(f"No birthday channel configured for guild {guild.name} ({guild_id}).")
                continue

            channel = guild.get_channel(channel_id)
            if channel is None:
                try:
                    channel = await guild.fetch_channel(channel_id)
                except Exception:
                    channel = None

            if not isinstance(channel, discord.abc.Messageable):
                logger.warn(f"Birthday channel {channel_id} not found or not text-based in {guild.name}.")
                continue

            try:
                message = (
                    f"HAPPY BIRTHDAY <@{user_id}> pookie!! 🎂💕 "
                    "Hope your special day is filled with happiness, fun, and lots of cake!! :3 "
                )
                await channel.send(message)
                birthday_repo.log_wish_sent(guild_id, user_id, year)
                logger.success(f"Sent birthday announcement for {member} in {guild.name}.")
            except Exception as err:
                logger.error(f"Error processing birthday wish for user {user_id} in guild {guild_id}: {err}")


birthday_service = BirthdayService()
