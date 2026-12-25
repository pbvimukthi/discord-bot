from __future__ import annotations

from datetime import datetime, timezone
import discord

COLORS = {
    "mimi": 0xFFB6C1,      # Signature soft anime pink
    "success": 0x57F287,   # Discord green
    "error": 0xED4245,     # Discord red
    "warning": 0xFEE75C,   # Discord yellow
    "info": 0x5865F2,      # Blurple
    "voice": 0x9B59B6,     # Purple
}

FOOTER_TEXT = "Mimi • TechyHub™ Assistant 💕"


def create_mimi_embed(title: str | None = None, description: str | None = None) -> discord.Embed:
    """Creates a base Mimi-themed Embed."""
    embed = discord.Embed(
        title=title,
        description=description,
        color=COLORS["mimi"],
        timestamp=datetime.now(timezone.utc),
    )
    embed.set_footer(text=FOOTER_TEXT)
    return embed


def success_embed(title: str, description: str) -> discord.Embed:
    """Creates a success response embed."""
    embed = discord.Embed(
        title=f"✨ {title}",
        description=description,
        color=COLORS["success"],
        timestamp=datetime.now(timezone.utc),
    )
    embed.set_footer(text=FOOTER_TEXT)
    return embed


def error_embed(title: str, description: str) -> discord.Embed:
    """Creates a friendly error embed."""
    embed = discord.Embed(
        title=f"⚠️ {title}",
        description=description,
        color=COLORS["error"],
        timestamp=datetime.now(timezone.utc),
    )
    embed.set_footer(text=FOOTER_TEXT)
    return embed


def info_embed(title: str, description: str) -> discord.Embed:
    """Creates an info embed."""
    embed = discord.Embed(
        title=f"🌸 {title}",
        description=description,
        color=COLORS["info"],
        timestamp=datetime.now(timezone.utc),
    )
    embed.set_footer(text=FOOTER_TEXT)
    return embed
