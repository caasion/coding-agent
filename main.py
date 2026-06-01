import os
import sys

from dotenv import load_dotenv
from opentelemetry import trace
from respan_tracing import RespanTelemetry, workflow

from agent.llm import LLMClient
from agent.planner import Planner
from agent.executor import Executor
from agent.checker import Checker

load_dotenv()

# Initialize Respan tracing (must happen before any decorated function runs)
telemetry = RespanTelemetry(
    app_name="coding_agent",
    api_key=os.environ.get("RESPAN_API_KEY", ""),
)

# Respan metadata prefix — attributes under this prefix appear as
# filterable tags in the Respan dashboard trace detail view.
_META = "respan.metadata"


@workflow(name="coding_agent_run")
def run(repo_path: str, task: str):
    span = trace.get_current_span()

    print(f"Task: {task}")
    print(f"Repo: {repo_path}\n")

    llm = LLMClient()
    print(f"Using backend: {llm.backend} ({llm.model})\n")

    # Tag the trace with run metadata
    span.set_attribute(f"{_META}.repo_name", os.path.basename(repo_path))
    span.set_attribute(f"{_META}.model", llm.model)

    planner = Planner(llm=llm)
    plan = planner.plan(task=task, repo_path=repo_path)
    print(f"Plan: {len(plan)} steps")
    for step in plan:
        print(f"  {step['step']}. [{step['type']}] {step['description']}")
    print()

    span.set_attribute(f"{_META}.num_steps_planned", len(plan))

    executor = Executor(llm=llm)
    history = executor.execute(plan=plan, task=task, repo_path=repo_path)

    checker = Checker(llm=llm)
    verdict = checker.check(task=task, repo_path=repo_path, step_history=history)

    span.set_attribute(f"{_META}.num_steps_executed", len(history))
    span.set_attribute(f"{_META}.self_check_passed", verdict["passed"])
    span.set_attribute(f"{_META}.self_check_confidence", verdict["confidence"])

    print(f"\nResult: {'PASSED' if verdict['passed'] else 'FAILED'}")
    print(f"Confidence: {verdict['confidence']}/5")
    print(f"Summary: {verdict['summary']}")
    if verdict["issues"]:
        print("Issues:")
        for issue in verdict["issues"]:
            print(f"  - {issue}")

    return verdict


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python main.py <repo_path> <task>")
        sys.exit(1)
    run(repo_path=sys.argv[1], task=sys.argv[2])
