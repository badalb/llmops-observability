"""Normalize one usage observation per execution attempt."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

Source = Literal["estimated", "provider_reported", "unknown"]
SOURCES = ("estimated", "provider_reported", "unknown")


def estimate_tokens(text: str) -> int:
    """Approximate one token per four characters, rounded up."""
    return (len(text) + 3) // 4


@dataclass(frozen=True)
class TokenUsage:
    usage_source: Source
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_input_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = field(init=False, default=None)

    def __post_init__(self):
        counts = (self.input_tokens, self.output_tokens,
                  self.cached_input_tokens, self.reasoning_tokens)
        if self.usage_source not in SOURCES:
            raise ValueError("Invalid usage source")
        if self.usage_source == "unknown":
            if any(n is not None for n in counts):
                raise ValueError("Unknown usage requires absent counts")
            return
        if self.input_tokens is None or self.output_tokens is None:
            raise ValueError("Known usage requires both input and output counts")
        if any(type(n) is not int or n < 0 for n in counts if n is not None):
            raise ValueError("Token counts must be non-negative integers")
        if (self.cached_input_tokens or 0) > self.input_tokens:
            raise ValueError("Cached input exceeds input")
        if (self.reasoning_tokens or 0) > self.output_tokens:
            raise ValueError("Reasoning exceeds output")
        object.__setattr__(self, "total_tokens", self.input_tokens + self.output_tokens)


@dataclass(frozen=True)
class UsageEvent:
    request_id: str
    tenant_id: str
    model: str
    operation: str
    attempt_id: str
    usage: TokenUsage
    execution_mode: str = "mock"
    trace_id: str | None = None
    event_id: str = field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


def summarize(events: list[UsageEvent]) -> dict:
    known = [e.usage for e in events if e.usage.total_tokens is not None]
    total = sum(u.total_tokens for u in known)
    return {
        "known_calls": len(known),
        "unknown_calls": len(events) - len(known),
        "input_tokens": sum(u.input_tokens for u in known) if known else None,
        "output_tokens": sum(u.output_tokens for u in known) if known else None,
        "total_tokens": total if known else None,
        "average_tokens_per_known_call": total / len(known) if known else None,
    }


class UsageCollector:
    def __init__(self):
        self.events: dict[str, UsageEvent] = {}
        self.duplicates = 0

    def record(self, event: UsageEvent) -> None:
        if event.event_id in self.events:
            self.duplicates += 1
            return
        self.events[event.event_id] = event

    def report(self) -> dict:
        events = list(self.events.values())

        def group(attribute: str) -> dict:
            groups = defaultdict(list)
            for event in events:
                groups[getattr(event, attribute)].append(event)
            return {key: summarize(group) for key, group in groups.items()}

        return {
            "overall": summarize(events),
            "by_request": group("request_id"),
            "by_tenant": group("tenant_id"),
            "by_model": group("model"),
            "by_source": {
                source: summarize([e for e in events if e.usage.usage_source == source])
                for source in SOURCES
            },
            "duplicate_deliveries": self.duplicates,
        }
