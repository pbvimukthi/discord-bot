from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _parse_int_env(name: str) -> int | None:
    val = os.getenv(name, "").strip()
    if not val:
        return None
    try:
        return int(val)
    except ValueError:
        return None


def parse_positive_int(raw: str | int | None) -> int | None:
    """Parses a positive integer Discord snowflake ID, returning None if missing or invalid."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if raw > 0 else None
    text = str(raw).strip()
    if not text:
        return None
    try:
        parsed = int(text)
    except ValueError:
        return None
    return parsed if parsed > 0 else None


def _parse_birthday_role_env() -> tuple[int | None, str]:
    raw = os.getenv("BIRTHDAY_ROLE_ID", "").strip()
    return parse_positive_int(raw), raw


def _resolve_prefix() -> str:
    """Returns the active command prefix. Defaults to '>' and disallows '?'."""
    raw = os.getenv("PREFIX", ">").strip()
    if not raw or raw == "?":
        if raw == "?":
            print(
                "⚠️ [Mimi Config] Legacy prefix '?' is no longer supported; using '>' instead.",
                file=sys.stderr,
            )
        return ">"
    return raw


@dataclass(frozen=True)
class ChannelsConfig:
    welcome: int | None
    birthday: int | None
    mod_log: int | None


@dataclass(frozen=True)
class BirthdayConfig:
    timezone: str
    role_id: int | None = None
    role_id_raw: str = ""


@dataclass(frozen=True)
class TicketsConfig:
    category_id: int | None
    staff_role_id: int | None


@dataclass(frozen=True)
class AIConfig:
    account_id: str
    auth_token: str
    model: str


@dataclass(frozen=True)
class BotConfig:
    token: str
    prefix: str
    sync_guild_id: int | None
    channels: ChannelsConfig
    birthday: BirthdayConfig
    tickets: TicketsConfig
    ai: AIConfig


_birthday_role_id, _birthday_role_raw = _parse_birthday_role_env()

config = BotConfig(
    token=os.getenv("DISCORD_TOKEN", "").strip(),
    prefix=_resolve_prefix(),
    sync_guild_id=_parse_int_env("SYNC_GUILD_ID"),
    channels=ChannelsConfig(
        welcome=_parse_int_env("WELCOME_CHANNEL_ID"),
        birthday=_parse_int_env("BIRTHDAY_CHANNEL_ID"),
        mod_log=_parse_int_env("MOD_LOG_CHANNEL_ID"),
    ),
    birthday=BirthdayConfig(
        timezone=os.getenv("BIRTHDAY_TIMEZONE", "Asia/Colombo").strip() or "Asia/Colombo",
        role_id=_birthday_role_id,
        role_id_raw=_birthday_role_raw,
    ),
    tickets=TicketsConfig(
        category_id=_parse_int_env("TICKET_CATEGORY_ID"),
        staff_role_id=_parse_int_env("TICKET_STAFF_ROLE_ID"),
    ),
    ai=AIConfig(
        account_id=os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip(),
        auth_token=os.getenv("CLOUDFLARE_AUTH_TOKEN", "").strip(),
        model=os.getenv("AI_MODEL", "@cf/zai-org/glm-4.7-flash").strip() or "@cf/zai-org/glm-4.7-flash",
    ),
)


def validate_config() -> None:
    """Checks required startup configuration."""
    missing: list[str] = []

    if not config.token or config.token == "your_discord_bot_token_here":
        missing.append("DISCORD_TOKEN (in your .env file)")

    if missing:
        print("\n❌ [Mimi Startup Error] Missing required configuration:", file=sys.stderr)
        for item in missing:
            print(f"   - {item}", file=sys.stderr)
        print("\nPlease create or edit your .env file with your valid credentials.\n", file=sys.stderr)
        sys.exit(1)
