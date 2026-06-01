import os
import re
import requests


RESPAN_API_BASE = "https://api.respan.ai/api"

# Cache fetched prompts in-memory for the lifetime of the process
_prompt_cache: dict[str, "PromptTemplate"] = {}


class PromptTemplate:
    """A compiled prompt template fetched from Respan.

    Stores the raw system message text with {{variable}} placeholders
    and supports .format(**kwargs) to fill them in.
    """

    def __init__(self, content: str, prompt_id: str, version: int):
        self.content = content
        self.prompt_id = prompt_id
        self.version = version

    def format(self, **kwargs) -> str:
        """Replace {{variable}} placeholders with provided values."""
        result = self.content
        for key, value in kwargs.items():
            result = result.replace("{{" + key + "}}", str(value))
        return result

    def __repr__(self) -> str:
        return f"PromptTemplate(id={self.prompt_id!r}, version={self.version})"


def get_prompt(prompt_id: str, *, use_cache: bool = True) -> PromptTemplate:
    """Fetch a prompt from Respan by its prompt_id (e.g. 'coding-agent/planner').

    Returns the live (deployed) version. Falls back to the latest version
    if no version is explicitly deployed.

    If the RESPAN_API_KEY is not set, raises RuntimeError.
    """
    if use_cache and prompt_id in _prompt_cache:
        return _prompt_cache[prompt_id]

    api_key = os.environ.get("RESPAN_API_KEY", "")
    if not api_key:
        raise RuntimeError("RESPAN_API_KEY is not set; cannot fetch prompts.")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    # Fetch prompt detail (includes live_version / current_version)
    url = f"{RESPAN_API_BASE}/v2/prompts/{prompt_id}"
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    # Prefer live_version (deployed), fall back to current_version
    version_data = data.get("live_version") or data.get("current_version")
    if not version_data:
        raise RuntimeError(
            f"Prompt '{prompt_id}' has no deployed or current version in Respan."
        )

    # Extract the system message content from the messages array
    content = _extract_system_content(version_data)
    version_num = version_data.get("version", 0)

    template = PromptTemplate(
        content=content,
        prompt_id=prompt_id,
        version=version_num,
    )

    if use_cache:
        _prompt_cache[prompt_id] = template

    return template


def _extract_system_content(version_data: dict) -> str:
    """Extract the system message text from a PromptVersion's messages array."""
    messages = version_data.get("messages", [])
    for msg in messages:
        if msg.get("role") == "system":
            content = msg.get("content", "")
            if isinstance(content, list):
                # Handle structured content (list of content blocks)
                parts = []
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        parts.append(block["text"])
                    elif isinstance(block, str):
                        parts.append(block)
                return "\n".join(parts)
            return content

    # If no system message, concatenate all message contents as fallback
    parts = []
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, str):
            parts.append(content)
    return "\n".join(parts)


def clear_cache():
    """Clear the in-memory prompt cache."""
    _prompt_cache.clear()
