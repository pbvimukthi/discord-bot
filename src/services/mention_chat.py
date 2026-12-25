from __future__ import annotations

import random
import re

_NON_WORD_RE = re.compile(r"[^\w\s']", re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")
_FLEX_GREETING_RE = re.compile(r"\b(hi+|hey+|hello+|hewwo+)\b")


def _normalize_text(content: str) -> str:
    cleaned = _NON_WORD_RE.sub(" ", content.lower())
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def _contains_phrase(text: str, phrase: str) -> bool:
    return f" {phrase} " in f" {text} "


_GREETINGS: list[tuple[list[str], list[str]]] = [
    (
        ["good morning", "morning"],
        [
            "Good morninggg!! ☀️💕 Have a wonderful day!",
            "Morninnng~! Did you sleep well? 🐱",
        ],
    ),
    (
        ["good night", "night"],
        [
            "Good nighttt! Sweet dreams! 🌙💕",
            "Sleep well! Don’t let the bed bugs bite! :3",
        ],
    ),
    (
        ["how are you", "how r u", "whats up"],
        [
            "I'm doing great!! Thanks for asking! 💕 How about you?",
            "Mimi is happy as always! Hehe~ 🐱",
        ],
    ),
    (
        ["thank you", "thanks", "ty"],
        [
            "You’re welcomeee!! 💕",
            "Anything for you! Hehe~ :3",
            "No problem! Happy to help! 🐱",
        ],
    ),
    (
        ["goodbye", "see ya", "cya", "bye"],
        [
            "Byeeee!! Come back soon! 💕",
            "See you later!! Take care! 🐱",
            "Bai baiii~! :3",
        ],
    ),
]

_INSULTS: list[tuple[list[str], list[str]]] = [
    (
        ["you are bad", "you're bad", "ur bad", "you suck", "you are useless", "you're useless"],
        [
            "EXCUSE MEEE?! 😭 I am doing my best!",
            "Hmph! You could do better yourself! 😤",
            "That was mean... I am telling the cats! 🐱",
            "Rude! Absolutely RUDE! 💢",
        ],
    ),
    (
        ["fuck you", "f you", "f u", "fu"],
        [
            "HEY!! Watch your language! 😾",
            "Wow... someone woke up on the wrong side of the bed! 💀",
            "No u. 😼",
            "I will pretend I did not hear that... 🥺",
        ],
    ),
    (
        ["what the fuck", "wtf", "what da fuck", "what the hell", "wth"],
        [
            "EXCUSE ME?! WHAT THE FUCK?! 😭",
            "Language!! There are children here... probably. 💀",
            "I beg your finest pardon?! 😭",
            "Girl, I was NOT ready for that. 💀",
            "WHAT?! WHAT DID I DO?! 😭",
            "Calm downnn, bestie. Take a deep breath. 💕",
            "Mimi.exe has stopped understanding humanity.",
            "That escalated quickly... 😭",
            "You kiss your motherboard with that mouth?! 😭",
            "I am too cute for this kind of language. >:(",
        ],
    ),
    (
        ["you are stupid", "you're stupid", "ur stupid", "you idiot", "dumb bot"],
        [
            "I am not stupid! I am just processing... slowly! 😭",
            "At least I am trying! Hmph! 💢",
            "Says the person arguing with a bot! 💀",
        ],
    ),
    (
        ["i hate you", "hate you", "you are annoying", "you're annoying"],
        [
            "That hurts my little digital heart... 🥺",
            "Well, I still like you! So there! 💕",
            "Too bad! You are stuck with me! :p",
        ],
    ),
    (
        ["shut up", "shut it", "be quiet"],
        [
            "Make me! 😼",
            "Okay... *dramatically goes silent* 🥺",
            "Hmph! Fine! ...for 3 seconds.",
        ],
    ),
]


def get_greeting_response(content: str) -> str | None:
    text = _normalize_text(content)
    if _FLEX_GREETING_RE.search(text):
        return random.choice([
            "Hiiii!! 💕 How are you doing?",
            "Heyyy!! Nice to see you! :3",
            "Hewwooo~! 🐱💕",
            "Hellooo! Did you miss me? :p",
        ])

    for phrases, responses in _GREETINGS:
        if any(_contains_phrase(text, p) for p in phrases):
            return random.choice(responses)
    return None


def get_insult_response(content: str) -> str | None:
    text = _normalize_text(content)
    for phrases, responses in _INSULTS:
        if any(_contains_phrase(text, p) for p in phrases):
            return random.choice(responses)
    return None


def get_mention_response(content: str) -> str | None:
    """Returns a playful response if Mimi is mentioned (insults take priority)."""
    return get_insult_response(content) or get_greeting_response(content)
