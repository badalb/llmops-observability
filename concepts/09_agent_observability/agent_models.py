"""Observable metadata only. No prompt, tool payload or private reasoning fields."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from importlib import import_module
from math import isfinite
from uuid import uuid4

tokens = import_module("concepts.02_token_monitoring.token_usage")


def uid():
    return str(uuid4())


class StepType(StrEnum):
    INIT = "initialization"
    PLAN = "planning"
    LLM = "llm_invocation"
    SELECT = "tool_selection"
    AUTH = "tool_authorization"
    TOOL = "tool_execution"
    OBSERVE = "observation"
    UPDATE = "state_update"
    DELEGATE = "agent_delegation"
    GENERATE = "response_generation"
    VALIDATE = "response_validation"
    END = "termination"


class Reason(StrEnum):
    GOAL_ACHIEVED = "GOAL_ACHIEVED"
    MAX_STEPS_EXCEEDED = "MAX_STEPS_EXCEEDED"
    MAX_LLM_CALLS_EXCEEDED = "MAX_LLM_CALLS_EXCEEDED"
    MAX_TOOL_CALLS_EXCEEDED = "MAX_TOOL_CALLS_EXCEEDED"
    TOKEN_BUDGET_EXCEEDED = "TOKEN_BUDGET_EXCEEDED"
    COST_BUDGET_EXCEEDED = "COST_BUDGET_EXCEEDED"
    TIMEOUT = "TIMEOUT"
    LOOP_DETECTED = "LOOP_DETECTED"
    TOOL_FAILURE = "TOOL_FAILURE"
    AUTHORIZATION_DENIED = "AUTHORIZATION_DENIED"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    CANCELLED = "CANCELLED"
    MEASUREMENT_UNAVAILABLE = "MEASUREMENT_UNAVAILABLE"


@dataclass
class Step:
    kind: StepType
    started_at: datetime
    step_id: str = field(default_factory=uid)
    completed_at: datetime | None = None
    duration_ms: float = 0
    status: str = "running"
    attempt: int = 1
    tool: str | None = None
    model: str | None = None
    prompt_version: str | None = None
    usage: tokens.TokenUsage | None = None
    cost_usd: Decimal | None = None
    estimated_tokens: int | None = None
    estimated_usd: Decimal | None = None
    state_fingerprint: str | None = None
    repeated: bool = False

    def __post_init__(self):
        self.kind = StepType(self.kind)
        if (not self.step_id or self.attempt < 1 or not isfinite(self.duration_ms)
                or self.duration_ms < 0 or self.started_at.utcoffset() is None):
            raise ValueError("Invalid step metadata")


@dataclass
class ToolInvocation:
    name: str
    run_id: str
    step_id: str
    authorized: bool
    attempt: int
    invocation_id: str = field(default_factory=uid)
    status: str = "pending"
    duration_ms: float | None = None
    result_count: int | None = None
    error_category: str | None = None
    retry_outcome: str = "none"
    action_fingerprint: str | None = None
    result_fingerprint: str | None = None


@dataclass(frozen=True)
class Delegation:
    parent_id: str
    child_id: str
    task_id: str
    successful: bool


@dataclass(frozen=True)
class Outcome:
    reason: Reason
    successful: bool
    validated: bool
    review_required: bool | None = None

    def __post_init__(self):
        if self.successful != (self.reason == Reason.GOAL_ACHIEVED) or self.successful and not self.validated:
            raise ValueError("Inconsistent business outcome")


@dataclass
class Execution:
    agent: str
    task_id: str
    trace_id: str
    started_at: datetime
    parent_id: str | None = None
    run_id: str = field(default_factory=uid)
    steps: list[Step] = field(default_factory=list)
    tools: list[ToolInvocation] = field(default_factory=list)
    children: list["Execution"] = field(default_factory=list)
    delegations: list[Delegation] = field(default_factory=list)
    completed_at: datetime | None = None
    duration_ms: float = 0
    status: str = "running"
    outcome: Outcome | None = None

    def __post_init__(self):
        if (not all((self.agent, self.task_id, self.trace_id, self.run_id))
                or self.parent_id == self.run_id or self.started_at.utcoffset() is None
                or not isfinite(self.duration_ms) or self.duration_ms < 0):
            raise ValueError("Invalid agent execution")

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()
