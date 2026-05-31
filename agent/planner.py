import json
import os

from respan_tracing import task

from .llm import LLMClient
from .tools import list_directory, read_file

SYSTEM_PROMPT = """You are a senior software engineer. You will be given a coding task and the structure of a repository.
Your job is to produce a precise, ordered execution plan to complete the task.

Return ONLY a JSON array of steps. Each step has:
- "step": integer (1-indexed)
- "type": one of "read", "write", "shell", "git", "verify"
- "description": a specific, concrete description of what to do

Be conservative. Prefer small, targeted changes. Do not plan more than 10 steps.
Do not include any explanation outside the JSON array."""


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

        raw = self.llm.complete(system=SYSTEM_PROMPT, user_message=user_message)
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
