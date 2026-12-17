import socket
from datetime import UTC, datetime
from decimal import Decimal
from importlib import import_module

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from common.telemetry import create_provider

BASE = "concepts.09_agent_observability."
demo = import_module(BASE + "demo")
runner = import_module(BASE + "agent_runner")
tools = import_module(BASE + "tool_observer")
models = import_module(BASE + "agent_models")
loops = import_module(BASE + "loop_detector")
Kind, Reason, Budget = models.StepType, models.Reason, demo.Budget


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "never-log-test-secret")
    monkeypatch.setenv("LLM_EXECUTION_MODE", "live")
    monkeypatch.setattr(socket.socket, "connect", lambda *_: pytest.fail("network call"))
    exporter = InMemorySpanExporter()
    provider = create_provider(exporter, "test-agent")
    try:
        yield provider.get_tracer("test"), exporter
    finally:
        provider.shutdown()


def test_models():
    with pytest.raises(ValueError):
        models.Execution("agent", "", "trace", datetime.now(UTC))
    with pytest.raises(ValueError):
        models.Step(Kind.TOOL, datetime.now(UTC), attempt=0)
    with pytest.raises(ValueError):
        models.Outcome(Reason.TOOL_FAILURE, True, False)
    with pytest.raises(ValueError):
        Budget(max_retries=-1)


def test_success_and_order(local):
    tracer, exporter = local
    run = runner.run_agent(tracer)
    assert run.outcome.successful and run.outcome.validated
    kinds = [s.kind for s in run.steps]
    assert kinds[:6] == [Kind.INIT, Kind.PLAN, Kind.LLM, Kind.SELECT, Kind.AUTH, Kind.TOOL]
    assert kinds[-4:] == [Kind.GENERATE, Kind.LLM, Kind.VALIDATE, Kind.END]
    assert all(s.completed_at >= s.started_at for s in run.steps)
    assert run.duration_ms == 78
    spans = exporter.get_finished_spans()
    root = spans[-1]
    assert root.parent is None and root.attributes["app.agent.status"] == "success"
    assert all(format(s.context.trace_id, "032x") == run.trace_id for s in spans)
    parents = {s.context.span_id: s.name for s in spans}
    for span in spans[:-1]:
        if span.name == Kind.LLM:
            assert parents[span.parent.span_id] in (Kind.PLAN, Kind.GENERATE)
            assert span.attributes["gen_ai.usage.input_tokens"] == 100
            assert span.attributes["app.cost.usd"] == "0.00032"
        else:
            assert span.parent.span_id == root.context.span_id


def test_tool_metadata(local):
    run = runner.run_agent(local[0])
    first, second = run.tools
    assert first.invocation_id != second.invocation_id
    assert first.step_id in {s.step_id for s in run.steps}
    assert first.authorized and first.result_count == 2 and first.duration_ms == 8
    assert first.run_id == run.run_id and first.status == "success"


def test_denied_never_called(local, monkeypatch):
    monkeypatch.setattr(tools, "execute_tool", lambda *_: pytest.fail("denied tool executed"))
    run = runner.run_agent(local[0], "denied")
    assert run.outcome.reason == Reason.AUTHORIZATION_DENIED
    assert not run.tools[0].authorized and run.tools[0].duration_ms is None
    assert not any(s.kind == Kind.TOOL for s in run.steps)


def test_retry(local):
    run = runner.run_agent(local[0], "retry")
    first, retry, _ = run.tools
    assert first.error_category == "transient" and first.retry_outcome == "retry_scheduled"
    assert retry.attempt == 2 and retry.retry_outcome == "recovered"
    assert demo.evaluate(run)["trajectory"]["passed"]
    assert demo.aggregate([run])["retries"] == 1
    stopped = runner.run_agent(local[0], "retry", Budget(max_retries=0))
    assert len(stopped.tools) == 1 and stopped.outcome.reason == Reason.TOOL_FAILURE


@pytest.mark.parametrize("scenario,reason", [
    ("permanent", Reason.TOOL_FAILURE), ("timeout", Reason.TIMEOUT),
    ("loop", Reason.LOOP_DETECTED), ("invalid", Reason.VALIDATION_FAILED),
    ("step_limit", Reason.MAX_STEPS_EXCEEDED), ("tool_limit", Reason.MAX_TOOL_CALLS_EXCEEDED),
    ("llm_limit", Reason.MAX_LLM_CALLS_EXCEEDED), ("token_limit", Reason.TOKEN_BUDGET_EXCEEDED),
    ("cost_limit", Reason.COST_BUDGET_EXCEEDED), ("cancelled", Reason.CANCELLED),
])
def test_stops(local, scenario, reason):
    budget = Budget(**demo.SCENARIOS[scenario])
    run = runner.run_agent(local[0], scenario, budget)
    assert run.outcome.reason == reason and not run.outcome.successful
    assert run.steps[-1].kind == Kind.END and sum(s.kind == Kind.END for s in run.steps) == 1
    totals = demo.aggregate([run])
    assert totals["steps"] <= budget.max_steps
    assert totals["llm_calls"] <= budget.max_llm_calls
    assert totals["tool_attempts"] <= budget.max_tool_calls
    if scenario == "permanent":
        assert len(run.tools) == 1
    if scenario == "loop":
        assert len(run.tools) == 3


