"""Metadata and derived measurements only. No prompt or response fields."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from importlib import import_module
from math import isfinite

tokens = import_module("concepts.02_token_monitoring.token_usage")


class Health(StrEnum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"


class State(StrEnum):
    NORMAL = "NORMAL"
    PENDING = "PENDING"
    FIRING = "FIRING"
    RECOVERING = "RECOVERING"
    RESOLVED = "RESOLVED"


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime

    def __post_init__(self):
        if self.start.utcoffset() is None or self.end.utcoffset() is None or self.end <= self.start:
            raise ValueError("Expected an ordered, timezone-aware window")

    @property
    def seconds(self):
        return (self.end - self.start).total_seconds()


@dataclass(frozen=True)
class Event:
    event_id: str
    timestamp: datetime
    workload: str
    model: str
    prompt_version: str
    application_version: str
    tenant: str | None = None
    trace_id: str | None = None
    application: str = "support"
    environment: str = "simulation"
    source: str = "synthetic"
    complete: bool = True
    status: str = "success"
    latency_ms: float | None = None
    streaming: bool = False
    ttft_ms: float | None = None
    retried: bool = False
    usage: tokens.TokenUsage | None = None
    sampled: bool = False
    passed: bool | None = None
    evaluated_at: datetime | None = None
    security: tuple[str, ...] = ()
    retrieval: str = "kb-1"

    def __post_init__(self):
        if not all((self.event_id, self.application, self.environment, self.workload, self.model,
                    self.prompt_version, self.application_version)) or self.timestamp.utcoffset() is None:
            raise ValueError("Missing event identity or timestamp")
        if self.source not in ("synthetic", "measured") or self.status not in (
            "success", "failed", "timed_out", "incomplete"
        ):
            raise ValueError("Invalid measurement source or request status")
        for value in (self.latency_ms, self.ttft_ms):
            if value is not None and (not isfinite(value) or value < 0):
                raise ValueError("Invalid duration")
        if self.ttft_ms is not None and not self.streaming:
            raise ValueError("TTFT requires token-level streaming")
        if self.passed is not None and (not self.sampled or type(self.passed) is not bool):
            raise ValueError("Only sampled requests can have evaluation scores")
        if self.evaluated_at is not None and self.evaluated_at.utcoffset() is None:
            raise ValueError("Evaluation time must include a timezone")
        if not set(self.security) <= {"authorization_denial", "policy_violation", "prompt_injection"}:
            raise ValueError("Invalid signal")


@dataclass(frozen=True)
class SLI:
    value: float | Decimal | None
    samples: int
    applicable: bool = True
    good: int | None = None

    def __post_init__(self):
        if type(self.samples) is not int or self.samples < 0:
            raise ValueError("Invalid SLI sample count")
        if self.good is not None and (type(self.good) is not int or not 0 <= self.good <= self.samples):
            raise ValueError("Invalid successful event count")
        if self.value is not None and (not isfinite(self.value) or self.value < 0):
            raise ValueError("Invalid observed value")


@dataclass(frozen=True)
class SLO:
    direction: str
    target: float
    minimum: int
    dimension: str


@dataclass(frozen=True)
class Snapshot:
    window: Window
    application: str
    environment: str
    source: str
    operational: dict
    quality: dict
    financial: dict
    agents: dict
    security: dict
    indicators: dict[str, SLI]
    complete: bool
    metadata: dict


@dataclass(frozen=True)
class ErrorBudget:
    target: float
    eligible: int
    successful: int | None
    unsuccessful: int | None
    permitted: int | None
    consumed: int | None
    remaining: int | None
    consumption_pct: float | None
    failure_rate: float | None
    burn_rate: float | None
    status: str


@dataclass(frozen=True)
class AlertRule:
    name: str
    metric: str
    condition: str
    threshold: float
    severity: str
    violation_seconds: int
    recovery_seconds: int
    minimum: int
    cooldown_seconds: int


@dataclass
class Alert:
    fingerprint: str
    name: str
    severity: str
    state: State = State.NORMAL
    since: datetime | None = None
    last_notification: datetime | None = None


@dataclass(frozen=True)
class Change:
    timestamp: datetime
    kind: str
    workload: str
    previous: str
    current: str
    application: str = "support"
    environment: str = "simulation"


@dataclass(frozen=True)
class Correlation:
    change: Change
    observation: str
    hypothesis: str
    proven_cause: bool = False
