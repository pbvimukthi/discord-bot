from __future__ import annotations

from src.database.db import get_db


class TicketRepo:
    def create_ticket(self, guild_id: int | str, channel_id: int | str, user_id: int | str) -> int:
        conn = get_db()
        cur = conn.execute(
            """
            INSERT INTO tickets (guild_id, channel_id, user_id, status, created_at)
            VALUES (?, ?, ?, 'open', CURRENT_TIMESTAMP)
            """,
            (str(guild_id), str(channel_id), str(user_id)),
        )
        conn.commit()
        return int(cur.lastrowid)

    def get_active_user_ticket(self, guild_id: int | str, user_id: int | str) -> dict | None:
        row = get_db().execute(
            """
            SELECT id, channel_id, created_at
            FROM tickets
            WHERE guild_id = ? AND user_id = ? AND status = 'open'
            """,
            (str(guild_id), str(user_id)),
        ).fetchone()
        return dict(row) if row else None

    def get_ticket_by_channel(self, channel_id: int | str) -> dict | None:
        row = get_db().execute(
            """
            SELECT id, guild_id, channel_id, user_id, status, created_at, closed_at
            FROM tickets
            WHERE channel_id = ?
            """,
            (str(channel_id),),
        ).fetchone()
        return dict(row) if row else None

    def close_ticket(self, channel_id: int | str) -> None:
        conn = get_db()
        conn.execute(
            """
            UPDATE tickets
            SET status = 'closed', closed_at = CURRENT_TIMESTAMP
            WHERE channel_id = ?
            """,
            (str(channel_id),),
        )
        conn.commit()

    def reopen_ticket(self, channel_id: int | str) -> None:
        conn = get_db()
        conn.execute(
            """
            UPDATE tickets
            SET status = 'open', closed_at = NULL
            WHERE channel_id = ?
            """,
            (str(channel_id),),
        )
        conn.commit()

    def delete_ticket(self, channel_id: int | str) -> None:
        conn = get_db()
        conn.execute(
            "DELETE FROM tickets WHERE channel_id = ?",
            (str(channel_id),),
        )
        conn.commit()


ticket_repo = TicketRepo()
