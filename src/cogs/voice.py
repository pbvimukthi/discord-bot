from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from src.config.voice_ranks import VOICE_MILESTONES, get_rank_progress
from src.database.repositories.voice_repo import voice_repo
from src.utils.embed_builder import COLORS, create_mimi_embed, error_embed, info_embed
from src.utils.time_utils import format_seconds


class VoiceCog(commands.Cog, name="voice"):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @commands.hybrid_command(
        name="setupvoice",
        aliases=["setupvoiceranks"],
        usage=">setupvoice",
        help="Creates and configures all seven voice rank roles.",
    )
    @commands.guild_only()
    async def setupvoice_cmd(self, ctx: commands.Context) -> None:
        if ctx.guild is None or not isinstance(ctx.author, discord.Member):
            await ctx.reply(embed=error_embed("Server Only", "This command can only be used inside a server!"))
            return

        if not ctx.author.guild_permissions.manage_roles:
            await ctx.reply(
                embed=error_embed(
                    "Permission Denied",
                    "You need the **Manage Roles** permission to use this command!",
                )
            )
            return

        bot_member = ctx.guild.me
        if bot_member is None or not bot_member.guild_permissions.manage_roles:
            await ctx.reply(
                embed=error_embed(
                    "Missing Permission",
                    "I need the **Manage Roles** permission to create voice ranks!",
                )
            )
            return

        status_msg = await ctx.reply("🌸 Setting up your voice rank roles... Please wait!")
        created: list[discord.Role] = []
        existing: list[discord.Role] = []

        try:
            for milestone in VOICE_MILESTONES:
                saved_role_id = voice_repo.get_voice_role(ctx.guild.id, milestone.role_key)
                role = ctx.guild.get_role(saved_role_id) if saved_role_id else None

                if role is None:
                    role = discord.utils.get(ctx.guild.roles, name=milestone.name)

                if role is not None:
                    voice_repo.set_voice_role(ctx.guild.id, milestone.role_key, role.id)
                    existing.append(role)
                    continue

                role = await ctx.guild.create_role(
                    name=milestone.name,
                    colour=discord.Colour(milestone.color),
                    permissions=discord.Permissions.none(),
                    hoist=False,
                    mentionable=False,
                    reason="Mimi voice rank system setup",
                )
                voice_repo.set_voice_role(ctx.guild.id, milestone.role_key, role.id)
                created.append(role)

            embed = create_mimi_embed(
                title="🎙️ Voice Rank Setup Complete!",
                description="Mimi has successfully configured the voice ranking system! ✨",
                color=COLORS["voice"],
                footer_text="Mimi • Voice Ranking System ✨",
            )
            embed.add_field(
                name="✨ Newly Created Roles",
                value="\n".join(r.mention for r in created) if created else "None",
                inline=True,
            )
            embed.add_field(
                name="♻️ Existing Roles",
                value="\n".join(r.mention for r in existing) if existing else "None",
                inline=True,
            )
            embed.add_field(
                name="🏆 Total Configured",
                value=f"**{len(created) + len(existing)}/7**",
                inline=False,
            )

            await status_msg.edit(content=None, embed=embed)
        except Exception as err:
            await status_msg.edit(
                content=None,
                embed=error_embed(
                    "Setup Failed",
                    f"Something went wrong while setting up voice ranks. Check my **Manage Roles** permission and role hierarchy: `{err}`",
                ),
            )

    @commands.hybrid_command(
        name="voicetime",
        aliases=["vt", "voice"],
        usage=">voicetime [@user]",
        help="View your or another member's total time spent in voice channels.",
    )
    @commands.guild_only()
    @app_commands.describe(member="Member whose voice statistics you want to check")
    async def voicetime_cmd(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        if ctx.guild is None:
            return
        target = member or (ctx.author if isinstance(ctx.author, discord.Member) else None)
        if target is None:
            return

        stats = voice_repo.get_voice_user(ctx.guild.id, target.id)
        progress = get_rank_progress(stats["total_seconds"])
        rank_pos = voice_repo.get_user_rank_position(ctx.guild.id, target.id)

        embed = create_mimi_embed(color=COLORS["voice"])
        embed.set_author(name=f"{target.display_name}'s Voice Statistics", icon_url=target.display_avatar.url)
        embed.add_field(name="🎙️ Total Voice Time", value=f"**{format_seconds(stats['total_seconds'])}**", inline=True)
        embed.add_field(name="✨ Voice XP", value=f"**{stats['xp']:,} XP**", inline=True)
        embed.add_field(name="🏆 Leaderboard Rank", value=f"**#{rank_pos}**" if rank_pos else "Unranked", inline=True)
        embed.add_field(name="🎖️ Current Tier", value=f"**{progress.current_rank.name}**", inline=True)
        embed.add_field(
            name="🎯 Next Milestone",
            value=(
                f"**{progress.next_rank.name}** ({format_seconds(progress.next_rank.required_seconds)})\n"
                f"Progress: **{progress.progress_percent}%**"
                if progress.next_rank
                else "Max Milestone Reached! 👑"
            ),
            inline=True,
        )
        await ctx.reply(embed=embed)

    @commands.hybrid_command(
        name="voicerank",
        aliases=["vrank"],
        usage=">voicerank [@user]",
        help="View your current voice rank milestone and progression details.",
    )
    @commands.guild_only()
    @app_commands.describe(member="Member whose voice rank progression you want to check")
    async def voicerank_cmd(self, ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
        if ctx.guild is None:
            return
        target = member or (ctx.author if isinstance(ctx.author, discord.Member) else None)
        if target is None:
            return

        stats = voice_repo.get_voice_user(ctx.guild.id, target.id)
        progress = get_rank_progress(stats["total_seconds"])

        total_bars = 12
        filled_bars = round((progress.progress_percent / 100) * total_bars)
        progress_bar = "▰" * filled_bars + "▱" * (total_bars - filled_bars)

        next_name = progress.next_rank.name if progress.next_rank else "Completed! 👑"
        tiers_text = "\n".join(
            f"{'✅' if stats['total_seconds'] >= m.required_seconds else '🔒'} **{m.name}** — {format_seconds(m.required_seconds)}"
            for m in VOICE_MILESTONES
        )

        embed = create_mimi_embed(
            description=(
                f"Current Tier: **{progress.current_rank.name}**\n"
                f"Total Logged: **{format_seconds(stats['total_seconds'])}**\n\n"
                f"**Next Milestone:** {next_name}\n"
                f"`[{progress_bar}]` **{progress.progress_percent}%**"
            ),
            color=COLORS["voice"],
        )
        embed.set_author(name=f"{target.display_name}'s Voice Rank", icon_url=target.display_avatar.url)
        embed.add_field(name="📜 All Milestone Tiers", value=tiers_text, inline=False)
        await ctx.reply(embed=embed)

    @commands.hybrid_command(
        name="voicetop",
        aliases=["vtop", "voiceleaderboard", "vlb"],
        usage=">voicetop",
        help="Displays the top members with the most voice activity in the server.",
    )
    @commands.guild_only()
    async def voicetop_cmd(self, ctx: commands.Context) -> None:
        if ctx.guild is None:
            return

        top_users = voice_repo.get_leaderboard(ctx.guild.id, 10)
        if not top_users:
            await ctx.reply(
                embed=info_embed(
                    "Leaderboard Empty",
                    "No voice channel activity has been logged in this server yet! Join a voice channel to get started :3",
                )
            )
            return

        medals = ["🥇", "🥈", "🥉"]
        lines: list[str] = []
        for idx, entry in enumerate(top_users):
            medal = medals[idx] if idx < len(medals) else f"`#{idx + 1}`"
            progress = get_rank_progress(entry["total_seconds"])
            lines.append(
                f"{medal} <@{entry['user_id']}> — **{format_seconds(entry['total_seconds'])}** "
                f"({entry['xp']:,} XP) • {progress.current_rank.name}"
            )

        embed = create_mimi_embed(
            title="🎙️ TechyHub™ Voice Leaderboard • Top 10",
            description="\n\n".join(lines),
            color=COLORS["voice"],
        )
        await ctx.reply(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(VoiceCog(bot))
