from __future__ import annotations

import sqlite3
from pathlib import Path

_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
_DATA_DIR.mkdir(parents=True, exist_ok=True)
_DB_PATH = _DATA_DIR / "mimi.sqlite"

_connection: sqlite3.Connection | None = None


def get_db() -> sqlite3.Connection:
    """Returns the shared SQLite connection, initializing it if needed."""
    global _connection
    if _connection is None:
        _connection = sqlite3.connect(_DB_PATH, check_same_thread=False)
        _connection.row_factory = sqlite3.Row
        _connection.execute("PRAGMA journal_mode = WAL;")
        _connection.execute("PRAGMA foreign_keys = ON;")
    return _connection


def init_database() -> None:
    """Initializes database tables, constraints, and indexes."""
    conn = get_db()
    conn.executescript(
        """
        -- Guild Settings Table
        CREATE TABLE IF NOT EXISTS guild_settings (
            guild_id TEXT PRIMARY KEY,
            welcome_channel_id TEXT,
            birthday_channel_id TEXT,
            birthday_timezone TEXT DEFAULT 'Asia/Colombo',
            mod_log_channel_id TEXT,
            ticket_category_id TEXT,
            ticket_staff_role_id TEXT,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        -- Birthdays Table
        CREATE TABLE IF NOT EXISTS birthdays (
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            day INTEGER NOT NULL,
            month INTEGER NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (guild_id, user_id)
        );

        -- Birthday Announcements Log Table
        CREATE TABLE IF NOT EXISTS birthday_logs (
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            year INTEGER NOT NULL,
            sent_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (guild_id, user_id, year)
        );

        -- Active Birthday Role Assignments Table
        CREATE TABLE IF NOT EXISTS birthday_role_assignments (
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            role_id TEXT NOT NULL,
            birthday_date TEXT NOT NULL,
            assigned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (guild_id, user_id, role_id)
        );

        -- Voice Time & XP Table
        CREATE TABLE IF NOT EXISTS voice_users (
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            total_seconds INTEGER NOT NULL DEFAULT 0,
            xp INTEGER NOT NULL DEFAULT 0,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (guild_id, user_id)
        );

        -- Automatically Configured Voice Rank Roles
        CREATE TABLE IF NOT EXISTS voice_role_config (
            guild_id TEXT NOT NULL,
            role_key TEXT NOT NULL,
            role_id TEXT NOT NULL,
            PRIMARY KEY (guild_id, role_key)
        );

        -- Tickets Table
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT NOT NULL,
            channel_id TEXT NOT NULL UNIQUE,
            user_id TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            closed_at DATETIME
        );

        -- Moderation Warnings Table
        CREATE TABLE IF NOT EXISTS warnings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            moderator_id TEXT NOT NULL,
            reason TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        -- Performance Indexes
        CREATE INDEX IF NOT EXISTS idx_birthdays_date
            ON birthdays(month, day);

        CREATE INDEX IF NOT EXISTS idx_birthday_roles_date
            ON birthday_role_assignments(birthday_date);

        CREATE INDEX IF NOT EXISTS idx_voice_leaderboard
            ON voice_users(guild_id, total_seconds DESC);

        CREATE INDEX IF NOT EXISTS idx_tickets_user_status
            ON tickets(guild_id, user_id, status);

        CREATE INDEX IF NOT EXISTS idx_warnings_user
            ON warnings(guild_id, user_id);
        """
    )
    conn.commit()
    print("✅ [SQLite Database] Initialized and verified schemas successfully.")


def close_database() -> None:
    """Closes the SQLite connection cleanly."""
    global _connection
    if _connection is not None:
        _connection.close()
        _connection = None
