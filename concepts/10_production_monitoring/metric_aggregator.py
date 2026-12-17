"""Aggregate original observations in half-open windows, never local percentiles."""

from decimal import Decimal
from importlib import import_module

from .monitoring_models import Event, SLI, Snapshot, Window, tokens

costs = import_module("concepts.03_cost_monitoring.cost_monitoring")
prices = import_module("concepts.03_cost_monitoring.pricing").load_registry()
latency = import_module("concepts.04_latency_monitoring.latency_monitoring")
agent_metrics = import_module("concepts.09_agent_observability.agent_metrics")


def ratio(num, den):
    return num / den if den else None


def aggregate(events: list[Event], window: Window, *, expected=None, agents=None,
              budget_usd=Decimal("0.1"), tenant=None, workload=None, model=None,
              application="support", environment="simulation", source="synthetic"):
    unique = {}
    for event in events:
        if not window.start <= event.timestamp < window.end:
            continue
        if (event.application, event.environment, event.source) != (application, environment, source):
            continue
        if (tenant and event.tenant != tenant or workload and event.workload != workload
                or model and event.model != model):
            continue
        if unique.setdefault(event.event_id, event) != event:
            raise ValueError("Conflicting request event ID")
    rows = list(unique.values())
    n = len(rows)
    expected = n if expected is None else expected
    if type(expected) is not int or expected < n or budget_usd <= 0:
        raise ValueError("Invalid population or spend limit")
    complete = bool(n) and n == expected and all(r.complete for r in rows)
    succeeded = sum(r.status == "success" for r in rows)
    finished = succeeded + sum(r.status == "failed" for r in rows)
    failed = sum(r.status in ("failed", "timed_out") for r in rows)
    timed = [r for r in rows if r.latency_ms is not None]
    times = latency.summarize([latency.LatencyRecord(
        r.event_id, r.workload, r.event_id, r.timestamp, r.latency_ms,
        execution_mode="synthetic" if source == "synthetic" else "live") for r in timed])
    streams = [r for r in rows if r.streaming]
    first = [r.ttft_ms for r in streams if r.ttft_ms is not None]
    op = dict(expected=expected, attempted=n, completed=finished, successful=succeeded,
              failure_rate=ratio(failed, n), completion_rate=ratio(finished, expected) if complete else None,
              throughput_rps=ratio(n, window.seconds) if complete else None,
              retry_rate=ratio(sum(r.retried for r in rows), n),
              timeout_rate=ratio(sum(r.status == "timed_out" for r in rows), n),
              ttft_ms=max(first, default=None), latency_samples=len(timed),
              **{k: times[k] for k in ("p50_ms", "p95_ms", "p99_ms")})

    sampled = [r for r in rows if r.sampled]
    scored = [r for r in sampled if r.passed is not None]
    passed = sum(r.passed for r in scored)
    dates = [r.evaluated_at for r in scored if r.evaluated_at and r.evaluated_at <= window.end]
    age = (window.end - max(dates)).total_seconds() if dates and len(dates) == len(scored) else None
    quality = dict(sampled=len(sampled), evaluated=len(scored), passed=passed,
                   sampling_rate=ratio(len(sampled), n), coverage=ratio(len(scored), n),
                   task_success=ratio(passed, len(sampled)) if scored else None,
                   quality_pass=ratio(passed, len(scored)), evaluation_age_s=age)
    indicators = {
        "completion_rate": SLI(op["completion_rate"] if complete else None, expected, good=finished if complete else None),
        "failure_rate": SLI(op["failure_rate"] if complete else None, n),
        "p95_ms": SLI(op["p95_ms"] if len(timed) == n else None, len(timed)),
        "ttft_ms": SLI(op["ttft_ms"] if len(first) == len(streams) else None, len(first), bool(streams) or not n),
        "task_success": SLI(quality["task_success"] if len(scored) == len(sampled) else None,
                            len(sampled), good=passed if len(scored) == len(sampled) and scored else None),
        "coverage": SLI(quality["coverage"], n),
        "evaluation_age_s": SLI(age, len(scored)),
    }
    for name, category in (("evidence", "evidence"), ("schema", "structured"), ("abstention", "abstention")):
        group = [r for r in scored if r.workload == category]
        rate = ratio(sum(r.passed for r in group), len(group))
        quality[name] = {"rate": rate, "samples": len(group)}
        indicators[name] = SLI(rate, len(group), not n or any(r.workload == category for r in rows))

    ledger = costs.Ledger(prices)
    for r in rows:
        event = tokens.UsageEvent(r.event_id, r.tenant or "shared", r.model, r.workload, r.event_id,
                                  r.usage or tokens.TokenUsage("unknown"), trace_id=r.trace_id,
                                  event_id=r.event_id, timestamp=r.timestamp)
        ledger.record(event, "mock" if source == "synthetic" else "openai")
    usage = ledger.usage.report()["overall"]
    money = ledger.report()["overall"]
    subtotal = money["amounts"].get("USD", {}).get("known_total")
    priced = complete and subtotal is not None and not money["unknown"] and not money["unpriced"]
    # Attribute cost per evaluated success only to the sampled population.
    cohort = [ledger.records[r.event_id].total_cost for r in sampled]
    per_pass = sum(cohort) / passed if passed and None not in cohort and len(scored) == len(sampled) else None
    financial = dict(input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"],
                     known_tokens=usage["total_tokens"], known_cost_usd=subtotal, cost_complete=priced,
                     unknown_usage=money["unknown"], unpriced=money["unpriced"],
                     average_cost_usd=subtotal / n if priced else None, cost_per_success_usd=per_pass,
                     budget_usd=budget_usd, utilization=subtotal / budget_usd if priced else None)
    indicators["average_cost_usd"] = SLI(financial["average_cost_usd"], n)
    indicators["tokens_per_request"] = SLI(usage["total_tokens"] / n if n and usage["known_calls"] == n else None, n)
    indicators["utilization"] = SLI(financial["utilization"], n)

    if any((tenant, workload, model)) and agents is not None:
        raise ValueError("Provide agent probes only for their own unfiltered workflow scope")
    agent = agent_metrics.aggregate(agents or [])
    roots = agent["attempted_tasks"]
    indicators["agent_success"] = SLI(agent["task_success_rate"], roots, agents is not None, agent["successful_tasks"])
    indicators["loop_rate"] = SLI(agent["loop_rate"], roots, agents is not None)
    tool_rate = agent["tool_success_rate"]
    indicators["tool_failure_rate"] = SLI(1 - tool_rate if tool_rate is not None else None,
                                          agent["tool_attempts"], agents is not None)
    indicators["agent_exhaustion"] = SLI(agent["budget_exhaustion_rate"], roots, agents is not None)
    security = {key: sum(key in r.security for r in rows) if n else None
                for key in ("authorization_denial", "policy_violation", "prompt_injection")}
    indicators["security"] = SLI(sum(security.values()) if n else None, n)
    indicators["telemetry"] = SLI(int(complete), 1)
    metadata = {key: sorted({getattr(r, key) for r in rows}) for key in
                ("workload", "model", "prompt_version", "application_version", "retrieval")}
    return Snapshot(window, application, environment, source, op, quality, financial, agent if roots else {},
                    security, indicators, complete, metadata)