def test_budget_estimate_and_actual(local):
    tracer, _ = local
    rejected = runner.run_agent(tracer, budget=Budget(max_tokens=99))
    assert demo.aggregate([rejected])["llm_calls"] == 0
    for budget, reason in [(Budget(max_tokens=110), Reason.TOKEN_BUDGET_EXCEEDED),
                           (Budget(max_cost=Decimal("0.00030")), Reason.COST_BUDGET_EXCEEDED)]:
        run = runner.run_agent(tracer, budget=budget)
        assert run.outcome.reason == reason
        call = run.steps[-2]
        assert call.estimated_tokens == 100 and call.usage.total_tokens == 120
        assert call.estimated_usd == Decimal("0.00028") and call.cost_usd == Decimal("0.00032")
        assert not run.tools


def test_unknown_usage_and_pricing(local, monkeypatch):
    tracer, _ = local
    run = runner.run_agent(tracer, "unknown")
    assert run.outcome.reason == Reason.MEASUREMENT_UNAVAILABLE
    metrics = demo.aggregate([run])
    assert metrics["known_tokens"] is None and metrics["known_cost_usd"] is None
    assert not metrics["cost_complete"] and metrics["cost_per_success_usd"] is None
    monkeypatch.setattr(runner, "pricing", runner.pricing.__class__([]))
    unpriced = runner.run_agent(tracer)
    assert unpriced.outcome.reason == Reason.MEASUREMENT_UNAVAILABLE
    assert demo.aggregate([unpriced])["llm_calls"] == 0


def test_clock_and_terminal_guard(local):
    clock = runner.SimClock()
    workflow = runner.Workflow(local[0], "success", Budget(max_duration_ms=1), clock, 3)
    run = workflow.execute("IncidentRCA")
    assert run.outcome.reason == Reason.TIMEOUT and clock.ms == 1
    with pytest.raises(RuntimeError):
        with workflow.step(run, Kind.TOOL):
            pytest.fail("late operation")


def test_equivalence_and_progress(local):
    assert loops.fingerprint({"a": 1, "b": 2}) == loops.fingerprint({"b": 2, "a": 1})
    run = runner.run_agent(local[0], "progress")
    assert run.tools[0].action_fingerprint == run.tools[1].action_fingerprint
    states = [s.state_fingerprint for s in run.steps if s.kind == Kind.UPDATE]
    assert len(set(states)) == 3
    assert demo.evaluate(run)["trajectory"]["passed"]
    loop = runner.run_agent(local[0], "loop", threshold=2)
    assert loop.outcome.reason == Reason.LOOP_DETECTED and len(loop.tools) == 2


def test_delegation(local):
    tracer, exporter = local
    parent = runner.run_agent(tracer, "delegation")
    child, = parent.children
    assert child.parent_id == parent.run_id and child.run_id != parent.run_id
    assert parent.trace_id == child.trace_id and parent.task_id == child.task_id
    assert parent.delegations[0].successful and child.tools and child.outcome.review_required
    spans = exporter.get_finished_spans()
    delegation = next(s for s in spans if s.name == Kind.DELEGATE)
    nested = next(s for s in spans if s.attributes.get("app.agent.parent_id"))
    assert nested.parent.span_id == delegation.context.span_id
    assert delegation.parent.span_id == spans[-1].context.span_id
    totals = demo.aggregate([parent, child, parent])
    assert totals["attempted_tasks"] == 1 and totals["executions"] == 2
    assert totals["known_tokens"] == 480 and totals["known_cost_usd"] == Decimal("0.00128")
    assert totals["p95_ms"] == parent.duration_ms
    limited = runner.run_agent(tracer, "delegation", Budget(max_llm_calls=2))
    assert limited.children[0].outcome.reason == limited.outcome.reason == Reason.MAX_LLM_CALLS_EXCEEDED
    assert demo.aggregate([limited])["llm_calls"] == 2


def test_child_failure_single_event(local):
    parent = runner.run_agent(local[0], "child_failure")
    assert parent.outcome.reason == parent.children[0].outcome.reason == Reason.TOOL_FAILURE
    assert not parent.delegations[0].successful
    assert not any(s.kind == Kind.GENERATE for s in parent.steps)
    events = [s.name for s in local[1].get_finished_spans() for e in s.events if e.name == "exception"]
    assert events == [Kind.TOOL]


def test_path_and_outcome(local):
    inefficient = runner.run_agent(local[0], "inefficient")
    score = demo.evaluate(inefficient)
    assert score["outcome"]["passed"] and not score["trajectory"]["passed"]
    assert "unnecessary repetition" in score["trajectory"]["reasons"][0]
    valid = runner.run_agent(local[0])
    valid.steps[3:13] = valid.steps[8:13] + valid.steps[3:8]
    assert demo.evaluate(valid)["trajectory"]["passed"]


def test_metrics(local):
    good = runner.run_agent(local[0])
    failed = runner.run_agent(local[0], "permanent")
    stats = demo.aggregate([good, failed, good], expected=3)
    assert stats["task_success_rate"] == 1/3
    assert stats["completed_tasks"] == 2 and stats["tool_success_rate"] == 2/3
    assert stats["cost_per_success_usd"] == Decimal("0.00096")
    assert stats["average_steps"] == 11
    assert demo.aggregate([])["p95_ms"] is None
    assert demo.aggregate([failed])["cost_per_success_usd"] is None


def test_privacy_and_replay(local):
    report = demo.replay(local[0])
    assert report["metrics"]["known_tokens"] == 3000
    assert report["metrics"]["successful_tasks"] == 5
    serialized = str(report) + "".join(s.to_json() for s in local[1].get_finished_spans())
    for value in ("never-log-test-secret", "Fictional-42", "INC-7", "DB-1",
                  "connection_pool_saturation", runner.PROMPT.system_template):
        assert value not in serialized


def test_authorization_order(local):
    run = runner.run_agent(local[0])
    run.steps[4], run.steps[5] = run.steps[5], run.steps[4]
    assert not demo.evaluate(run)["trajectory"]["passed"]
