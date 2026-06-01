import json

from opentelemetry import trace
from respan_tracing import task

from .llm import LLMClient
from .prompt_manager import get_prompt
from .tools import git_diff

FALLBACK_SYSTEM_PROMPT = """You are a code reviewer. You will be given the original task and a git diff of all changes made by an autonomous coding agent.
Your job is to assess whether the changes correctly and completely address the task.

Return ONLY a JSON object with these fields:
- "passed": boolean — did the agent successfully complete the task?
- "issues": array of strings — specific problems found (empty array if passed)
- "confidence": integer 1-5 — how confident are you in this assessment?
- "summary": string — one sentence describing what was done

Do not include any explanation outside the JSON object."""


class Checker:
    def __init__(self, llm: LLMClient | None = None):
        self.llm = llm or LLMClient()

    @task(name="self_checker")
    def check(self, task: str, repo_path: str, step_history: list) -> dict:
        diff = git_diff(repo_path)

        executor_summary = ""
        for h in step_history:
            executor_summary += (
                f"Step {h['step']} ({h['type']}): {h['description']}\n"
                f"  Tool: {h.get('tool_called', 'N/A')}\n"
                f"  Result: {_truncate(str(h.get('result', '')), 300)}\n\n"
            )

        user_message = (
            f"## Original task\n{task}\n\n"
            f"## Git diff of all changes\n```diff\n{diff}\n```\n\n"
            f"## Executor summary\n{executor_summary}"
        )

        try:
            template = get_prompt("coding-agent/self-checker")
            system_prompt = template.format(task=task, git_diff=diff)
            span = trace.get_current_span()
            span.set_attribute("prompt.id", template.prompt_id)
            span.set_attribute("prompt.version", template.version)
        except Exception:
            system_prompt = FALLBACK_SYSTEM_PROMPT

        raw = self.llm.complete(system=system_prompt, user_message=user_message, max_tokens=2048)
        verdict = _parse_json_response(raw)
        if verdict is None:
            verdict = {
                "passed": False,
                "issues": [f"Failed to parse checker response: {raw[:200]}"],
                "confidence": 1,
                "summary": "Checker produced invalid JSON.",
            }

        return verdict


_decoder = json.JSONDecoder()


def _parse_json_response(raw: str) -> dict | None:
    """Extract a JSON object from the LLM response using raw_decode."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    if start == -1:
        return None
    try:
        obj, _ = _decoder.raw_decode(text, start)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    return None


def _truncate(s: str, max_len: int) -> str:
    if len(s) <= max_len:
        return s
    return s[:max_len] + "... (truncated)"
