"""Scripted workflows. Each top-level call owns its own meter and trace."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import partial
from importlib import import_module

from opentelemetry.context import Context
from opentelemetry.trace import StatusCode, format_trace_id

from .agent_models import Delegation, Execution, Outcome, Reason, Step, StepType as Kind, tokens, uid
from .execution_budget import Budget, Meter, SimClock, Stop
from .loop_detector import LoopDetector, fingerprint
from .tool_observer import DATABASE, DEPENDENCIES, HISTORY, INCIDENTS, invoke

costs = import_module("concepts.03_cost_monitoring.cost_monitoring")
pricing = import_module("concepts.03_cost_monitoring.pricing").load_registry()
prompts = import_module("concepts.05_prompt_versioning.prompt_registry")
render = import_module("concepts.05_prompt_versioning.prompt_renderer").render
matches = import_module("concepts.06_model_benchmarking.evaluator").matches
EPOCH = datetime(2025, 3, 1, tzinfo=UTC)
PROMPT = prompts.Prompt("investigation", "1.0", "Fictional evidence review",
                        "Return a structured assessment.", "{operation} for {incident}: {evidence}",
                        ("operation", "incident", "evidence"), "mock-small", prompts.Generation(0, 128), EPOCH)


# Independent response contracts for the three fictional tasks.
EXPECTED = {
    "IncidentRCA": {"conclusion": "connection_pool_saturation", "evidence": ["DB-1", "INC-7", "INC-8"]},
    "QualityAssessment": {"conclusion": "review_required", "evidence": ["REL-2", "SVC-3"]},
    "ReleaseManager": {"conclusion": "hold_release", "evidence": ["assessment"]},
}


class Workflow:
    def __init__(self, tracer, scenario, budget, clock, threshold):
        self.tracer, self.scenario = tracer, scenario
        self.clock = clock
        self.meter = Meter(budget, clock)
        self.threshold = threshold
        self.task_id = uid()

    def now(self):
        return EPOCH + timedelta(seconds=self.clock()) if isinstance(self.clock, SimClock) else datetime.now(UTC)

    @contextmanager
    def step(self, run, kind, *, ms=1, tool=None, attempt=1, estimate=None):
        if run.outcome is not None:
            raise RuntimeError("Agent already terminated")
        self.meter.before(kind, estimate)
        start = self.clock()
        action = Step(kind, self.now(), tool=tool, attempt=attempt)
        run.steps.append(action)
        with self.tracer.start_as_current_span(kind.value, record_exception=False,
                                              set_status_on_exception=False) as span:
            span.set_attributes({"app.step.id": action.step_id, "app.attempt": attempt})
            if tool:
                span.set_attribute("gen_ai.tool.name", tool)
            try:
                yield action, span
                if isinstance(self.clock, SimClock):
                    self.clock.advance(ms)
                if action.status == "running":
                    action.status = "success"
                self.meter.check_time()
            except Stop as stop:
                action.status = "failed"
                span.set_status(StatusCode.ERROR, stop.reason.value)
                raise
            finally:
                action.completed_at = self.now()
                action.duration_ms = round((self.clock() - start) * 1000, 6)
                span.set_attributes({"app.step.status": action.status, "app.duration_ms": action.duration_ms})
                if kind == Kind.TOOL and run.tools and run.tools[-1].step_id == action.step_id:
                    run.tools[-1].duration_ms = action.duration_ms

    def model(self, run, operation, evidence=()):
        def price(usage, key):
            event = tokens.UsageEvent(run.task_id, "fictional", PROMPT.model, operation, key, usage,
                                      trace_id=run.trace_id, event_id=key, timestamp=self.now())
            return costs.calculate(event, "mock", pricing).total_cost

        estimate = tokens.TokenUsage("estimated", 80, 20, 0)
        projected = (estimate.total_tokens, price(estimate, uid()))
        with self.step(run, Kind.LLM, ms=25, estimate=projected) as (action, span):
            action.model, action.prompt_version = PROMPT.model, PROMPT.version
            action.estimated_tokens, action.estimated_usd = projected
            render(PROMPT, {"operation": operation, "incident": "Fictional-42",
                            "evidence": ", ".join(evidence)})
            usage = (tokens.TokenUsage("unknown") if self.scenario == "unknown" else
                     tokens.TokenUsage("provider_reported", 100, 20, 0))
            action.usage = usage
            action.cost_usd = price(usage, action.step_id)
            span.set_attributes({"gen_ai.request.model": PROMPT.model, "gen_ai.prompt.name": PROMPT.name,
                                 "app.prompt.version": PROMPT.version, "app.operation": operation})
            if usage.total_tokens is not None:
                span.set_attributes({"gen_ai.usage.input_tokens": usage.input_tokens,
                                     "gen_ai.usage.output_tokens": usage.output_tokens})
            if action.cost_usd is not None:
                span.set_attribute("app.cost.usd", str(action.cost_usd))
        self.meter.account(usage.total_tokens, action.cost_usd)

    def investigate(self, run):
        scenario = self.scenario
        detector = LoopDetector(self.threshold)
        tools = [INCIDENTS, DATABASE]
        if run.agent == "QualityAssessment":
            tools = [HISTORY, DEPENDENCIES]
        elif scenario == "denied":
            tools = [DEPENDENCIES]
        elif scenario in ("progress", "inefficient", "loop"):
            repeats = self.threshold if scenario == "loop" else 2
            tools = [INCIDENTS] * repeats + [DATABASE]
        evidence = set()
        for name in tools:
            call, results = invoke(run, partial(self.step, run),
                                   name, scenario, self.meter.limits.max_retries)
            with self.step(run, Kind.OBSERVE) as (_, span):
                span.add_event("evidence.received", {"app.result_count": len(results)})
            with self.step(run, Kind.UPDATE) as (action, span):
                # The progress scenario processes one previously unseen record per visit.
                unseen = sorted(set(results) - evidence)
                evidence.update(unseen[:1] if scenario == "progress" else unseen)
                action.state_fingerprint = fingerprint(sorted(evidence))
                action.repeated, loop = detector.observe(call.action_fingerprint,
                                                         call.result_fingerprint, action.state_fingerprint)
                span.set_attribute("app.state.sha256", action.state_fingerprint)
                span.add_event("next_action", {"app.decision": "stop" if loop else
                               "respond" if name == tools[-1] else "select_tool"})
            if loop:
                raise Stop(Reason.LOOP_DETECTED)
        return sorted(evidence)

    def execute(self, agent, parent=None):
        start = self.clock()
        with self.tracer.start_as_current_span("agent.run", context=Context() if not parent else None,
                                              record_exception=False) as root:
            run = Execution(agent, self.task_id, format_trace_id(root.get_span_context().trace_id),
                            self.now(), parent_id=parent.run_id if parent else None)
            root.set_attributes({"gen_ai.agent.name": agent, "app.agent.run_id": run.run_id,
                                 "app.task.id": self.task_id, "app.execution.mode": "mock",
                                 "app.latency.source": "synthetic" if isinstance(self.clock, SimClock) else "measured"})
            if parent:
                root.set_attribute("app.agent.parent_id", parent.run_id)
                parent.children.append(run)
            validated = False
            try:
                with self.step(run, Kind.INIT):
                    pass
                if self.scenario == "cancelled":
                    raise Stop(Reason.CANCELLED)
                with self.step(run, Kind.PLAN):
                    self.model(run, "plan")
                if agent == "ReleaseManager":
                    with self.step(run, Kind.DELEGATE) as (_, span):
                        child = self.execute("QualityAssessment", run)
                        run.delegations.append(Delegation(run.run_id, child.run_id, self.task_id,
                                                          child.outcome.successful))
                        span.add_event("delegation.returned", {"app.child.success": child.outcome.successful})
                        if not child.outcome.successful:
                            raise Stop(child.outcome.reason)
                        evidence = ["assessment"]
                else:
                    evidence = self.investigate(run)
                with self.step(run, Kind.GENERATE):
                    self.model(run, "respond", evidence)
                    if agent == "IncidentRCA":
                        conclusion = "connection_pool_saturation" if "DB-1" in evidence else "unknown"
                    elif agent == "QualityAssessment":
                        conclusion = "review_required" if "REL-2" in evidence else "unknown"
                    else:
                        conclusion = "hold_release" if child.outcome.review_required else "ready"
                    response = {"conclusion": conclusion, "evidence": evidence}
                    if self.scenario == "invalid":
                        response.pop("evidence")
                with self.step(run, Kind.VALIDATE):
                    validated = matches("strict_object", response, EXPECTED[agent])
                    if not validated:
                        raise Stop(Reason.VALIDATION_FAILED)
                reason = Reason.GOAL_ACHIEVED
            except Stop as stop:
                reason = stop.reason
            success = reason == Reason.GOAL_ACHIEVED
            review = conclusion == "review_required" if success and agent == "QualityAssessment" else None
            run.outcome = Outcome(reason, success, validated, review)
            run.status = "success" if success else "cancelled" if reason == Reason.CANCELLED else "failed"
            run.completed_at = self.now()
            run.duration_ms = round((self.clock() - start) * 1000, 6)
            run.steps.append(Step(Kind.END, run.completed_at, completed_at=run.completed_at, status=run.status))
            root.set_attributes({"app.termination.reason": reason.value, "app.duration_ms": run.duration_ms,
                                 "app.agent.status": run.status, "app.task.success": success})
            root.add_event("termination", {"app.termination.reason": reason.value})
            if not success:
                root.set_status(StatusCode.ERROR, reason.value)
            return run


def run_agent(tracer, scenario="success", budget=Budget(), *, clock=None, threshold=3):
    workflow = Workflow(tracer, scenario, budget, clock if clock is not None else SimClock(), threshold)
    agent = "ReleaseManager" if scenario in ("delegation", "child_failure") else "IncidentRCA"
    return workflow.execute(agent)
