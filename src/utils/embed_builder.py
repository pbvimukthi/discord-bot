from __future__ import annotations

from datetime import datetime, timezone
import discord

# Mimi's unified lavender & pastel purple visual palette
COLORS = {
    "mimi": 0xC8A2FF,       # Signature soft lavender
    "primary": 0xC8A2FF,    # Alias for soft lavender
    "purple": 0x9B72CF,     # Muted royal purple
    "voice": 0x9B72CF,      # Voice & leveling accent
    "info": 0xA9B8FF,       # Pastel periwinkle
    "success": 0x8FE3B4,    # Pastel mint green
    "warning": 0xFFE08A,    # Soft pastel buttercream
    "error": 0xF48B94,      # Soft coral rose
}

FOOTER_TEXT = "Mimi • TechyHub™ Assistant ✨"

_VERIFICATION_LABELS = {
    discord.VerificationLevel.none: "None",
    discord.VerificationLevel.low: "Low",
    discord.VerificationLevel.medium: "Medium",
    discord.VerificationLevel.high: "High",
    discord.VerificationLevel.highest: "Highest",
}


def create_mimi_embed(
    title: str | None = None,
    description: str | None = None,
    *,
    color: int | None = None,
    thumbnail_url: str | None = None,
    footer_text: str | None = None,
    timestamp: bool = True,
) -> discord.Embed:
    """Creates a base Mimi-themed embed using the shared lavender palette."""
    embed = discord.Embed(
        title=title,
        description=description,
        color=color if color is not None else COLORS["mimi"],
        timestamp=datetime.now(timezone.utc) if timestamp else None,
    )
    if thumbnail_url:
        embed.set_thumbnail(url=thumbnail_url)
    embed.set_footer(text=footer_text or FOOTER_TEXT)
    return embed


def info_embed(title: str, description: str) -> discord.Embed:
    """Creates an informational embed."""
    return create_mimi_embed(
        title=f"🌸 {title}",
        description=description,
        color=COLORS["info"],
    )


def success_embed(title: str, description: str) -> discord.Embed:
    """Creates a success response embed."""
    return create_mimi_embed(
        title=f"✨ {title}",
        description=description,
        color=COLORS["success"],
    )


def confirmation_embed(title: str, description: str) -> discord.Embed:
    """Creates a clean command confirmation embed."""
    return create_mimi_embed(
        title=f"💜 {title}",
        description=description,
        color=COLORS["success"],
    )


def warning_embed(title: str, description: str) -> discord.Embed:
    """Creates a warning embed."""
    return create_mimi_embed(
        title=f"🌙 {title}",
        description=description,
        color=COLORS["warning"],
    )


def error_embed(title: str, description: str) -> discord.Embed:
    """Creates a friendly error or permission-denied embed."""
    return create_mimi_embed(
        title=f"⚠️ {title}",
        description=description,
        color=COLORS["error"],
    )


def help_embed(title: str, description: str) -> discord.Embed:
    """Creates a clean help/documentation embed."""
    return create_mimi_embed(
        title=f"💜 {title}",
        description=description,
        color=COLORS["mimi"],
    )


def server_info_embed(
    guild: discord.Guild,
    owner: discord.Member | discord.User | None = None,
) -> discord.Embed:
    """Creates an organized, modern Server Information embed."""
    icon_url = guild.icon.with_size(512).url if guild.icon else None
    owner_display = f"{owner.mention} (`{owner}`)" if owner is not None else (
        f"<@{guild.owner_id}>" if guild.owner_id else "Unavailable"
    )

    total_members = guild.member_count or len(guild.members)
    cached_members = list(guild.members)
    if cached_members:
        bot_count = sum(1 for m in cached_members if m.bot)
        human_count = max(0, total_members - bot_count)
        community_value = (
            f"**Total:** {total_members:,}\n"
            f"**Humans:** {human_count:,}\n"
            f"**Bots:** {bot_count:,}"
        )
    else:
        community_value = f"**Total:** {total_members:,}"

    text_channels = len(guild.text_channels)
    voice_channels = len(guild.voice_channels) + len(guild.stage_channels)
    categories = len(guild.categories)

    verification = _VERIFICATION_LABELS.get(guild.verification_level, str(guild.verification_level).title())
    boost_tier = guild.premium_tier
    boost_count = guild.premium_subscription_count or 0
    created_ts = int(guild.created_at.timestamp())

    embed = create_mimi_embed(
        title=f"🏰 {guild.name}",
        description="Server overview and community snapshot.",
        color=COLORS["purple"],
        thumbnail_url=icon_url,
    )
    embed.add_field(
        name="📋 Server Overview",
        value=(
            f"**Name:** {guild.name}\n"
            f"**Server ID:** `{guild.id}`\n"
            f"**Owner:** {owner_display}"
        ),
        inline=False,
    )
    embed.add_field(
        name="👥 Community",
        value=community_value,
        inline=True,
    )
    embed.add_field(
        name="💬 Channels",
        value=(
            f"**Text:** {text_channels}\n"
            f"**Voice:** {voice_channels}\n"
            f"**Categories:** {categories}"
        ),
        inline=True,
    )
    embed.add_field(
        name="✨ Server Details",
        value=(
            f"**Created:** <t:{created_ts}:D> (<t:{created_ts}:R>)\n"
            f"**Verification:** {verification}\n"
            f"**Boosts:** Tier {boost_tier} ({boost_count} boost{'s' if boost_count != 1 else ''}) • **Roles:** {len(guild.roles)}"
        ),
        inline=False,
    )
    return embed


