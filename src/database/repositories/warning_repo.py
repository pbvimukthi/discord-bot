from __future__ import annotations

from src.database.db import get_db


class WarningRepo:
    def add_warning(
        self,
        guild_id: int | str,
        user_id: int | str,
        moderator_id: int | str,
        reason: str,
    ) -> int:
        conn = get_db()
        cur = conn.execute(
            """
            INSERT INTO warnings (guild_id, user_id, moderator_id, reason, created_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (str(guild_id), str(user_id), str(moderator_id), reason),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_warnings(self, guild_id: int | str, user_id: int | str) -> list[dict]:
        rows = get_db().execute(
            """
            SELECT id, moderator_id, reason, created_at
            FROM warnings
            WHERE guild_id = ? AND user_id = ?
            ORDER BY created_at DESC
            """,
            (str(guild_id), str(user_id)),
        ).fetchall()
        return [dict(r) for r in rows]

    def clear_warnings(self, guild_id: int | str, user_id: int | str) -> int:
        conn = get_db()
        cur = conn.execute(
            "DELETE FROM warnings WHERE guild_id = ? AND user_id = ?",
            (str(guild_id), str(user_id)),
        )
        conn.commit()
        return cur.rowcount

    def count_warnings(self, guild_id: int | str, user_id: int | str) -> int:
        row = get_db().execute(
            """
            SELECT COUNT(*) as count
            FROM warnings
            WHERE guild_id = ? AND user_id = ?
            """,
            (str(guild_id), str(user_id)),
        ).fetchone()
        return int(row["count"]) if row else 0


warning_repo = WarningRepo()
