from __future__ import annotations

from src.database.db import get_db


class VoiceRepo:
    def add_voice_time(
        self,
        guild_id: int | str,
        user_id: int | str,
        added_seconds: int,
        added_xp: int,
    ) -> dict:
        conn = get_db()
        conn.execute(
            """
            INSERT INTO voice_users (guild_id, user_id, total_seconds, xp, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET
                total_seconds = total_seconds + excluded.total_seconds,
                xp = xp + excluded.xp,
                updated_at = CURRENT_TIMESTAMP
            """,
            (str(guild_id), str(user_id), added_seconds, added_xp),
        )
        conn.commit()
        return self.get_voice_user(guild_id, user_id)

    def get_voice_user(self, guild_id: int | str, user_id: int | str) -> dict:
        row = get_db().execute(
            """
            SELECT total_seconds, xp, updated_at
            FROM voice_users
            WHERE guild_id = ? AND user_id = ?
            """,
            (str(guild_id), str(user_id)),
        ).fetchone()
        if row:
            return dict(row)
        return {"total_seconds": 0, "xp": 0}

    def get_leaderboard(self, guild_id: int | str, limit: int = 10) -> list[dict]:
        rows = get_db().execute(
            """
            SELECT user_id, total_seconds, xp
            FROM voice_users
            WHERE guild_id = ?
            ORDER BY total_seconds DESC
            LIMIT ?
            """,
            (str(guild_id), limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_user_rank_position(self, guild_id: int | str, user_id: int | str) -> int | None:
        user = self.get_voice_user(guild_id, user_id)
        if not user or user["total_seconds"] == 0:
            return None

        row = get_db().execute(
            """
            SELECT COUNT(*) as rank_higher
            FROM voice_users
            WHERE guild_id = ? AND total_seconds > ?
            """,
            (str(guild_id), user["total_seconds"]),
        ).fetchone()
        return (row["rank_higher"] if row else 0) + 1

    def set_voice_role(self, guild_id: int | str, role_key: str, role_id: int | str) -> None:
        conn = get_db()
        conn.execute(
            """
            INSERT INTO voice_role_config (guild_id, role_key, role_id)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id, role_key)
            DO UPDATE SET role_id = excluded.role_id
            """,
            (str(guild_id), role_key, str(role_id)),
        )
        conn.commit()

    def get_voice_role(self, guild_id: int | str, role_key: str) -> int | None:
        row = get_db().execute(
            """
            SELECT role_id
            FROM voice_role_config
            WHERE guild_id = ? AND role_key = ?
            """,
            (str(guild_id), role_key),
        ).fetchone()
        return int(row["role_id"]) if row and row["role_id"] else None

    def get_voice_roles(self, guild_id: int | str) -> list[dict]:
        rows = get_db().execute(
            """
            SELECT role_key, role_id
            FROM voice_role_config
            WHERE guild_id = ?
            """,
            (str(guild_id),),
        ).fetchall()
        return [dict(r) for r in rows]


voice_repo = VoiceRepo()
