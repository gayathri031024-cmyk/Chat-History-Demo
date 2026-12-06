"""Generates the assistant's reply.

With GROQ_API_KEY set, it calls Groq's OpenAI-compatible chat API using the recent
conversation as context. Without a key it returns a placeholder, so the app and the
tests work offline. This is a demo helper, not KAAL AI code.
"""
import logging
import os

import httpx
from fastapi import HTTPException

log = logging.getLogger("llm")
URL = "https://api.groq.com/openai/v1/chat/completions"
SYSTEM_PROMPT = "You are a helpful assistant in a demo app. Answer clearly and briefly. Reply in plain text without Markdown."


def generate_reply(messages: list[dict]) -> str:
    """messages is a list of {"role": "user" | "assistant", "content": str}, oldest first."""
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return f"(demo reply) You said: {messages[-1]['content']}"
    model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
    try:
        r = httpx.post(
            URL,
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model,
                "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages,
                "max_tokens": 1024,
            },
            timeout=30,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
        # Details go to the server log only (never the key, never the user's screen).
        detail = ""
        if isinstance(e, httpx.HTTPStatusError):
            detail = f" status={e.response.status_code} body={e.response.text[:300]}"
        log.warning("Model call failed: %s%s", type(e).__name__, detail)
        # Don't leak provider details to the user, and don't save a half-finished exchange.
        raise HTTPException(502, "The assistant is unavailable right now. Please try again.")
