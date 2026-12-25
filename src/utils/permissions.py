from __future__ import annotations

import discord


def has_permission(member: discord.Member | None, perm_name: str) -> bool:
    """Checks if a member has Administrator or a specific guild permission."""
    if member is None:
        return False
    perms = member.guild_permissions
    return perms.administrator or bool(getattr(perms, perm_name, False))


def can_moderate(
    moderator: discord.Member,
    target: discord.Member | None,
    bot_member: discord.Member,
) -> tuple[bool, str | None]:
    """Validates role hierarchy and manageable state for moderation commands."""
    if target is None:
        return False, "Could not find that member in this server."

    if target.id == moderator.id:
        return False, "You cannot perform moderation actions on yourself! :3"

    if target.id == bot_member.id:
        return False, "Heyy! You can't use moderation commands on me! >.<"

    if target.id == moderator.guild.owner_id:
        return False, "You cannot moderate the server owner!"

    # Moderator role hierarchy check (owner bypasses)
    if moderator.id != moderator.guild.owner_id:
        if moderator.top_role <= target.top_role:
            return (
                False,
                "You cannot moderate this user because their highest role is equal to or higher than yours!",
            )

    # Bot role hierarchy check
    if bot_member.top_role <= target.top_role:
        return (
            False,
            "I don't have enough permission to moderate this user! My highest role must be above theirs.",
        )

    return True, None
