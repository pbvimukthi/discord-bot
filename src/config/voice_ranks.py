from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VoiceMilestone:
    id: str
    name: str
    required_seconds: int
    role_key: str
    description: str
    color: int


VOICE_MILESTONES: list[VoiceMilestone] = [
    VoiceMilestone(
        id="quiet_one",
        name="Quiet One 🗣️",
        required_seconds=0,
        role_key="quietOne",
        description="Your voice journey begins!",
        color=0x95A5A6,
    ),
    VoiceMilestone(
        id="chatterbox",
        name="Chatterbox 💬",
        required_seconds=5 * 3600,
        role_key="chatterbox",
        description="Spent at least 5 hours in voice channels.",
        color=0x3498DB,
    ),
    VoiceMilestone(
        id="talkative",
        name="Talkative 🎙️",
        required_seconds=15 * 3600,
        role_key="talkative",
        description="Spent at least 15 hours in voice channels.",
        color=0x2ECC71,
    ),
    VoiceMilestone(
        id="social_butterfly",
        name="Social Butterfly 🦋",
        required_seconds=35 * 3600,
        role_key="socialButterfly",
        description="Spent at least 35 hours in voice channels.",
        color=0x9B59B6,
    ),
    VoiceMilestone(
        id="professional_yapper",
        name="Professional Yapper 📢",
        required_seconds=70 * 3600,
        role_key="professionalYapper",
        description="Spent at least 70 hours in voice channels.",
        color=0xE67E22,
    ),
    VoiceMilestone(
        id="yap_god",
        name="Yap God 👑",
        required_seconds=120 * 3600,
        role_key="yapGod",
        description="Spent at least 120 hours in voice channels.",
        color=0xF1C40F,
    ),
    VoiceMilestone(
        id="yap_overlord",
        name="Yap Overlord 🔥",
        required_seconds=200 * 3600,
        role_key="yapOverlord",
        description="The ultimate voice chat legend!",
        color=0xE74C3C,
    ),
]


@dataclass(frozen=True)
class RankProgress:
    current_rank: VoiceMilestone
    next_rank: VoiceMilestone | None
    progress_percent: int


def get_rank_progress(total_seconds: int) -> RankProgress:
    """Calculates the current rank and progress toward the next rank."""
    current_rank: VoiceMilestone | None = None
    next_rank: VoiceMilestone | None = None

    for milestone in VOICE_MILESTONES:
        if total_seconds >= milestone.required_seconds:
            current_rank = milestone
        else:
            next_rank = milestone
            break

    if current_rank is None:
        current_rank = VoiceMilestone(
            id="unranked",
            name="Unranked 🌱",
            required_seconds=0,
            role_key="unranked",
            description="No voice activity yet.",
            color=0x95A5A6,
        )

    current_seconds = current_rank.required_seconds
    if next_rank is not None:
        span = next_rank.required_seconds - current_seconds
        progress_percent = min(100, int(((total_seconds - current_seconds) / span) * 100)) if span > 0 else 100
    else:
        progress_percent = 100

    return RankProgress(
        current_rank=current_rank,
        next_rank=next_rank,
        progress_percent=progress_percent,
    )
