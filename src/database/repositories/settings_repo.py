from __future__ import annotations

from dataclasses import dataclass
from src.config.config import config
from src.database.db import get_db


def _to_int_or_none(value: str | int | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class GuildSettings:
    welcome_channel_id: int | None
    birthday_channel_id: int | None
    birthday_timezone: str
    mod_log_channel_id: int | None
    ticket_category_id: int | None
    ticket_staff_role_id: int | None


class SettingsRepo:
    _VALID_COLUMNS = {
        "welcome_channel_id",
        "birthday_channel_id",
        "birthday_timezone",
        "mod_log_channel_id",
        "ticket_category_id",
        "ticket_staff_role_id",
    }

    def get_settings(self, guild_id: int | str) -> GuildSettings:
        row = get_db().execute(
            """
            SELECT welcome_channel_id, birthday_channel_id, birthday_timezone,
                   mod_log_channel_id, ticket_category_id, ticket_staff_role_id
            FROM guild_settings
            WHERE guild_id = ?
            """,
            (str(guild_id),),
        ).fetchone()

        return GuildSettings(
            welcome_channel_id=_to_int_or_none(row["welcome_channel_id"]) if row and row["welcome_channel_id"] else config.channels.welcome,
            birthday_channel_id=_to_int_or_none(row["birthday_channel_id"]) if row and row["birthday_channel_id"] else config.channels.birthday,
            birthday_timezone=(row["birthday_timezone"] if row and row["birthday_timezone"] else config.birthday.timezone),
            mod_log_channel_id=_to_int_or_none(row["mod_log_channel_id"]) if row and row["mod_log_channel_id"] else config.channels.mod_log,
            ticket_category_id=_to_int_or_none(row["ticket_category_id"]) if row and row["ticket_category_id"] else config.tickets.category_id,
            ticket_staff_role_id=_to_int_or_none(row["ticket_staff_role_id"]) if row and row["ticket_staff_role_id"] else config.tickets.staff_role_id,
        )

    def update_setting(self, guild_id: int | str, column: str, value: str | None) -> None:
        if column not in self._VALID_COLUMNS:
            raise ValueError(f"Invalid setting column: {column}")

        conn = get_db()
        conn.execute(
            f"""
            INSERT INTO guild_settings (guild_id, {column}, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(guild_id) DO UPDATE SET
                {column} = excluded.{column},
                updated_at = CURRENT_TIMESTAMP
            """,
            (str(guild_id), value),
        )
        conn.commit()


settings_repo = SettingsRepo()
