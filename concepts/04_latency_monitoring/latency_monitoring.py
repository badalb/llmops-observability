"""Elapsed times are milliseconds. Wall time is correlation metadata only."""

import asyncio
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from math import ceil, isfinite
from typing import Literal

from opentelemetry.trace import StatusCode, format_trace_id


@dataclass(frozen=True)
class LatencyRecord:
    request_id: str
    operation: str
    attempt_id: str
    started_at: datetime
    duration_ms: float
    status: Literal["success", "failed", "timed_out", "cancelled"] = "success"
    model: str | None = None
    trace_id: str | None = None
    execution_mode: Literal["mock", "synthetic", "live"] = "mock"

    def __post_init__(self):
        if not isfinite(self.duration_ms) or self.duration_ms < 0:
            raise ValueError("Expected a finite non-negative duration")
        if self.started_at.utcoffset() is None:
            raise ValueError("Expected timezone-aware start")
        object.__setattr__(self, "started_at", self.started_at.astimezone(UTC))
        if self.status not in ("success", "failed", "timed_out", "cancelled"):
            raise ValueError("Invalid execution status")


class Recorder:
    def __init__(self, tracer, meter, clock=time.perf_counter):
        self.clock = clock
        self.tracer = tracer
        self.records: list[LatencyRecord] = []
        self.histogram = meter.create_histogram(
            "app.operation.duration", unit="ms",
            explicit_bucket_boundaries_advisory=[1, 2, 5, 10, 20, 50, 100, 250, 500, 1000],
        )

    @contextmanager
    def measure(self, request_id, operation, attempt_id, model=None):
        with self.tracer.start_as_current_span(
            operation, record_exception=False, set_status_on_exception=False
        ) as span:
            if model:
                span.set_attribute("gen_ai.request.model", model)
            status = "success"
            started = datetime.now(UTC)
            start = self.clock()
            try:
                yield span
            except asyncio.CancelledError:
                status = "cancelled"
                raise
            except TimeoutError:
                status = "timed_out"
                raise
            except Exception:
                status = "failed"
                raise
            finally:
                elapsed = (self.clock() - start) * 1000
                trace_id = format_trace_id(span.get_span_context().trace_id)
                self.records.append(LatencyRecord(request_id, operation, attempt_id, started,
                                                  elapsed, status, model, trace_id))
                labels = {"app.operation": operation, "app.status": status}
                span.set_attributes(labels)
                span.set_attribute("app.duration_ms", elapsed)
                if status != "success":
                    span.set_status(StatusCode.ERROR)
                self.histogram.record(elapsed, labels)


def summarize(rows: list[LatencyRecord]) -> dict:
    values = sorted(row.duration_ms for row in rows)
    n = len(values)
    counts = Counter(row.status for row in rows)
    return {
        "count": n,
        **{status: counts[status] for status in ("success", "failed", "timed_out", "cancelled")},
        "min_ms": values[0] if n else None,
        "max_ms": values[-1] if n else None,
        "average_ms": sum(values) / n if n else None,
        **{f"p{p}_ms": values[ceil(p * n / 100) - 1] if n else None for p in (50, 95, 99)},
    }


def aggregate(rows: list[LatencyRecord]) -> dict:
    operations, models = defaultdict(list), defaultdict(list)
    for row in rows:
        operations[row.operation].append(row)
        if row.model:
            models[row.model].append(row)
    return {
        "requests": summarize(operations.get("request", [])),
        "by_operation": {key: summarize(group) for key, group in operations.items()},
        "by_model": {key: summarize(group) for key, group in models.items()},
    }


def check_budgets(rows: list[LatencyRecord], limits_ms: dict[str, float]) -> list[dict]:
    results = []
    for row in rows:
        if row.operation in limits_ms:
            limit = limits_ms[row.operation]
            if not isfinite(limit) or limit < 0:
                raise ValueError("Invalid latency budget")
            results.append({"request_id": row.request_id, "operation": row.operation,
                            "attempt_id": row.attempt_id, "limit_ms": limit,
                            "remaining_ms": limit - row.duration_ms,
                            "violated": row.duration_ms > limit})
    return results