def user_info_embed(member: discord.Member, guild: discord.Guild) -> discord.Embed:
    """Creates a clean, modern User Profile embed."""
    roles = [r.mention for r in reversed(member.roles) if r.id != guild.id]
    if roles:
        roles_display = (
            f"{' '.join(roles[:8])} *+{len(roles) - 8} more*"
            if len(roles) > 8
            else " ".join(roles)
        )
    else:
        roles_display = "None"

    created_ts = int(member.created_at.timestamp())
    joined_str = (
        f"<t:{int(member.joined_at.timestamp())}:D> (<t:{int(member.joined_at.timestamp())}:R>)"
        if member.joined_at
        else "Unavailable"
    )

    embed = create_mimi_embed(
        title=f"👤 {member.display_name}",
        description=f"Member profile for {member.mention}",
        color=COLORS["mimi"],
        thumbnail_url=member.display_avatar.with_size(512).url,
    )
    embed.add_field(
        name="🪪 Identity",
        value=(
            f"**Username:** `{member}`\n"
            f"**User ID:** `{member.id}`\n"
            f"**Nickname:** {member.nick or 'None'}"
        ),
        inline=True,
    )
    embed.add_field(
        name="📅 Dates",
        value=(
            f"**Created:** <t:{created_ts}:D>\n"
            f"**Joined:** {joined_str}\n"
            f"**Top Role:** {member.top_role.mention}"
        ),
        inline=True,
    )
    embed.add_field(
        name=f"🎭 Roles ({len(roles)})",
        value=roles_display,
        inline=False,
    )
    return embed


def welcome_embed(member: discord.Member, guild: discord.Guild) -> discord.Embed:
    """Creates a cute lavender welcome embed for newly joined members."""
    embed = create_mimi_embed(
        title=f"🌸 Welcome to {guild.name}!",
        description=(
            f"Heyy {member.mention} pookie! 💕 Welcome to the server!\n"
            "Don't be shy — say hi to everyone or mention me anytime to chat! :3"
        ),
        color=COLORS["mimi"],
        thumbnail_url=member.display_avatar.with_size(256).url,
    )
    if guild.member_count:
        embed.add_field(name="✨ Member Count", value=f"You're member **#{guild.member_count:,}**!", inline=True)
    return embed


def birthday_embed(member: discord.Member, guild: discord.Guild) -> discord.Embed:
    """Creates a cute lavender birthday announcement embed for an individual member."""
    avatar_url: str | None = None
    avatar = getattr(member, "display_avatar", None)
    if avatar is not None:
        try:
            avatar_url = avatar.with_size(256).url
        except Exception:
            avatar_url = getattr(avatar, "url", None)

    embed = create_mimi_embed(
        title=f"🎂 Happy Birthday, {member.display_name}!",
        description=(
            f"HAPPY BIRTHDAY {member.mention} pookie!! 🎂💕\n"
            "Hope your special day is filled with happiness, fun, and lots of cake!! :3"
        ),
        color=COLORS["mimi"],
        thumbnail_url=avatar_url,
    )
    embed.add_field(
        name="🎉 Celebration",
        value=f"Wishing you the sweetest birthday ever in **{guild.name}**! ✨",
        inline=False,
    )
    return embed
