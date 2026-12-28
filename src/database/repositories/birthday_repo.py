from __future__ import annotations

from src.database.db import get_db


class BirthdayRepo:
    def set_birthday(self, guild_id: int | str, user_id: int | str, day: int, month: int) -> None:
        conn = get_db()
        conn.execute(
            """
            INSERT INTO birthdays (guild_id, user_id, day, month, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET
                day = excluded.day,
                month = excluded.month,
                updated_at = CURRENT_TIMESTAMP
            """,
            (str(guild_id), str(user_id), day, month),
        )
        conn.commit()

    def get_birthday(self, guild_id: int | str, user_id: int | str) -> dict | None:
        row = get_db().execute(
            """
            SELECT day, month, updated_at
            FROM birthdays
            WHERE guild_id = ? AND user_id = ?
            """,
            (str(guild_id), str(user_id)),
        ).fetchone()
        return dict(row) if row else None

    def remove_birthday(self, guild_id: int | str, user_id: int | str) -> bool:
        conn = get_db()
        cur = conn.execute(
            "DELETE FROM birthdays WHERE guild_id = ? AND user_id = ?",
            (str(guild_id), str(user_id)),
        )
        conn.commit()
        return cur.rowcount > 0

    def list_birthdays(self, guild_id: int | str) -> list[dict]:
        rows = get_db().execute(
            """
            SELECT user_id, day, month
            FROM birthdays
            WHERE guild_id = ?
            ORDER BY month ASC, day ASC
            """,
            (str(guild_id),),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_matching_birthdays(self, day: int, month: int) -> list[dict]:
        rows = get_db().execute(
            """
            SELECT guild_id, user_id
            FROM birthdays
            WHERE day = ? AND month = ?
            ORDER BY guild_id ASC, user_id ASC
            """,
            (day, month),
        ).fetchall()
        return [dict(r) for r in rows]

    def has_wish_been_sent(self, guild_id: int | str, user_id: int | str, year: int) -> bool:
        row = get_db().execute(
            """
            SELECT 1 FROM birthday_logs
            WHERE guild_id = ? AND user_id = ? AND year = ?
            """,
            (str(guild_id), str(user_id), year),
        ).fetchone()
        return row is not None

    def log_wish_sent(self, guild_id: int | str, user_id: int | str, year: int) -> None:
        conn = get_db()
        conn.execute(
            """
            INSERT OR IGNORE INTO birthday_logs (guild_id, user_id, year, sent_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (str(guild_id), str(user_id), year),
        )
        conn.commit()

    def record_role_assignment(
        self,
        guild_id: int | str,
        user_id: int | str,
        role_id: int | str,
        birthday_date: str,
    ) -> None:
        conn = get_db()
        conn.execute(
            """
            INSERT INTO birthday_role_assignments (guild_id, user_id, role_id, birthday_date, assigned_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(guild_id, user_id, role_id) DO UPDATE SET
                birthday_date = excluded.birthday_date,
                assigned_at = CURRENT_TIMESTAMP
            """,
            (str(guild_id), str(user_id), str(role_id), birthday_date),
        )
        conn.commit()

    def get_role_assignment(
        self,
        guild_id: int | str,
        user_id: int | str,
        role_id: int | str,
    ) -> dict | None:
        row = get_db().execute(
            """
            SELECT guild_id, user_id, role_id, birthday_date, assigned_at
            FROM birthday_role_assignments
            WHERE guild_id = ? AND user_id = ? AND role_id = ?
            """,
            (str(guild_id), str(user_id), str(role_id)),
        ).fetchone()
        return dict(row) if row else None

    def get_active_role_assignments(self) -> list[dict]:
        rows = get_db().execute(
            """
            SELECT guild_id, user_id, role_id, birthday_date, assigned_at
            FROM birthday_role_assignments
            ORDER BY birthday_date ASC, guild_id ASC, user_id ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]

    def get_expired_role_assignments(self, today_date: str) -> list[dict]:
        rows = get_db().execute(
            """
            SELECT guild_id, user_id, role_id, birthday_date, assigned_at
            FROM birthday_role_assignments
            WHERE birthday_date != ?
            ORDER BY birthday_date ASC, guild_id ASC, user_id ASC
            """,
            (today_date,),
        ).fetchall()
        return [dict(r) for r in rows]

    def remove_role_assignment(
        self,
        guild_id: int | str,
        user_id: int | str,
        role_id: int | str,
    ) -> bool:
        conn = get_db()
        cur = conn.execute(
            """
            DELETE FROM birthday_role_assignments
            WHERE guild_id = ? AND user_id = ? AND role_id = ?
            """,
            (str(guild_id), str(user_id), str(role_id)),
        )
        conn.commit()
        return cur.rowcount > 0


birthday_repo = BirthdayRepo()
