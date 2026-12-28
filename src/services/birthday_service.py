from __future__ import annotations

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import discord
from discord.ext import tasks

from src.config.config import config, parse_positive_int
from src.database.repositories.birthday_repo import birthday_repo
from src.database.repositories.settings_repo import settings_repo
from src.utils.embed_builder import birthday_embed
from src.utils.logger import logger


class BirthdayService:
    def __init__(self) -> None:
        self.client: discord.Client | None = None
        self._last_checked_date: tuple[int, int, int] | None = None
        self._startup_task: asyncio.Task[None] | None = None
        self._started: bool = False
        self._check_lock: asyncio.Lock | None = None
        self._lock_loop: asyncio.AbstractEventLoop | None = None
        self._warned_role_config_state: tuple[object, str] | None = None

    def _get_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._check_lock is None or self._lock_loop is not loop:
            self._check_lock = asyncio.Lock()
            self._lock_loop = loop
        return self._check_lock

    def _get_timezone(self) -> tuple[str, ZoneInfo]:
        timezone_name = config.birthday.timezone or "Asia/Colombo"
        try:
            return timezone_name, ZoneInfo(timezone_name)
        except Exception:
            logger.warn(
                f"Invalid BIRTHDAY_TIMEZONE ({timezone_name!r}); falling back to Asia/Colombo."
            )
            try:
                return "Asia/Colombo", ZoneInfo("Asia/Colombo")
            except Exception:
                return "UTC", ZoneInfo("UTC")

    def _get_configured_role_id(self) -> int | None:
        raw_role = config.birthday.role_id
        raw_text = getattr(config.birthday, "role_id_raw", "")
        parsed = parse_positive_int(raw_role)

        if parsed is not None:
            self._warned_role_config_state = None
            return parsed

        state = (raw_role, raw_text)
        if self._warned_role_config_state != state:
            self._warned_role_config_state = state
            invalid_value = raw_text if raw_text else (str(raw_role) if raw_role is not None else "")
            if invalid_value:
                logger.warn(
                    f"Invalid BIRTHDAY_ROLE_ID ({invalid_value!r}); "
                    "birthday role automation is disabled."
                )
            else:
                logger.warn(
                    "BIRTHDAY_ROLE_ID is not configured; birthday role automation is disabled."
                )
        return None

    def start(self, client: discord.Client) -> None:
        """Initializes the scheduler with the Discord client (idempotent across reconnects)."""
        self.client = client
        timezone_name, _ = self._get_timezone()

        if (
            self._started
            and self._daily_check_loop.is_running()
            and not self._daily_check_loop.is_being_cancelled()
        ):
            logger.info("Birthday scheduler is already active; skipping duplicate startup.")
            return

        self._started = True

        role_id = self._get_configured_role_id()
        if role_id is not None:
            logger.info(f"Birthday role automation active for role ID [{role_id}].")

        if not self._daily_check_loop.is_running():
            self._daily_check_loop.start()

        logger.success(f"Birthday scheduler active with timezone [{timezone_name}].")

        # Run a single catch-up check 5 seconds after startup to restore/remove roles and catch missed wishes
        if self._startup_task is None or self._startup_task.done():
            self._startup_task = asyncio.create_task(self._startup_check())

    def stop(self) -> None:
        self._started = False
        if self._daily_check_loop.is_running():
            self._daily_check_loop.cancel()
        if self._startup_task is not None and not self._startup_task.done():
            self._startup_task.cancel()
        self._startup_task = None

    async def _startup_check(self) -> None:
        try:
            await asyncio.sleep(5)
            await self.check_and_announce_birthdays()
        except asyncio.CancelledError:
            return
        except Exception as err:
            logger.error(f"Error during initial startup birthday check: {err}")

    @tasks.loop(minutes=1)
    async def _daily_check_loop(self) -> None:
        timezone_name, tz = self._get_timezone()
        now = datetime.now(tz)
        today_key = (now.year, now.month, now.day)

        should_run = (
            (now.hour == 0 and now.minute == 0 and self._last_checked_date != today_key)
            or (self._last_checked_date is not None and self._last_checked_date != today_key)
        )
        if should_run:
            logger.info(f"Running scheduled daily birthday check ({timezone_name})...")
            try:
                await self.check_and_announce_birthdays(now=now)
            except Exception as err:
                logger.error(f"Error during scheduled daily birthday check: {err}")

    async def _resolve_guild(self, guild_id: int) -> tuple[discord.Guild | None, bool]:
        """Returns (guild, definitely_missing)."""
        if self.client is None:
            return None, False

        guild = self.client.get_guild(guild_id)
        if guild is not None:
            return guild, False

        try:
            fetched = await self.client.fetch_guild(guild_id)
            return fetched, fetched is None
        except discord.NotFound:
            return None, True
        except discord.Forbidden as err:
            logger.warn(f"Missing access to guild {guild_id}: {err}")
            return None, False
        except Exception as err:
            logger.error(f"Error fetching guild {guild_id}: {err}")
            return None, False

    async def _resolve_member(
        self,
        guild: discord.Guild,
        user_id: int,
    ) -> tuple[discord.Member | None, bool]:
        """Returns (member, definitely_missing)."""
        member = guild.get_member(user_id)
        if member is not None:
            return member, False

        try:
            fetched = await guild.fetch_member(user_id)
            return fetched, fetched is None
        except discord.NotFound:
            return None, True
        except discord.Forbidden as err:
            logger.error(
                f"Missing permission to fetch member {user_id} in {guild.name} ({guild.id}): {err}"
            )
            return None, False
        except discord.HTTPException as err:
            logger.error(
                f"Discord API error fetching member {user_id} in {guild.name} ({guild.id}): {err}"
            )
            return None, False
        except Exception as err:
            logger.error(
                f"Unexpected error fetching member {user_id} in {guild.name} ({guild.id}): {err}"
            )
            return None, False

    async def _resolve_bot_member(self, guild: discord.Guild) -> discord.Member | None:
        bot_member = getattr(guild, "me", None)
        if bot_member is not None:
            return bot_member

        bot_user = getattr(self.client, "user", None)
        if bot_user is None:
            return None

        bot_member = guild.get_member(bot_user.id)
        if bot_member is not None:
            return bot_member

        try:
            return await guild.fetch_member(bot_user.id)
        except Exception:
            return None

    async def _resolve_role(
        self,
        guild: discord.Guild,
        role_id: int,
    ) -> tuple[discord.Role | None, bool]:
        """Returns (role, definitely_missing)."""
        role = guild.get_role(role_id)
        if role is not None:
            return role, False

        try:
            roles = await guild.fetch_roles()
            for candidate in roles:
                if candidate.id == role_id:
                    return candidate, False
            return None, True
        except discord.HTTPException as err:
            logger.error(
                f"Discord API error fetching roles in {guild.name} ({guild.id}): {err}"
            )
            return None, False
        except Exception:
            return None, True

    async def _resolve_channel(
        self,
        guild: discord.Guild,
        channel_id: int,
    ) -> discord.abc.Messageable | None:
        channel = guild.get_channel(channel_id)
        if channel is None:
            try:
                channel = await guild.fetch_channel(channel_id)
            except Exception:
                channel = None

        if isinstance(channel, discord.abc.Messageable):
            return channel
        return None

    def _can_manage_birthday_role(
        self,
        guild: discord.Guild,
        bot_member: discord.Member | None,
        role: discord.Role,
        *,
        action: str,
    ) -> bool:
        if bot_member is None:
            logger.error(
                f"Cannot {action} Birthday role '{role.name}' ({role.id}) in {guild.name}: "
                "Mimi's guild member record is unavailable."
            )
            return False

        perms = bot_member.guild_permissions
        if not (perms.administrator or perms.manage_roles):
            logger.error(
                f"Cannot {action} Birthday role '{role.name}' ({role.id}) in {guild.name}: "
                "Mimi is missing the Manage Roles permission."
            )
            return False

        if role.id == guild.id:
            logger.error(
                f"Cannot {action} Birthday role ({role.id}) in {guild.name}: "
                "cannot manage the @everyone role."
            )
            return False

        if getattr(role, "managed", False) is True:
            logger.error(
                f"Cannot {action} Birthday role '{role.name}' ({role.id}) in {guild.name}: "
                "role is managed by an integration."
            )
            return False

        top_role = getattr(bot_member, "top_role", None)
        if top_role is None or top_role.position <= role.position:
            top_name = getattr(top_role, "name", "unknown")
            top_pos = getattr(top_role, "position", -1)
            logger.error(
                f"Cannot {action} Birthday role '{role.name}' ({role.id}, position {role.position}) "
                f"in {guild.name}: Mimi's highest role ('{top_name}', position {top_pos}) "
                "must be above the Birthday role."
            )
            return False

        return True

    async def _remove_expired_birthday_roles(
        self,
        today_str: str,
        active_today_keys: set[tuple[int, int]],
    ) -> None:
        """Removes bot-assigned Birthday roles whose celebration date has ended."""
        expired_rows = birthday_repo.get_expired_role_assignments(today_str)
        if not expired_rows:
            return

        for row in expired_rows:
            guild_id = int(row["guild_id"])
            user_id = int(row["user_id"])
            assigned_role_id = int(row["role_id"])

            # Never remove a role from a member who is still celebrating today
            if (guild_id, user_id) in active_today_keys:
                continue

            guild, guild_missing = await self._resolve_guild(guild_id)
            if guild is None:
                if guild_missing:
                    birthday_repo.remove_role_assignment(guild_id, user_id, assigned_role_id)
                    logger.info(
                        f"Guild {guild_id} is no longer available; cleared expired Birthday role "
                        f"tracking record for user {user_id}."
                    )
                continue

            member, member_missing = await self._resolve_member(guild, user_id)
            if member is None:
                if member_missing:
                    birthday_repo.remove_role_assignment(guild_id, user_id, assigned_role_id)
                    logger.info(
                        f"Tracked birthday member {user_id} is no longer in {guild.name} ({guild_id}); "
                        "cleared expired Birthday role record."
                    )
                continue

            has_role = any(r.id == assigned_role_id for r in member.roles)
            if not has_role:
                birthday_repo.remove_role_assignment(guild_id, user_id, assigned_role_id)
                logger.info(
                    f"Member {member} in {guild.name} no longer has Birthday role "
                    f"({assigned_role_id}); cleared expired tracking record."
                )
                continue

            role, role_missing = await self._resolve_role(guild, assigned_role_id)
            if role is None:
                if role_missing:
                    birthday_repo.remove_role_assignment(guild_id, user_id, assigned_role_id)
                    logger.warn(
                        f"Tracked Birthday role ({assigned_role_id}) was not found in "
                        f"{guild.name} ({guild_id}); cleared expired record for {member}."
                    )
                continue

            bot_member = await self._resolve_bot_member(guild)
            if not self._can_manage_birthday_role(guild, bot_member, role, action="remove"):
                continue

            try:
                await member.remove_roles(role, reason="Birthday celebration ended")
                birthday_repo.remove_role_assignment(guild_id, user_id, assigned_role_id)
                logger.success(
                    f"Removed Birthday role '{role.name}' from {member} in {guild.name}."
                )
            except discord.NotFound:
                birthday_repo.remove_role_assignment(guild_id, user_id, assigned_role_id)
                logger.info(
                    f"Member {user_id} or Birthday role ({assigned_role_id}) no longer found "
                    f"in {guild.name}; cleared expired tracking record."
                )
            except discord.Forbidden as err:
                logger.error(
                    f"Permission/hierarchy error removing Birthday role '{role.name}' "
                    f"from {member} in {guild.name}: {err}"
                )
            except discord.HTTPException as err:
                logger.error(
                    f"Discord API error removing Birthday role '{role.name}' "
                    f"from {member} in {guild.name}: {err}"
                )
            except Exception as err:
                logger.error(
                    f"Unexpected error removing Birthday role '{role.name}' "
                    f"from {member} in {guild.name}: {err}"
                )

    async def _assign_birthday_role(
        self,
        guild: discord.Guild,
        member: discord.Member,
        role_id: int,
        today_str: str,
    ) -> bool:
        """Assigns the Birthday role to a celebrating member and persists tracking."""
        role, _ = await self._resolve_role(guild, role_id)
        if role is None:
            logger.warn(
                f"Birthday role ({role_id}) was not found in {guild.name} ({guild.id}); "
                f"cannot assign Birthday role to {member}."
            )
            return False

        has_role = any(r.id == role.id for r in member.roles)
        existing_assignment = birthday_repo.get_role_assignment(guild.id, member.id, role.id)

        if has_role:
            # Refresh the tracked date only if Mimi already owns this assignment
            if existing_assignment is not None and existing_assignment["birthday_date"] != today_str:
                birthday_repo.record_role_assignment(guild.id, member.id, role.id, today_str)
            logger.info(
                f"Member {member} in {guild.name} already has Birthday role '{role.name}'; "
                "skipping redundant role assignment."
            )
            return True

        bot_member = await self._resolve_bot_member(guild)
        if not self._can_manage_birthday_role(guild, bot_member, role, action="assign"):
            return False

        try:
            await member.add_roles(role, reason=f"Birthday celebration ({today_str})")
            birthday_repo.record_role_assignment(guild.id, member.id, role.id, today_str)
            logger.success(
                f"Assigned Birthday role '{role.name}' to {member} in {guild.name}."
            )
            return True
        except discord.Forbidden as err:
            logger.error(
                f"Permission/hierarchy error assigning Birthday role '{role.name}' "
                f"to {member} in {guild.name}: {err}"
            )
        except discord.NotFound as err:
            logger.warn(
                f"Member {member} or Birthday role ({role_id}) was not found "
                f"in {guild.name}: {err}"
            )
        except discord.HTTPException as err:
            logger.error(
                f"Discord API error assigning Birthday role '{role.name}' "
                f"to {member} in {guild.name}: {err}"
            )
        except Exception as err:
            logger.error(
                f"Unexpected error assigning Birthday role '{role.name}' "
                f"to {member} in {guild.name}: {err}"
            )
        return False

    async def _send_birthday_announcement(
        self,
        guild: discord.Guild,
        member: discord.Member,
        year: int,
    ) -> bool:
        """Sends an individual birthday announcement mentioning only the celebrating member."""
        if birthday_repo.has_wish_been_sent(guild.id, member.id, year):
            return False

        settings = settings_repo.get_settings(guild.id)
        channel_id = settings.birthday_channel_id
        if not channel_id:
            logger.warn(
                f"No birthday channel configured for guild {guild.name} ({guild.id}); "
                f"skipping birthday announcement for {member}."
            )
            return False

        channel = await self._resolve_channel(guild, channel_id)
        if channel is None:
            logger.warn(
                f"Birthday channel {channel_id} not found or not text-based in {guild.name}."
            )
            return False

        can_embed = True
        bot_member = await self._resolve_bot_member(guild)
        if bot_member is not None and hasattr(channel, "permissions_for"):
            perms = channel.permissions_for(bot_member)
            can_send = (
                perms.send_messages_in_threads
                if isinstance(channel, discord.Thread)
                else perms.send_messages
            )
            missing_perms: list[str] = []
            if not perms.view_channel:
                missing_perms.append("View Channels")
            if not can_send:
                missing_perms.append("Send Messages")
            if missing_perms:
                ch_name = getattr(channel, "name", str(channel_id))
                logger.error(
                    f"Missing required permission(s) ({', '.join(missing_perms)}) "
                    f"in birthday channel #{ch_name} ({guild.name}); "
                    f"cannot send birthday announcement for {member}."
                )
                return False
            if not perms.embed_links:
                can_embed = False
                ch_name = getattr(channel, "name", str(channel_id))
                logger.warn(
                    f"Missing Embed Links permission in birthday channel #{ch_name} ({guild.name}); "
                    f"sending plain-text birthday announcement for {member}."
                )

        allowed_mentions = discord.AllowedMentions(
            everyone=False,
            roles=False,
            users=[member],
            replied_user=False,
        )

        try:
            if can_embed:
                embed = birthday_embed(member, guild)
                await channel.send(
                    content=f"HAPPY BIRTHDAY {member.mention} pookie!! 🎂💕",
                    embed=embed,
                    allowed_mentions=allowed_mentions,
                )
            else:
                await channel.send(
                    content=(
                        f"HAPPY BIRTHDAY {member.mention} pookie!! 🎂💕 "
                        "Hope your special day is filled with happiness, fun, and lots of cake!! :3"
                    ),
                    allowed_mentions=allowed_mentions,
                )

            birthday_repo.log_wish_sent(guild.id, member.id, year)
            logger.success(f"Sent birthday announcement for {member} in {guild.name}.")
            return True
        except discord.Forbidden as err:
            logger.error(
                f"Missing permission to send birthday announcement for {member} "
                f"in {guild.name} ({guild.id}): {err}"
            )
        except discord.HTTPException as err:
            logger.error(
                f"Discord API error sending birthday announcement for {member} "
                f"in {guild.name} ({guild.id}): {err}"
            )
        except Exception as err:
            logger.error(
                f"Error processing birthday wish for user {member.id} in guild {guild.id}: {err}"
            )
        return False

    async def check_and_announce_birthdays(self, now: datetime | None = None) -> None:
        """Processes expired birthday roles, assigns active roles, and sends individual announcements."""
        if self.client is None:
            return

        async with self._get_lock():
            _, tz = self._get_timezone()
            if now is None:
                current_now = datetime.now(tz)
            elif now.tzinfo is None:
                current_now = now.replace(tzinfo=tz)
            else:
                current_now = now.astimezone(tz)

            day, month, year = current_now.day, current_now.month, current_now.year
            today_key = (year, month, day)
            today_str = f"{year:04d}-{month:02d}-{day:02d}"
            is_leap_year = (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)

            matching_records = birthday_repo.get_matching_birthdays(day, month)

            # If it's Feb 28 on a non-leap year, also celebrate Feb 29 birthdays
            if not is_leap_year and month == 2 and day == 28:
                matching_records.extend(birthday_repo.get_matching_birthdays(29, 2))

            unique_records: list[tuple[int, int]] = []
            active_today_keys: set[tuple[int, int]] = set()
            for record in matching_records:
                key = (int(record["guild_id"]), int(record["user_id"]))
                if key not in active_today_keys:
                    active_today_keys.add(key)
                    unique_records.append(key)

            birthday_role_id = self._get_configured_role_id()

            # 1. Remove expired Birthday roles before assigning today's active roles
            if birthday_role_id is not None:
                await self._remove_expired_birthday_roles(today_str, active_today_keys)

            # 2. Assign Birthday role and send individual announcement for every member celebrating today
            for guild_id, user_id in unique_records:
                guild, _ = await self._resolve_guild(guild_id)
                if guild is None:
                    continue

                member, member_missing = await self._resolve_member(guild, user_id)
                if member is None:
                    if member_missing:
                        logger.info(
                            f"Birthday member {user_id} is no longer in guild {guild.name} ({guild_id}); skipping."
                        )
                    continue

                if birthday_role_id is not None:
                    await self._assign_birthday_role(guild, member, birthday_role_id, today_str)

                if not birthday_repo.has_wish_been_sent(guild_id, user_id, year):
                    await self._send_birthday_announcement(guild, member, year)

            self._last_checked_date = today_key


birthday_service = BirthdayService()
