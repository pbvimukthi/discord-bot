from __future__ import annotations

import asyncio
import re
from typing import Any

import aiohttp

from src.config.config import config
from src.utils.logger import logger

SYSTEM_PROMPT = (
    "You are a friendly, helpful, knowledgeable AI assistant living inside a Discord server. "
    "Answer questions naturally, clearly, and conversationally. Be concise when possible, "
    "but explain things properly when needed. You can help with programming, technology, gaming, "
    "general knowledge, and everyday questions. Use Discord-friendly formatting. "
    "Never pretend to know something you don't know."
)

_CODE_FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)")


def split_discord_message(text: str, max_len: int = 1950) -> list[str]:
    """Splits a long response into <=2000-char Discord chunks, preserving code blocks."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= 2000:
        return [cleaned]

    chunks: list[str] = []
    remaining = cleaned
    open_lang: str | None = None

    while remaining:
        prefix = f"```{open_lang}\n" if open_lang is not None else ""
        budget = max_len - len(prefix)
        if budget < 200:
            budget = max_len

        if len(remaining) <= budget:
            chunk = prefix + remaining
            chunks.append(chunk)
            break

        window = remaining[:budget]
        split_at = -1
        for sep in ("\n\n", "\n", " "):
            idx = window.rfind(sep)
            if idx > budget // 3:
                split_at = idx + len(sep)
                break
        if split_at == -1:
            split_at = budget

        part = remaining[:split_at].rstrip()
        remaining = remaining[split_at:].lstrip()

        # Track whether a fenced code block is left open at the end of `part`
        fence_state = open_lang
        for line in part.splitlines():
            stripped = line.lstrip()
            if stripped.startswith("```"):
                if fence_state is None:
                    match = _CODE_FENCE_RE.match(stripped)
                    fence_state = match.group(1) if match else ""
                else:
                    fence_state = None

        chunk = prefix + part
        if fence_state is not None:
            chunk += "\n```"
            open_lang = fence_state
        else:
            open_lang = None

        chunks.append(chunk)

    return chunks


def _extract_ai_text(payload: dict[str, Any]) -> str | None:
    """Extracts generated text from Cloudflare Workers AI response JSON."""
    result = payload.get("result")
    if isinstance(result, dict):
        resp = result.get("response")
        if isinstance(resp, str) and resp.strip():
            return resp.strip()
        choices = result.get("choices")
        if isinstance(choices, list) and choices:
            msg = choices[0].get("message") if isinstance(choices[0], dict) else None
            if isinstance(msg, dict) and isinstance(msg.get("content"), str) and msg["content"].strip():
                return msg["content"].strip()

    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        msg = choices[0].get("message") if isinstance(choices[0], dict) else None
        if isinstance(msg, dict) and isinstance(msg.get("content"), str) and msg["content"].strip():
            return msg["content"].strip()

    return None


class AIService:
    def __init__(self) -> None:
        self._session: aiohttp.ClientSession | None = None

    def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=25, connect=5)
            connector = aiohttp.TCPConnector(limit=20, ttl_dns_cache=300)
            self._session = aiohttp.ClientSession(timeout=timeout, connector=connector)
        return self._session

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
            self._session = None

    async def ask(self, prompt: str, bot_id: int | None = None) -> str:
        """Sends a user prompt to Cloudflare Workers AI and returns the reply text."""
        account_id = config.ai.account_id
        auth_token = config.ai.auth_token
        model = config.ai.model

        if not account_id:
            logger.warn("[MIMI-AI] Missing CLOUDFLARE_ACCOUNT_ID configuration.")
            return "AI chat isn't configured yet (missing Cloudflare Account ID)."

        if not auth_token:
            logger.warn("[MIMI-AI] Missing CLOUDFLARE_AUTH_TOKEN configuration.")
            return "AI chat isn't configured yet (missing Cloudflare API token)."

        url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
        headers = {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
        }

        session = self._get_session()
        try:
            async with session.post(url, headers=headers, json=payload) as resp:
                if resp.status in (401, 403):
                    logger.error(f"[MIMI-AI] Cloudflare authentication failed (HTTP {resp.status}).")
                    return "I couldn't authenticate with the AI service. Please check the Cloudflare API token."

                if resp.status == 429:
                    logger.warn("[MIMI-AI] Cloudflare Workers AI rate limit or quota reached (HTTP 429).")
                    return "I'm getting too many AI requests right now (rate limit reached). Please try again in a moment!"

                if resp.status != 200:
                    logger.error(f"[MIMI-AI] Cloudflare API returned HTTP {resp.status}.")
                    return "The AI service had a hiccup right now. Please try again in a moment!"

                data = await resp.json(content_type=None)
        except asyncio.TimeoutError:
            logger.warn("[MIMI-AI] Cloudflare Workers AI request timed out.")
            return "The AI took too long to respond. Please try again!"
        except aiohttp.ClientError as err:
            logger.error(f"[MIMI-AI] Network error contacting Cloudflare Workers AI: {type(err).__name__}")
            return "I couldn't reach the AI service due to a network issue. Please try again shortly!"
        except Exception as err:
            logger.error(f"[MIMI-AI] Unexpected error calling Cloudflare Workers AI: {type(err).__name__}")
            return "Something went wrong while talking to the AI. Please try again!"

        if not isinstance(data, dict) or data.get("success") is False:
            logger.error("[MIMI-AI] Cloudflare API returned an unsuccessful response.")
            return "The AI service returned an error right now. Please try again in a moment!"

        answer = _extract_ai_text(data)
        if not answer:
            logger.warn("[MIMI-AI] Cloudflare API returned an empty or unexpected response format.")
            return "I received an empty response from the AI. Could you try rephrasing your question?"

        if bot_id is not None:
            answer = re.sub(rf"<@!?{bot_id}>", "", answer).strip()

        return answer


ai_service = AIService()
