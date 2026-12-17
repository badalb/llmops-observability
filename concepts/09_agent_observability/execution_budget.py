"""One local meter per business task, shared across all delegated agents."""

import time
from dataclasses import dataclass
from decimal import Decimal
from math import isfinite

from .agent_models import Reason, StepType


@dataclass(frozen=True)
class Budget:
    max_steps: int = 60
    max_llm_calls: int = 6
    max_tool_calls: int = 8
    max_retries: int = 1
    max_tokens: int = 2000
    max_cost: Decimal = Decimal("0.02")
    max_duration_ms: float = 1000

    def __post_init__(self):
        for n in (self.max_steps, self.max_llm_calls, self.max_tool_calls, self.max_retries, self.max_tokens):
            if type(n) is not int or n < 0:
                raise ValueError("Expected nonnegative integer limit")
        if (not isinstance(self.max_cost, Decimal) or not self.max_cost.is_finite() or self.max_cost < 0
                or not isfinite(self.max_duration_ms) or self.max_duration_ms < 0):
            raise ValueError("Invalid cost or time limit")


class Stop(Exception):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason.value)


class SimClock:
    """Monotonic seconds advanced by the scenario, without wall-clock sleeps."""

    def __init__(self):
        self.ms = 0

    def __call__(self):
        return self.ms / 1000

    def advance(self, ms):
        if ms < 0:
            raise ValueError("Time cannot go backwards")
        self.ms += ms


class Meter:
    def __init__(self, limits, clock=time.perf_counter):
        self.limits, self.clock = limits, clock
        self.start = clock()
        self.steps = self.calls = self.tools = self.tokens = 0
        self.cost = Decimal(0)

    def check_time(self):
        if (self.clock() - self.start) * 1000 >= self.limits.max_duration_ms:
            raise Stop(Reason.TIMEOUT)

    def check_spend(self, tokens, cost):
        if tokens is None or cost is None:
            raise Stop(Reason.MEASUREMENT_UNAVAILABLE)
        if self.tokens + tokens > self.limits.max_tokens:
            raise Stop(Reason.TOKEN_BUDGET_EXCEEDED)
        if self.cost + cost > self.limits.max_cost:
            raise Stop(Reason.COST_BUDGET_EXCEEDED)

    def before(self, kind, estimate=None):
        self.check_time()
        if self.steps >= self.limits.max_steps:
            raise Stop(Reason.MAX_STEPS_EXCEEDED)
        if kind == StepType.LLM:
            if self.calls >= self.limits.max_llm_calls:
                raise Stop(Reason.MAX_LLM_CALLS_EXCEEDED)
            self.check_spend(*estimate)
            self.calls += 1
        if kind == StepType.TOOL:
            if self.tools >= self.limits.max_tool_calls:
                raise Stop(Reason.MAX_TOOL_CALLS_EXCEEDED)
            self.tools += 1
        self.steps += 1

    def account(self, tokens, cost):
        if tokens is None or cost is None:
            raise Stop(Reason.MEASUREMENT_UNAVAILABLE)
        self.tokens += tokens
        self.cost += cost
        self.check_spend(0, Decimal(0))
