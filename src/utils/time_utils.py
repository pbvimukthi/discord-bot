from __future__ import annotations

import re

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

DAYS_IN_MONTHS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

_BDAY_RE = re.compile(r"^(\d{1,2})[-/.](\d{1,2})$")
_DURATION_RE = re.compile(r"^(\d+)(s|m|h|d|w)$")

_UNIT_MULTIPLIERS = {
    "s": 1,
    "m": 60,
    "h": 3600,
    "d": 86400,
    "w": 7 * 86400,
}


def is_valid_birthday(day: int, month: int) -> bool:
    """Validates day and month, safely supporting leap day (29 Feb)."""
    if not isinstance(day, int) or not isinstance(month, int):
        return False
    if month < 1 or month > 12:
        return False
    return 1 <= day <= DAYS_IN_MONTHS[month - 1]


def format_birthday(day: int, month: int) -> str:
    """Formats day and month to a friendly string (e.g. '14 November')."""
    month_name = MONTH_NAMES[month - 1] if 1 <= month <= 12 else "Unknown"
    return f"{day} {month_name}"


def parse_birthday_input(text: str | None) -> tuple[int, int] | None:
    """Parses a string in DD-MM format into (day, month)."""
    if not text or not isinstance(text, str):
        return None
    match = _BDAY_RE.match(text.strip())
    if not match:
        return None

    day = int(match.group(1))
    month = int(match.group(2))
    if not is_valid_birthday(day, month):
        return None
    return day, month


def format_seconds(total_seconds: int) -> str:
    """Formats total seconds into a clean, human-readable duration."""
    if not total_seconds or total_seconds < 1:
        return "0 seconds"

    days = total_seconds // 86400
    hours = (total_seconds % 86400) // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60

    parts: list[str] = []
    if days > 0:
        parts.append(f"{days}d")
    if hours > 0:
        parts.append(f"{hours}h")
    if minutes > 0:
        parts.append(f"{minutes}m")
    if seconds > 0 and days == 0 and hours == 0:
        parts.append(f"{seconds}s")

    return " ".join(parts) if parts else "less than a minute"


def parse_duration(duration_str: str | None) -> int | None:
    """Parses user input like '10m', '2h', '1d' into seconds."""
    if not duration_str or not isinstance(duration_str, str):
        return None
    match = _DURATION_RE.match(duration_str.strip().lower())
    if not match:
        return None

    value = int(match.group(1))
    unit = match.group(2)
    if value <= 0:
        return None

    return value * _UNIT_MULTIPLIERS[unit]
