from __future__ import annotations

import time
from dataclasses import dataclass

import discord
from discord.ext import tasks

from src.config.voice_ranks import VOICE_MILESTONES
from src.database.repositories.voice_repo import voice_repo
from src.utils.logger import logger


@dataclass
class VoiceSession:
    guild_id: int
    user_id: int
    start_time: float
    channel_id: int


class VoiceService:
    def __init__(self) -> None:
        self.client: discord.Client | None = None
        # Key: (guild_id, user_id)
        self.active_sessions: dict[tuple[int, int], VoiceSession] = {}

    def start(self, client: discord.Client) -> None:
        """Initializes voice tracking and periodic database persistence."""
        self.client = client
        self.sync_current_voice_members()

        if not self._flush_loop.is_running():
            self._flush_loop.start()

        logger.success("Voice tracking service initialized with periodic flush.")

    def sync_current_voice_members(self) -> None:
        """Tracks members already connected when Mimi starts."""
        if self.client is None:
            return

        for guild in self.client.guilds:
            afk_id = guild.afk_channel.id if guild.afk_channel else None
            for channel in list(guild.voice_channels) + list(guild.stage_channels):
                if afk_id and channel.id == afk_id:
                    continue
                for member in channel.members:
                    if member.bot:
                        continue
                    key = (guild.id, member.id)
                    if key not in self.active_sessions:
                        self.start_session(key, guild.id, member.id, channel.id)

    async def handle_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        """Handles voice joins, leaves, and channel switches."""
        if member.bot:
            return

        guild = member.guild
        key = (guild.id, member.id)
        afk_id = guild.afk_channel.id if guild.afk_channel else None

        old_ch = before.channel
        new_ch = after.channel
        is_old_afk = old_ch is not None and afk_id == old_ch.id
        is_new_afk = new_ch is not None and afk_id == new_ch.id

        # Leaving voice or moving into the AFK channel
        if (new_ch is None or is_new_afk) and old_ch is not None and not is_old_afk:
            await self.end_session(key, guild, member, remove=True)
            return

        # Joining voice or returning from AFK
        if new_ch is not None and not is_new_afk and (old_ch is None or is_old_afk):
            self.start_session(key, guild.id, member.id, new_ch.id)
            return

        # Switching between active voice channels
        if (
            old_ch is not None
            and new_ch is not None
            and old_ch.id != new_ch.id
            and not is_new_afk
            and not is_old_afk
        ):
            await self.end_session(key, guild, member, remove=False)
            self.start_session(key, guild.id, member.id, new_ch.id)

    def start_session(self, key: tuple[int, int], guild_id: int, user_id: int, channel_id: int) -> None:
        self.active_sessions[key] = VoiceSession(
            guild_id=guild_id,
            user_id=user_id,
            start_time=time.time(),
            channel_id=channel_id,
        )

    async def end_session(
        self,
        key: tuple[int, int],
        guild: discord.Guild,
        member: discord.Member,
        remove: bool = True,
    ) -> None:
        session = self.active_sessions.get(key)
        if session is None:
            return

        elapsed_seconds = int(time.time() - session.start_time)
        if remove:
            self.active_sessions.pop(key, None)
        else:
            session.start_time = time.time()

        if elapsed_seconds < 10:
            return

        earned_xp = elapsed_seconds // 6
        updated_stats = voice_repo.add_voice_time(guild.id, member.id, elapsed_seconds, earned_xp)
        await self.check_milestone_roles(guild, member, updated_stats["total_seconds"])

    @tasks.loop(seconds=60)
    async def _flush_loop(self) -> None:
        await self.flush_active_sessions()

    async def flush_active_sessions(self) -> None:
        """Saves active sessions every 60 seconds."""
        if self.client is None:
            return

        now = time.time()
        for key, session in list(self.active_sessions.items()):
            elapsed_seconds = int(now - session.start_time)
            if elapsed_seconds < 15:
                continue

            session.start_time = now
            earned_xp = elapsed_seconds // 6

            try:
                updated = voice_repo.add_voice_time(
                    session.guild_id,
                    session.user_id,
                    elapsed_seconds,
                    earned_xp,
                )
                guild = self.client.get_guild(session.guild_id)
                member = guild.get_member(session.user_id) if guild else None
                if guild and member:
                    await self.check_milestone_roles(guild, member, updated["total_seconds"])
            except Exception as err:
                logger.error(f"Failed to flush voice session for {session.user_id}: {err}")

    async def flush_all_on_shutdown(self) -> None:
        """Saves remaining sessions before shutdown."""
        if self._flush_loop.is_running():
            self._flush_loop.cancel()

        logger.info("Flushing all active voice sessions before shutdown...")
        now = time.time()

        for session in list(self.active_sessions.values()):
            elapsed_seconds = int(now - session.start_time)
            if elapsed_seconds < 10:
                continue
            earned_xp = elapsed_seconds // 6
            try:
                voice_repo.add_voice_time(
                    session.guild_id,
                    session.user_id,
                    elapsed_seconds,
                    earned_xp,
                )
            except Exception as err:
                logger.error(f"Failed to save shutdown session for {session.user_id}: {err}")

        self.active_sessions.clear()
        logger.success("All active voice sessions processed for shutdown.")

    async def check_milestone_roles(
        self,
        guild: discord.Guild,
        member: discord.Member,
        total_seconds: int,
    ) -> None:
        """Checks milestone thresholds and awards unlocked roles (retaining previous roles)."""
        bot_member = guild.me
        if bot_member is None:
            return

        for milestone in VOICE_MILESTONES:
            if total_seconds < milestone.required_seconds:
                continue

            role_id = voice_repo.get_voice_role(guild.id, milestone.role_key)
            if not role_id:
                continue

            if any(r.id == role_id for r in member.roles):
                continue

            role = guild.get_role(role_id)
            if role is None:
                logger.warn(f"Voice role {milestone.name} ({role_id}) was not found in {guild.name}.")
                continue

            if role.position >= bot_member.top_role.position:
                logger.warn(
                    f"Cannot assign {role.name} in {guild.name}. "
                    "Move Mimi's highest role above the voice rank roles."
                )
                continue

            try:
                await member.add_roles(role, reason=f"Unlocked voice milestone: {milestone.name}")
                logger.success(f"Awarded {milestone.name} to {member} in {guild.name}!")
                try:
                    await member.send(
                        f"🎉 Congratulations! You unlocked the **{milestone.name}** role "
                        f"in **{guild.name}** for your voice activity! 💕"
                    )
                except Exception:
                    pass
            except Exception as err:
                logger.error(f"Failed to assign {role.name} to {member}: {err}")


voice_service = VoiceService()
