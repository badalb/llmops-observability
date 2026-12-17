"""Aggregate unique workflow records, never exported telemetry deliveries."""

from collections import Counter
from decimal import Decimal
from importlib import import_module

from .agent_models import Reason, StepType as Kind
from .trajectory_evaluator import EXHAUSTED, evaluate

latency = import_module("concepts.04_latency_monitoring.latency_monitoring")


def aggregate(executions, expected=None):
    roots = {r.run_id: r for r in executions if r.parent_id is None}
    n = len(roots)
    expected = n if expected is None else expected
    if expected < n:
        raise ValueError("Expected count below attempted workflows")
    runs = {r.run_id: r for root in roots.values() for r in root.walk()}
    steps = {s.step_id: s for r in runs.values() for s in r.steps if s.kind != Kind.END}
    calls = [s for s in steps.values() if s.kind == Kind.LLM]
    tools = {t.invocation_id: t for r in runs.values() for t in r.tools}
    attempts = [t for t in tools.values() if t.authorized]
    amounts = [s.cost_usd for s in calls if s.cost_usd is not None]
    counts = [s.usage.total_tokens for s in calls if s.usage and s.usage.total_tokens is not None]
    cost = sum(amounts, Decimal(0)) if amounts or not calls else None
    complete = len(amounts) == len(calls)
    completed = [r for r in roots.values() if r.outcome]
    succeeded = sum(r.outcome.successful for r in completed)
    reasons = Counter(r.outcome.reason for r in completed)
    times = latency.summarize(completed)
    per_tool = {}
    for name in sorted({t.name for t in tools.values()}):
        group = [t for t in attempts if t.name == name]
        per_tool[name] = {"attempts": len(group), "successes": sum(t.status == "success" for t in group),
                          "retries": sum(t.attempt > 1 for t in group),
                          "denied": sum(t.name == name and not t.authorized for t in tools.values())}
    return {
        "expected_tasks": expected, "attempted_tasks": n, "completed_tasks": len(completed),
        "successful_tasks": succeeded, "task_success_rate": succeeded / expected if expected else None,
        "executions": len(runs), "steps": len(steps), "llm_calls": len(calls), "tool_attempts": len(attempts),
        "average_steps": len(steps) / len(runs) if runs else None,
        "average_llm_calls": len(calls) / len(runs) if runs else None,
        "average_tool_calls": len(attempts) / len(runs) if runs else None,
        "tool_success_rate": sum(t.status == "success" for t in attempts) / len(attempts) if attempts else None,
        "retries": sum(t.attempt > 1 for t in attempts), "denials": len(tools) - len(attempts),
        "by_tool": per_tool, "terminations": dict(reasons),
        "loop_rate": reasons[Reason.LOOP_DETECTED] / n if n else None,
        "budget_exhaustion_rate": sum(reasons[r] for r in EXHAUSTED) / n if n else None,
        "known_tokens": sum(counts) if counts or not calls else None,
        "unknown_usage": len(calls) - len(counts), "unknown_cost": len(calls) - len(amounts),
        "known_cost_usd": cost, "cost_complete": complete,
        "cost_per_success_usd": cost / succeeded if complete and succeeded else None,
        "trajectory_compliance": sum(evaluate(r)["trajectory"]["passed"] for r in completed) / n if n else None,
        **{k: times[k] for k in ("average_ms", "p50_ms", "p95_ms", "p99_ms")},
    }
