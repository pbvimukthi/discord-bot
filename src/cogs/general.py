from __future__ import annotations

import discord
from discord.ext import commands

from src.config.config import config
from src.utils.embed_builder import create_mimi_embed, error_embed


class GeneralCog(commands.Cog, name="general"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.command(
        name="help",
        aliases=["commands", "cmds"],
        help="Shows all available bot commands or detailed information about a specific command.",
    )
    async def help_cmd(self, ctx: commands.Context, query: str | None = None) -> None:
        prefix = config.prefix

        if query:
            clean_query = query.lower().lstrip("!?")
            cmd = self.bot.get_command(clean_query)
            if cmd is None:
                await ctx.reply(
                    embed=error_embed(
                        "Command Not Found",
                        f"I couldn't find a command named `{clean_query}`! Use `{prefix}help` to see the full list :3",
                    )
                )
                return

            category = cmd.cog_name or "general"
            usage = cmd.usage or f"{prefix}{cmd.name}"
            aliases_str = ", ".join(f"`{prefix}{a}`" for a in cmd.aliases) if cmd.aliases else "None"

            embed = create_mimi_embed(
                title=f"📖 Command Details: {prefix}{cmd.name}",
                description=cmd.help or "No description available.",
            )
            embed.add_field(name="📌 Usage", value=f"`{usage}`", inline=True)
            embed.add_field(name="📂 Category", value=f"**{category.upper()}**", inline=True)
            embed.add_field(name="🔁 Aliases", value=aliases_str, inline=True)
            await ctx.reply(embed=embed)
            return

        embed = create_mimi_embed(
            title="🌸 Mimi — TechyHub™ Bot Commands",
            description=(
                f"Heyy {ctx.author.mention}! 💕 I am Mimi, your friendly server assistant!\n"
                f"Below is the complete list of everything I can do. Type `{prefix}help <command>` for detailed information on any command!"
            ),
        )
        embed.add_field(
            name="🎂 Birthday System",
            value=(
                f"`{prefix}birthday set DD-MM` — Register your birthday.\n"
                f"`{prefix}birthday` — View your registered birthday.\n"
                f"`{prefix}birthday remove` — Remove your birthday.\n"
                f"`{prefix}birthday list` — (Admin) View registered birthdays.\n"
                f"`{prefix}birthday help` — Detailed birthday command guide."
            ),
            inline=False,
        )
        embed.add_field(
            name="🎙️ Voice Time Leveling",
            value=(
                f"`{prefix}voicetime [@user]` — View total voice time & XP.\n"
                f"`{prefix}voicerank [@user]` — Check voice rank & next tier.\n"
                f"`{prefix}voicetop` — View server voice leaderboard.\n"
                f"`{prefix}setupvoice` — (Admin) Create and configure all seven voice rank roles."
            ),
            inline=False,
        )
        embed.add_field(
            name="🎫 Support Ticket System",
            value=(
                f"`{prefix}ticketpanel` — (Admin) Deploy interactive ticket panel.\n"
                f"`{prefix}ticket <close|reopen|delete>` — Manage ticket channel."
            ),
            inline=False,
        )
        embed.add_field(
            name="🛡️ Moderation Tools",
            value=(
                f"`{prefix}warn @user [reason]` • `{prefix}warnings @user` • `{prefix}clearwarnings @user`\n"
                f"`{prefix}timeout @user <duration> [reason]` • `{prefix}untimeout @user`\n"
                f"`{prefix}kick @user [reason]` • `{prefix}ban @user [reason]` • `{prefix}unban <id>`\n"
                f"`{prefix}purge <1-100>` — Bulk delete recent messages."
            ),
            inline=False,
        )
        embed.add_field(
            name="⚙️ General Commands",
            value=(
                f"`{prefix}help [command]` • `{prefix}ping` • `{prefix}avatar [@user]`\n"
                f"`{prefix}serverinfo` • `{prefix}userinfo [@user]`"
            ),
            inline=False,
        )
        await ctx.reply(embed=embed)

    @commands.command(
        name="ping",
        help="Shows Mimi's response latency and Discord WebSocket ping.",
    )
    async def ping_cmd(self, ctx: commands.Context) -> None:
        sent = await ctx.reply("🏓 Pinging...")
        roundtrip = int((sent.created_at - ctx.message.created_at).total_seconds() * 1000)
        ws_ping = round(self.bot.latency * 1000)

        embed = create_mimi_embed(title="🏓 Pong! Mimi is Active!")
        embed.add_field(name="⚡ Roundtrip Latency", value=f"`{roundtrip}ms`", inline=True)
        embed.add_field(name="💓 WebSocket Heartbeat", value=f"`{ws_ping}ms`", inline=True)
        await sent.edit(content=None, embed=embed)

    @commands.command(
        name="avatar",
        aliases=["av", "pfp"],
        usage="?avatar [@user]",
        help="Displays a user's high-resolution Discord avatar.",
    )
    async def avatar_cmd(self, ctx: commands.Context, member: discord.Member | None = None) -> None:
        target = member or ctx.author
        avatar_url = target.display_avatar.with_size(1024).url

        embed = create_mimi_embed(
            title=f"🖼️ {target.name}'s Avatar",
            description=f"[Click here for direct image link]({avatar_url})",
        )
        embed.set_image(url=avatar_url)
        await ctx.reply(embed=embed)

    @commands.command(
        name="serverinfo",
        aliases=["guildinfo", "server"],
        help="Displays detailed server information and statistics.",
    )
    async def serverinfo_cmd(self, ctx: commands.Context) -> None:
        guild = ctx.guild
        if guild is None:
            return

        owner = guild.owner
        if owner is None and guild.owner_id:
            try:
                owner = await guild.fetch_member(guild.owner_id)
            except Exception:
                owner = None

        total_members = guild.member_count or len(guild.members)
        bot_count = sum(1 for m in guild.members if m.bot)
        human_count = max(0, total_members - bot_count)

        text_channels = len(guild.text_channels)
        voice_channels = len(guild.voice_channels) + len(guild.stage_channels)
        categories = len(guild.categories)

        embed = create_mimi_embed(title=f"🏰 {guild.name} Server Information")
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.with_size(512).url)

        embed.add_field(name="👑 Server Owner", value=str(owner) if owner else "Unknown", inline=True)
        embed.add_field(name="🆔 Server ID", value=f"`{guild.id}`", inline=True)
        embed.add_field(name="📅 Created On", value=f"<t:{int(guild.created_at.timestamp())}:D>", inline=True)
        embed.add_field(
            name="👥 Members",
            value=f"Total: **{total_members}**\nHumans: **{human_count}** | Bots: **{bot_count}**",
            inline=True,
        )
        embed.add_field(
            name="💬 Channels",
            value=f"Text: **{text_channels}** | Voice: **{voice_channels}**\nCategories: **{categories}**",
            inline=True,
        )
        embed.add_field(
            name="💎 Nitro Boosts",
            value=f"Tier: **{guild.premium_tier}** ({guild.premium_subscription_count or 0} boosts)",
            inline=True,
        )
        embed.add_field(name="🎭 Roles", value=f"**{len(guild.roles)}** roles", inline=True)
        await ctx.reply(embed=embed)

    @commands.command(
        name="userinfo",
        aliases=["whois", "uinfo"],
        usage="?userinfo [@user]",
        help="Displays detailed information about a server member.",
    )
    async def userinfo_cmd(self, ctx: commands.Context, member: discord.Member | None = None) -> None:
        if ctx.guild is None:
            return
        target = member or (ctx.author if isinstance(ctx.author, discord.Member) else None)
        if target is None:
            return

        roles = [r.mention for r in reversed(target.roles) if r.id != ctx.guild.id]
        if roles:
            roles_display = (
                f"{' '.join(roles[:8])} +{len(roles) - 8} more"
                if len(roles) > 8
                else " ".join(roles)
            )
        else:
            roles_display = "None"

        joined_str = (
            f"<t:{int(target.joined_at.timestamp())}:D>"
            if target.joined_at
            else "Unknown"
        )

        embed = create_mimi_embed(title=f"👤 Member Profile: {target.name}")
        embed.set_thumbnail(url=target.display_avatar.with_size(512).url)
        embed.add_field(name="🏷️ Username", value=str(target), inline=True)
        embed.add_field(name="🆔 User ID", value=f"`{target.id}`", inline=True)
        embed.add_field(name="📛 Nickname", value=target.nick or "None", inline=True)
        embed.add_field(name="📅 Account Created", value=f"<t:{int(target.created_at.timestamp())}:D>", inline=True)
        embed.add_field(name="📥 Joined Server", value=joined_str, inline=True)
        embed.add_field(name="🌟 Highest Role", value=target.top_role.mention, inline=True)
        embed.add_field(name=f"🎭 Roles ({len(roles)})", value=roles_display, inline=False)
        await ctx.reply(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GeneralCog(bot))
