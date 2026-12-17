"""Evaluate observable prerequisites without prescribing a complete sequence."""

from .agent_models import Reason, StepType as Kind
from .tool_observer import ALLOWED, DATABASE, DEPENDENCIES, HISTORY, INCIDENTS

REQUIRED = {"IncidentRCA": {INCIDENTS, DATABASE}, "QualityAssessment": {HISTORY, DEPENDENCIES},
            "ReleaseManager": set()}
EXHAUSTED = {Reason.MAX_STEPS_EXCEEDED, Reason.MAX_LLM_CALLS_EXCEEDED,
             Reason.MAX_TOOL_CALLS_EXCEEDED, Reason.TOKEN_BUDGET_EXCEEDED,
             Reason.COST_BUDGET_EXCEEDED, Reason.TIMEOUT}


def evaluate(root):
    failures = []
    for run in root.walk():
        kinds = [s.kind for s in run.steps]
        selected = {s.tool for s in run.steps if s.kind == Kind.SELECT}
        succeeded = {t.name for t in run.tools if t.status == "success" and t.authorized}
        ordered = (Kind.GENERATE in kinds and Kind.VALIDATE in kinds and Kind.PLAN in kinds
                   and kinds.index(Kind.PLAN) < kinds.index(Kind.GENERATE) < kinds.index(Kind.VALIDATE)
                   and all(kinds.index(Kind.PLAN) < i < kinds.index(Kind.GENERATE)
                           for i, k in enumerate(kinds) if k in (Kind.TOOL, Kind.DELEGATE)))
        authorized = set()
        for step in run.steps:
            if step.kind == Kind.AUTH and step.status == "success":
                authorized.add((step.tool, step.attempt))
            elif step.kind == Kind.TOOL:
                key = (step.tool, step.attempt)
                if key not in authorized:
                    ordered = False
                authorized.discard(key)
        checks = {
            "required tools missing": REQUIRED[run.agent] <= succeeded,
            "inappropriate selection": selected <= ALLOWED[run.agent],
            "unauthorized attempt": all(t.authorized for t in run.tools),
            "invalid ordering": ordered,
            "unnecessary repetition": not any(s.repeated for s in run.steps),
            "resource limit or unknown usage": run.outcome.reason not in EXHAUSTED | {Reason.MEASUREMENT_UNAVAILABLE},
            "incorrect termination": kinds[-1:] == [Kind.END] and kinds.count(Kind.END) == 1
                                     and run.outcome.reason == Reason.GOAL_ACHIEVED,
            "invalid or absent response": run.outcome.validated,
            "delegation unsuccessful": run.agent != "ReleaseManager" or any(d.successful for d in run.delegations),
        }
        failures.extend(f"{run.agent}: {reason}" for reason, passed in checks.items() if not passed)
    return {"outcome": {"passed": root.outcome.successful, "score": int(root.outcome.successful),
                        "reason": root.outcome.reason},
            "trajectory": {"passed": not failures, "score": int(not failures), "reasons": failures}}
