import json
import os

from opentelemetry import trace
from respan_tracing import task

from .llm import LLMClient
from .prompt_manager import get_prompt
from .tools import list_directory, read_file

FALLBACK_SYSTEM_PROMPT = """You are a senior software engineer. You will be given a coding task and the structure of a repository.
Your job is to produce a precise, ordered execution plan to complete the task.

Return ONLY a JSON array of steps. Each step has:
- "step": integer (1-indexed)
- "type": one of "read", "write", "shell", "git", "verify"
- "description": a specific, concrete description of what to do

Be conservative. Prefer small, targeted changes. Do not plan more than 10 steps.
Do not include any explanation outside the JSON array.

IMPORTANT: All shell commands run non-interactively (no stdin). When planning shell steps, always specify non-interactive flags (e.g. --yes, -y, --template) so commands never prompt for user input."""


class Planner:
    def __init__(self, llm: LLMClient | None = None):
        self.llm = llm or LLMClient()

    @task(name="planner")
    def plan(self, task: str, repo_path: str) -> list[dict]:
        repo_structure = list_directory(repo_path, depth=3)

        key_files = self._find_key_files(repo_path, repo_structure)
        file_contents = ""
        for fpath in key_files:
            content = read_file(fpath)
            if not content.startswith("error:"):
                file_contents += f"\n--- {fpath} ---\n{content}\n"

        user_message = (
            f"## Task\n{task}\n\n"
            f"## Repository structure\n```\n{repo_structure}\n```\n\n"
            f"## Key file contents\n{file_contents if file_contents else '(no key files found)'}"
        )

        try:
            template = get_prompt("coding-agent/planner")
            system_prompt = template.format(
                task=task,
                repo_structure=repo_structure,
                file_contents=file_contents if file_contents else "(no key files found)",
            )
            span = trace.get_current_span()
            span.set_attribute("prompt.id", template.prompt_id)
            span.set_attribute("prompt.version", template.version)
        except Exception:
            system_prompt = FALLBACK_SYSTEM_PROMPT

        raw = self.llm.complete(system=system_prompt, user_message=user_message)
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1]
            raw = raw.rsplit("```", 1)[0]

        plan = json.loads(raw)
        return plan

    def _find_key_files(self, repo_path: str, structure: str) -> list[str]:
        candidates = [
            "README.md",
            "readme.md",
            "main.py",
            "app.py",
            "index.py",
            "setup.py",
            "pyproject.toml",
            "package.json",
        ]
        found = []
        for name in candidates:
            full = os.path.join(repo_path, name)
            if os.path.isfile(full):
                found.append(full)
        # Also grab any .py files in root (up to 3)
        try:
            for entry in sorted(os.listdir(repo_path)):
                if entry.endswith(".py") and os.path.join(repo_path, entry) not in found:
                    found.append(os.path.join(repo_path, entry))
                    if len(found) >= 5:
                        break
        except Exception:
            pass
        return found
