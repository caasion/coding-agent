import csv
import subprocess
import sys
import time

from main import run

TEST_TASKS = [
    # Easy
    {"id": "easy_1", "task": "Add a docstring to every function in main.py that is missing one", "difficulty": "easy"},
    {"id": "easy_2", "task": "Add type hints to all function signatures in utils.py", "difficulty": "easy"},
    {"id": "easy_3", "task": "Rename the variable `x` to `user_count` everywhere in main.py", "difficulty": "easy"},
    {"id": "easy_4", "task": "Add a __repr__ method to the Config class", "difficulty": "easy"},
    {"id": "easy_5", "task": "Add input validation to the parse() function that raises ValueError on empty input", "difficulty": "easy"},

    # Medium
    {"id": "med_1", "task": "Refactor the main() function to use a config dataclass instead of individual variables", "difficulty": "medium"},
    {"id": "med_2", "task": "Extract the file reading logic from main.py into a separate load_config() function in utils.py", "difficulty": "medium"},
    {"id": "med_3", "task": "Add logging using Python's logging module to replace all print statements", "difficulty": "medium"},
    {"id": "med_4", "task": "Write a pytest test file for the utils.py module with at least 3 test cases", "difficulty": "medium"},
    {"id": "med_5", "task": "Convert the script to use argparse for command-line argument handling", "difficulty": "medium"},

    # Hard
    {"id": "hard_1", "task": "Implement a retry decorator with exponential backoff and apply it to the API call function", "difficulty": "hard"},
    {"id": "hard_2", "task": "Refactor the codebase to use async/await for all I/O operations", "difficulty": "hard"},
    {"id": "hard_3", "task": "Add a caching layer that stores results in a SQLite database to avoid redundant computation", "difficulty": "hard"},
    {"id": "hard_4", "task": "Implement a plugin system that allows new parsers to be registered without modifying core code", "difficulty": "hard"},
    {"id": "hard_5", "task": "Add comprehensive error handling and a structured error response format across all public functions", "difficulty": "hard"},
]


def run_eval(repo_path: str, output_csv: str = "eval_results.csv"):
    results = []

    for test in TEST_TASKS:
        print(f"\nRunning: {test['id']} ({test['difficulty']})")
        start = time.time()

        # Reset repo to clean state before each task
        subprocess.run(["git", "checkout", "."], cwd=repo_path, capture_output=True)
        subprocess.run(["git", "clean", "-fd"], cwd=repo_path, capture_output=True)

        try:
            verdict = run(repo_path=repo_path, task=test["task"])
            duration = round(time.time() - start, 2)
            results.append({
                "id": test["id"],
                "difficulty": test["difficulty"],
                "task": test["task"],
                "passed": verdict["passed"],
                "confidence": verdict["confidence"],
                "issues": "; ".join(verdict["issues"]),
                "summary": verdict["summary"],
                "duration_seconds": duration,
                "error": "",
            })
        except Exception as e:
            duration = round(time.time() - start, 2)
            results.append({
                "id": test["id"],
                "difficulty": test["difficulty"],
                "task": test["task"],
                "passed": False,
                "confidence": 0,
                "issues": "",
                "summary": "",
                "duration_seconds": duration,
                "error": str(e),
            })

        print(f"  {'PASSED' if results[-1]['passed'] else 'FAILED'} ({duration}s)")

    with open(output_csv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)

    print(f"\nResults written to {output_csv}")
    passed = sum(1 for r in results if r["passed"])
    print(f"Pass rate: {passed}/{len(results)} ({round(passed / len(results) * 100)}%)")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python eval_runner.py <repo_path> [output.csv]")
        sys.exit(1)
    repo = sys.argv[1]
    csv_out = sys.argv[2] if len(sys.argv) > 2 else "eval_results.csv"
    run_eval(repo_path=repo, output_csv=csv_out)
