import json

from opentelemetry import trace
from respan_tracing import task as respan_task

from .llm import LLMClient
from .prompt_manager import get_prompt
from .tools import TOOL_MAP

_tracer = trace.get_tracer(__name__)

FALLBACK_SYSTEM_PROMPT = """You are executing a specific step in a coding task.
You have access to these tools: read_file, write_file, run_shell, git_status, git_diff, git_add, git_commit, list_directory.

Given the current step description and recent history, respond ONLY with a JSON object:
{
  "tool": "<tool_name>",
  "args": {<tool arguments as key-value pairs>}
}

Be precise. Use exact file paths. Do not explain your reasoning outside the JSON.

IMPORTANT: Shell commands run non-interactively with no stdin. Always use non-interactive flags:
- npm/npx: use --yes or -y flags (e.g. "npx --yes create-vite my-app --template react")
- apt: use -y
- pip: use --no-input
- git: avoid interactive commands
Never run a command that requires user input or confirmation prompts."""

MAX_LLM_CALLS = 15


class Executor:
    def __init__(self, llm: LLMClient | None = None):
        self.llm = llm or LLMClient()

    @respan_task(name="executor")
    def execute(self, plan: list[dict], task: str, repo_path: str) -> list[dict]:
        step_history = []
        llm_calls = 0

        for step in plan:
            if llm_calls >= MAX_LLM_CALLS:
                print(f"  [executor] Hit {MAX_LLM_CALLS} LLM call cap, stopping.")
                break

            step_num = step["step"]
            step_type = step["type"]
            description = step["description"]

            with _tracer.start_as_current_span(f"step_{step_num}_{step_type}") as span:
                span.set_attribute("step.num", step_num)
                span.set_attribute("step.type", step_type)
                span.set_attribute("step.description", description)

                print(f"  Step {step_num} ({step_type}): {description}")

                # Build context from last 3 step results
                recent = step_history[-3:]
                history_text = ""
                for h in recent:
                    history_text += (
                        f"\n--- Step {h['step']} ({h['type']}): {h['description']} ---\n"
                        f"Tool: {h.get('tool_called', 'N/A')}\n"
                        f"Result: {_truncate(str(h.get('result', '')), 1000)}\n"
                    )

                user_message = (
                    f"## Task\n{task}\n\n"
                    f"## Repository path\n{repo_path}\n\n"
                    f"## Current step\n"
                    f"Step {step_num} ({step_type}): {description}\n\n"
                    f"## Recent history\n{history_text if history_text else '(first step)'}"
                )

                tool_call, result = self._execute_step(user_message)
                llm_calls += 1

                # Check for error and retry once
                is_error = _is_error(result)
                if is_error and llm_calls < MAX_LLM_CALLS:
                    print(f"    [retry] Tool returned error, retrying with error context...")
                    retry_message = (
                        f"{user_message}\n\n"
                        f"## Previous attempt failed\n"
                        f"Tool called: {tool_call.get('tool', 'unknown')}\n"
                        f"Args: {json.dumps(tool_call.get('args', {}))}\n"
                        f"Error: {_truncate(str(result), 500)}\n\n"
                        f"Try a different approach to accomplish this step."
                    )
                    tool_call, result = self._execute_step(retry_message)
                    llm_calls += 1

                span.set_attribute("step.tool_called", tool_call.get("tool", "unknown"))

                step_history.append({
                    "step": step_num,
                    "type": step_type,
                    "description": description,
                    "tool_called": tool_call.get("tool", "unknown"),
                    "args": tool_call.get("args", {}),
                    "result": result,
                })
                print(f"    -> {tool_call.get('tool', '?')}: {_truncate(str(result), 120)}")

        return step_history

    def _execute_step(self, user_message: str) -> tuple[dict, any]:
        try:
            try:
                template = get_prompt("coding-agent/executor-step")
                system_prompt = template.format(
                    task="(see user message)",
                    current_step="(see user message)",
                    recent_history="(see user message)",
                    last_error="(see user message)",
                )
                span = trace.get_current_span()
                span.set_attribute("prompt.id", template.prompt_id)
                span.set_attribute("prompt.version", template.version)
            except Exception:
                system_prompt = FALLBACK_SYSTEM_PROMPT

            raw = self.llm.complete(
                system=system_prompt,
                user_message=user_message,
                max_tokens=4096,
            )
            tool_call = _parse_json_response(raw)
            if tool_call is None:
                return {"tool": "error", "args": {}}, f"Failed to parse LLM response: {raw[:200]}"
        except Exception as e:
            return {"tool": "error", "args": {}}, f"Failed to parse LLM response: {e}"

        tool_name = tool_call.get("tool", "")
        args = _normalize_args(tool_name, tool_call.get("args", {}))

        if tool_name not in TOOL_MAP:
            return tool_call, f"error: unknown tool '{tool_name}'"

        try:
            result = TOOL_MAP[tool_name](**args)
        except Exception as e:
            result = f"error: {e}"

        return tool_call, result


# Common LLM arg name mistakes -> correct arg names
_ARG_ALIASES = {
    "file_path": "path",
    "filepath": "path",
    "filename": "path",
    "file": "path",
    "directory": "cwd",
    "dir": "cwd",
    "working_directory": "cwd",
    "repo_path": "cwd",
    "commit_message": "message",
    "msg": "message",
    "cmd": "command",
    "file_content": "content",
    "file_contents": "content",
    "text": "content",
}


def _normalize_args(tool_name: str, args: dict) -> dict:
    """Fix common LLM arg name mistakes."""
    normalized = {}
    for key, value in args.items():
        new_key = _ARG_ALIASES.get(key, key)
        normalized[new_key] = value

    # Tool-specific fixups
    if tool_name == "run_shell":
        # LLM sometimes uses "args" instead of "command"
        if "command" not in normalized and "args" in normalized:
            normalized["command"] = normalized.pop("args")
    if tool_name == "git_add":
        # Ensure paths is a list
        if "paths" in normalized and isinstance(normalized["paths"], str):
            normalized["paths"] = [normalized["paths"]]

    return normalized


_decoder = json.JSONDecoder()


def _parse_json_response(raw: str) -> dict | None:
    """Extract a JSON object from the LLM response using raw_decode.

    Handles markdown fences, leading text, and trailing text by finding
    the first '{' and letting Python's JSON parser determine where the
    object ends (properly handling nested braces inside strings).
    """
    text = raw.strip()
    # Strip leading fence line (```json etc)
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]

    # Try direct parse first (fast path)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Find first '{' and use raw_decode from there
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


def _is_error(result) -> bool:
    if isinstance(result, str) and result.startswith("error:"):
        return True
    if isinstance(result, dict) and result.get("exit_code", 0) != 0:
        return True
    return False
