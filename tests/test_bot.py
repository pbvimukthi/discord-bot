from __future__ import annotations

import asyncio
import unittest
from zoneinfo import ZoneInfo

from main import EXTENSIONS, MimiBot
from src.config.config import config, validate_config
from src.config.voice_ranks import VOICE_MILESTONES, get_rank_progress
from src.database.db import init_database
from src.database.repositories.voice_repo import voice_repo
from src.services.mention_chat import get_mention_response
from src.utils.time_utils import (
    format_birthday,
    format_seconds,
    is_valid_birthday,
    parse_birthday_input,
    parse_duration,
)


class TestMimiBot(unittest.TestCase):
    def test_config_and_timezone(self) -> None:
        validate_config()
        self.assertTrue(bool(config.token))
        self.assertEqual(config.prefix, "?")
        tz = ZoneInfo(config.birthday.timezone)
        self.assertIsNotNone(tz)

    def test_database_schema_and_existing_data(self) -> None:
        init_database()
        lb = voice_repo.get_leaderboard("0", limit=5)
        self.assertIsInstance(lb, list)

    def test_time_utils(self) -> None:
        self.assertTrue(is_valid_birthday(29, 2))
        self.assertFalse(is_valid_birthday(30, 2))
        self.assertEqual(parse_birthday_input("14-11"), (14, 11))
        self.assertIsNone(parse_birthday_input("32-01"))
        self.assertEqual(format_birthday(14, 11), "14 November")
        self.assertEqual(format_seconds(3665), "1h 1m")
        self.assertEqual(parse_duration("10m"), 600)
        self.assertEqual(parse_duration("2h"), 7200)
        self.assertIsNone(parse_duration("0m"))

    def test_voice_ranks(self) -> None:
        self.assertEqual(len(VOICE_MILESTONES), 7)
        prog0 = get_rank_progress(0)
        self.assertEqual(prog0.current_rank.id, "quiet_one")
        self.assertEqual(prog0.next_rank.id, "chatterbox")  # type: ignore[union-attr]
        prog_max = get_rank_progress(250 * 3600)
        self.assertEqual(prog_max.current_rank.id, "yap_overlord")
        self.assertIsNone(prog_max.next_rank)
        self.assertEqual(prog_max.progress_percent, 100)

    def test_mention_chat(self) -> None:
        self.assertIsNotNone(get_mention_response("hiiii mimi!"))
        self.assertIsNotNone(get_mention_response("you are stupid"))
        self.assertIsNone(get_mention_response("random unrelated text"))

    def test_bot_loads_all_cogs_and_views(self) -> None:
        async def _check() -> None:
            bot = MimiBot()
            await bot.setup_hook()
            self.assertEqual(len(bot.extensions), len(EXTENSIONS))
            expected_cmds = {
                "help", "ping", "avatar", "serverinfo", "userinfo",
                "birthday", "setupvoice", "voicetime", "voicerank", "voicetop",
                "ticketpanel", "ticket",
                "warn", "warnings", "clearwarnings", "timeout", "untimeout",
                "kick", "ban", "unban", "purge",
            }
            loaded_cmds = {c.name for c in bot.commands}
            self.assertTrue(expected_cmds.issubset(loaded_cmds), f"Missing: {expected_cmds - loaded_cmds}")
            await bot.close()

        asyncio.run(_check())


if __name__ == "__main__":
    unittest.main()
