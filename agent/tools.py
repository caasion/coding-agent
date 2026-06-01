import os
import subprocess


def read_file(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"error: {e}"


def write_file(path: str, content: str) -> str:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return "ok"
    except Exception as e:
        return f"error: {e}"


def run_shell(command: str, cwd: str = ".") -> dict:
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=120,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "CI": "1"}
        )
        return {
            "stdout": result.stdout,
            "stderr": result.stderr,
            "exit_code": result.returncode,
        }
    except Exception as e:
        return {"stdout": "", "stderr": str(e), "exit_code": 1}


def git_status(repo_path: str) -> str:
    try:
        result = subprocess.run(
            ["git", "status", "--short"],
            cwd=repo_path,
            capture_output=True,
            text=True,
        )
        return result.stdout or "(clean)"
    except Exception as e:
        return f"error: {e}"


def git_diff(repo_path: str) -> str:
    try:
        result = subprocess.run(
            ["git", "diff", "HEAD"],
            cwd=repo_path,
            capture_output=True,
            text=True,
        )
        return result.stdout or "(no changes)"
    except Exception as e:
        return f"error: {e}"


def git_add(repo_path: str, paths: list[str]) -> str:
    try:
        result = subprocess.run(
            ["git", "add"] + paths,
            cwd=repo_path,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            return f"error: {result.stderr}"
        return "ok"
    except Exception as e:
        return f"error: {e}"


def git_commit(repo_path: str, message: str) -> str:
    try:
        result = subprocess.run(
            ["git", "commit", "-m", message],
            cwd=repo_path,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            return f"error: {result.stderr}"
        return result.stdout
    except Exception as e:
        return f"error: {e}"


def list_directory(path: str, depth: int = 2) -> str:
    try:
        lines = []
        _walk(path, "", depth, lines)
        return "\n".join(lines) if lines else "(empty directory)"
    except Exception as e:
        return f"error: {e}"


def _walk(current: str, prefix: str, depth: int, lines: list[str]):
    if depth < 0:
        return
    try:
        entries = sorted(os.listdir(current))
    except PermissionError:
        return
    # skip hidden dirs and common noise
    entries = [e for e in entries if not e.startswith(".") and e not in ("node_modules", "__pycache__", ".git")]
    for i, entry in enumerate(entries):
        full = os.path.join(current, entry)
        is_last = i == len(entries) - 1
        connector = "└── " if is_last else "├── "
        lines.append(f"{prefix}{connector}{entry}")
        if os.path.isdir(full):
            extension = "    " if is_last else "│   "
            _walk(full, prefix + extension, depth - 1, lines)


TOOL_MAP = {
    "read_file": read_file,
    "write_file": write_file,
    "run_shell": run_shell,
    "git_status": git_status,
    "git_diff": git_diff,
    "git_add": git_add,
    "git_commit": git_commit,
    "list_directory": list_directory,
}
