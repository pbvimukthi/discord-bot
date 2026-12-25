from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from src.config.config import config
from src.utils.embed_builder import (
    create_mimi_embed,
    error_embed,
    help_embed,
    server_info_embed,
    user_info_embed,
)


class GeneralCog(commands.Cog, name="general"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.hybrid_command(
        name="help",
        aliases=["commands", "cmds"],
        usage=">help [command]",
        help="Shows all available bot commands or detailed information about a specific command.",
    )
    @app_commands.describe(query="Optional command name to inspect in detail")
    async def help_cmd(self, ctx: commands.Context, query: Optional[str] = None) -> None:
        prefix = config.prefix

        if query:
            clean_query = query.lower().lstrip(">/")
            cmd = self.bot.get_command(clean_query)
            if cmd is None:
                await ctx.reply(
                    embed=error_embed(
                        "Command Not Found",
                        f"I couldn't find a command named `{clean_query}`! Use `{prefix}help` or `/help` to see the full list :3",
                    )
                )
                return

            category = cmd.cog_name or "general"
            usage = cmd.usage or f"{prefix}{cmd.name}"
            aliases_str = ", ".join(f"`{prefix}{a}`" for a in cmd.aliases) if cmd.aliases else "None"

            embed = help_embed(
                title=f"Command Details: {prefix}{cmd.name}",
                description=cmd.help or "No description available.",
            )
            embed.add_field(name="📌 Usage", value=f"`{usage}`", inline=True)
            embed.add_field(name="📂 Category", value=f"**{category.upper()}**", inline=True)
            embed.add_field(name="🔁 Aliases", value=aliases_str, inline=True)
            await ctx.reply(embed=embed)
            return

        embed = help_embed(
            title="Mimi — TechyHub™ Assistant Commands",
            description=(
                f"Heyy {ctx.author.mention}! ✨ I'm Mimi — use prefix **`{prefix}`** or native **`/` slash commands**!\n"
                f"Mention me (`@Mimi <question>`) anytime to chat with AI, or run `{prefix}help <command>` for details."
            ),
        )
        embed.add_field(
            name="🤖 AI Chat & Announcements",
            value=(
                "`@Mimi <message>` — Chat with Mimi (powered by Cloudflare GLM-4.7-Flash).\n"
                f"`/say` • `{prefix}say <channel_id> [--everyone|--role|--user]` — (Admin) Send formatted announcements."
            ),
            inline=False,
        )
        embed.add_field(
            name="🎂 Birthday System",
            value=(
                f"`{prefix}birthday` • `/birthday view` — View your registered birthday.\n"
                f"`{prefix}birthday set DD-MM` • `/birthday set` — Register or update a birthday.\n"
                f"`{prefix}birthday remove` • `/birthday remove` — Remove a birthday.\n"
                f"`{prefix}birthday list` • `/birthday list` — (Admin) View server birthdays."
            ),
            inline=False,
        )
        embed.add_field(
            name="🎙️ Voice Time Leveling",
            value=(
                f"`{prefix}voicetime` / `/voicetime` — View voice time & XP.\n"
                f"`{prefix}voicerank` / `/voicerank` — Check voice rank & next tier.\n"
                f"`{prefix}voicetop` / `/voicetop` — View Top 10 voice leaderboard.\n"
                f"`{prefix}setupvoice` / `/setupvoice` — (Admin) Configure all 7 voice rank roles."
            ),
            inline=False,
        )
        embed.add_field(
            name="🎫 Support Ticket System",
            value=(
                f"`{prefix}ticketpanel` / `/ticketpanel` — (Admin) Deploy interactive ticket panel.\n"
                f"`{prefix}ticket` / `/ticket <close|reopen|delete>` — Manage a ticket channel."
            ),
            inline=False,
        )
        embed.add_field(
            name="🛡️ Moderation Tools",
            value=(
                f"`{prefix}warn` • `{prefix}warnings` • `{prefix}clearwarnings` (also `/warn`, `/warnings`, `/clearwarnings`)\n"
                f"`{prefix}timeout` • `{prefix}untimeout` • `{prefix}kick` • `{prefix}ban` • `{prefix}unban` • `{prefix}purge`"
            ),
            inline=False,
        )
        embed.add_field(
            name="⚙️ General Commands",
            value=(
                f"`{prefix}help` • `{prefix}ping` • `{prefix}avatar` • `{prefix}serverinfo` • `{prefix}userinfo`\n"
                "*(All available as `/` slash commands too!)*"
            ),
            inline=False,
        )
        await ctx.reply(embed=embed)

    @commands.hybrid_command(
        name="ping",
        usage=">ping",
        help="Shows Mimi's response latency and Discord WebSocket ping.",
    )
    async def ping_cmd(self, ctx: commands.Context) -> None:
        sent = await ctx.reply("🏓 Pinging...")
        origin_time = ctx.interaction.created_at if ctx.interaction else ctx.message.created_at
        roundtrip = max(0, int((sent.created_at - origin_time).total_seconds() * 1000))
        ws_ping = round(self.bot.latency * 1000)

        embed = create_mimi_embed(
            title="🏓 Pong! Mimi is Active!",
            description="All systems online and responsive ✨",
        )
        embed.add_field(name="⚡ Roundtrip Latency", value=f"`{roundtrip}ms`", inline=True)
        embed.add_field(name="💓 WebSocket Heartbeat", value=f"`{ws_ping}ms`", inline=True)
        await sent.edit(content=None, embed=embed)

    @commands.hybrid_command(
        name="avatar",
        aliases=["av", "pfp"],
        usage=">avatar [@user]",
        help="Displays a user's high-resolution Discord avatar.",
    )
    @app_commands.describe(member="Member whose avatar you want to view")
    async def avatar_cmd(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        target = member or ctx.author
        avatar_url = target.display_avatar.with_size(1024).url

        embed = create_mimi_embed(
            title=f"🖼️ {target.display_name}'s Avatar",
            description=f"[Open full-resolution avatar]({avatar_url})",
        )
        embed.set_image(url=avatar_url)
        await ctx.reply(embed=embed)

    @commands.hybrid_command(
        name="serverinfo",
        aliases=["guildinfo", "server"],
        usage=">serverinfo",
        help="Displays detailed server information and statistics.",
    )
    @commands.guild_only()
    async def serverinfo_cmd(self, ctx: commands.Context) -> None:
        guild = ctx.guild
        if guild is None:
            await ctx.reply(
                embed=error_embed("Server Only", "This command can only be used inside a server!")
            )
            return

        owner = guild.owner
        if owner is None and guild.owner_id:
            try:
                owner = await guild.fetch_member(guild.owner_id)
            except Exception:
                owner = None

        embed = server_info_embed(guild, owner=owner)
        await ctx.reply(embed=embed)

    @commands.hybrid_command(
        name="userinfo",
        aliases=["whois", "uinfo"],
        usage=">userinfo [@user]",
        help="Displays detailed information about a server member.",
    )
    @commands.guild_only()
    @app_commands.describe(member="Member whose profile you want to inspect")
    async def userinfo_cmd(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        if ctx.guild is None:
            await ctx.reply(
                embed=error_embed("Server Only", "This command can only be used inside a server!")
            )
            return

        target = member or (ctx.author if isinstance(ctx.author, discord.Member) else None)
        if target is None:
            return

        embed = user_info_embed(target, ctx.guild)
        await ctx.reply(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GeneralCog(bot))
