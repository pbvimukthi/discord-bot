from __future__ import annotations

import discord
from src.database.repositories.settings_repo import settings_repo
from src.utils.embed_builder import create_mimi_embed
from src.utils.logger import logger


async def log_mod_action(
    guild: discord.Guild,
    action_name: str,
    moderator: discord.abc.User,
    target_id: int | str,
    target_mention: str,
    reason: str | None,
    extra_fields: list[tuple[str, str, bool]] | None = None,
) -> None:
    """Sends a moderation event embed to the configured moderation log channel."""
    settings = settings_repo.get_settings(guild.id)
    log_channel_id = settings.mod_log_channel_id
    if not log_channel_id:
        return

    log_channel = guild.get_channel(log_channel_id)
    if not isinstance(log_channel, discord.abc.Messageable):
        return

    embed = create_mimi_embed(title=f"🛡️ Moderation Log: {action_name}")
    embed.add_field(name="Target", value=f"{target_mention} (`{target_id}`)", inline=True)
    embed.add_field(name="Moderator", value=f"{moderator.mention} (`{moderator.id}`)", inline=True)
    embed.add_field(name="Reason", value=reason or "No reason provided.", inline=False)

    if extra_fields:
        for name, value, inline in extra_fields:
            embed.add_field(name=name, value=value, inline=inline)

    try:
        await log_channel.send(embed=embed)
    except Exception as err:
        logger.warn(f"Failed to send log to mod log channel: {err}")
