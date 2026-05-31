"""Thin LLM client abstraction — routes all calls through the Respan gateway.

Primary path: OpenAI SDK → Respan gateway (api.respan.ai) → provider.
Fallback: direct Anthropic or Groq SDK if RESPAN_API_KEY is not set.
"""

import os
import time

RESPAN_BASE_URL = "https://api.respan.ai/api"


def get_llm_config() -> dict:
    """Return dict with 'backend', 'api_key', 'model', and optionally 'base_url'."""
    respan_key = os.environ.get("RESPAN_API_KEY", "")
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY", "")
    groq_key = os.environ.get("GROQ_API_KEY", "")

    if respan_key:
        return {
            "backend": "respan",
            "api_key": respan_key,
            "base_url": RESPAN_BASE_URL,
            "model": "groq/llama-3.3-70b-versatile",
        }
    elif anthropic_key:
        return {
            "backend": "anthropic",
            "api_key": anthropic_key,
            "model": "claude-sonnet-4-20250514",
        }
    elif groq_key:
        return {
            "backend": "groq",
            "api_key": groq_key,
            "model": "llama-3.3-70b-versatile",
        }
    else:
        raise RuntimeError(
            "No LLM API key found. Set RESPAN_API_KEY, ANTHROPIC_API_KEY, or GROQ_API_KEY."
        )


class LLMClient:
    """Unified interface — prefers Respan gateway, falls back to direct SDKs."""

    def __init__(self, config: dict | None = None):
        if config is None:
            config = get_llm_config()
        self.backend = config["backend"]
        self.model = config["model"]

        if self.backend == "respan":
            from openai import OpenAI
            self._client = OpenAI(
                api_key=config["api_key"],
                base_url=config["base_url"],
            )
        elif self.backend == "anthropic":
            from anthropic import Anthropic
            self._client = Anthropic(api_key=config["api_key"])
        elif self.backend == "groq":
            from groq import Groq
            self._client = Groq(api_key=config["api_key"])
        else:
            raise ValueError(f"Unknown backend: {self.backend}")

    def complete(self, system: str, user_message: str, max_tokens: int = 2048) -> str:
        """Send a system + user message and return the text response.

        Retries once on rate limit (429) with a short backoff.
        """
        for attempt in range(2):
            try:
                return self._call(system, user_message, max_tokens)
            except Exception as e:
                if "429" in str(e) or "rate_limit" in str(e).lower():
                    if attempt == 0:
                        wait = 10
                        print(f"    [llm] Rate limited, waiting {wait}s...")
                        time.sleep(wait)
                        continue
                raise
        return self._call(system, user_message, max_tokens)

    def _call(self, system: str, user_message: str, max_tokens: int) -> str:
        if self.backend in ("respan", "groq"):
            response = self._client.chat.completions.create(
                model=self.model,
                max_tokens=max_tokens,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_message},
                ],
            )
            return response.choices[0].message.content.strip()
        elif self.backend == "anthropic":
            response = self._client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user_message}],
            )
            return response.content[0].text.strip()
