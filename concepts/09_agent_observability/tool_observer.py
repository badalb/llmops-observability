"""Explicit allowlists and deterministic local evidence identifiers."""

from opentelemetry.trace import StatusCode

from .agent_models import Reason, StepType as Kind, ToolInvocation
from .execution_budget import Stop
from .loop_detector import fingerprint

INCIDENTS = "retrieve_incidents"
DATABASE = "retrieve_database_metrics"
HISTORY = "retrieve_deployment_history"
DEPENDENCIES = "retrieve_service_dependencies"
ALLOWED = {"IncidentRCA": {INCIDENTS, DATABASE, HISTORY},
           "QualityAssessment": {HISTORY, DEPENDENCIES}, "ReleaseManager": set()}
FIXTURES = {INCIDENTS: ("INC-7", "INC-8"), DATABASE: ("DB-1",),
            HISTORY: ("REL-2",), DEPENDENCIES: ("SVC-3",)}


class ToolError(Exception):
    pass


def execute_tool(name, scenario, attempt):
    if scenario in ("permanent", "child_failure"):
        raise ToolError("permanent")
    if scenario == "retry" and name == INCIDENTS and attempt == 1:
        raise ToolError("transient")
    return FIXTURES[name]


def invoke(run, step, name, scenario, max_retries):
    with step(Kind.SELECT, tool=name):
        pass
    for attempt in range(1, max_retries + 2):
        with step(Kind.AUTH, tool=name, attempt=attempt) as (auth, span):
            allowed = name in ALLOWED[run.agent]
            span.set_attribute("app.tool.authorized", allowed)
            call = ToolInvocation(name, run.run_id, auth.step_id, allowed, attempt)
            if not allowed:
                call.status = "denied"
                call.error_category = "authorization"
                run.tools.append(call)
                raise Stop(Reason.AUTHORIZATION_DENIED)

        with step(Kind.TOOL, tool=name, attempt=attempt, ms=8) as (action, span):
            call.step_id = action.step_id
            run.tools.append(call)
            call.action_fingerprint = fingerprint([name, {"incident": "Fictional-42"}])
            span.set_attribute("app.tool.invocation_id", call.invocation_id)
            span.set_attribute("app.tool.authorized", True)
            try:
                result = execute_tool(name, scenario, attempt)
            except ToolError as exc:
                call.status = action.status = "failed"
                call.error_category = str(exc)
                span.set_status(StatusCode.ERROR)
                span.add_event("exception", {"exception.type": "ToolError",
                                             "app.error.category": call.error_category})
                retry = call.error_category == "transient" and attempt <= max_retries
                call.retry_outcome = "retry_scheduled" if retry else "stopped"
            else:
                call.status = "success"
                call.result_count = len(result)
                call.result_fingerprint = fingerprint(result)
                call.retry_outcome = "recovered" if attempt > 1 else "none"
                span.set_attribute("app.tool.result_count", len(result))
            span.set_attribute("app.tool.retry_outcome", call.retry_outcome)
        if call.status == "success":
            return call, result
        if not retry:
            raise Stop(Reason.TOOL_FAILURE)
