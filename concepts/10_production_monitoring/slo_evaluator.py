import json
from decimal import Decimal
from math import isfinite
from pathlib import Path

from .monitoring_models import AlertRule, SLO

REQUIRED = {
    "completion_rate": "min", "failure_rate": "max", "p95_ms": "max", "ttft_ms": "max",
    "task_success": "min", "evidence": "min", "schema": "min", "abstention": "min",
    "agent_success": "min", "average_cost_usd": "max", "coverage": "min", "evaluation_age_s": "max",
}
EXTRA = {"tokens_per_request", "loop_rate", "tool_failure_rate", "agent_exhaustion",
         "security", "telemetry", "utilization"}


def load_policy(path=Path(__file__).with_name("monitoring_policy.json")):
    data = json.loads(Path(path).read_text())
    if set(data["slos"]) != set(REQUIRED):
        raise ValueError("Invalid SLO names")
    objectives = {name: SLO(*row) for name, row in data["slos"].items()}
    for name, obj in objectives.items():
        if (obj.direction != REQUIRED[name] or type(obj.minimum) is not int or obj.minimum < 1
                or type(obj.target) not in (float, int) or not isfinite(obj.target) or obj.target < 0
                or obj.dimension not in {"availability", "performance", "quality", "agents", "financial", "completeness"}
                or (name not in {"p95_ms", "ttft_ms", "average_cost_usd", "evaluation_age_s"} and obj.target > 1)):
            raise ValueError(f"Invalid SLO {name}")
    rules = [AlertRule(*row) for row in data["alerts"]]
    if len({r.name for r in rules}) != len(rules):
        raise ValueError("Duplicate alert rule")
    for r in rules:
        if (not r.name or r.metric not in REQUIRED.keys() | EXTRA
                or r.condition not in {"above", "below", "breach", "exhausted"}
                or r.condition == "breach" and r.metric not in REQUIRED
                or r.condition == "exhausted" and r.metric not in {"completion_rate", "task_success"}
                or r.severity not in {"warning", "critical"} or not isfinite(r.threshold)
                or any(type(v) is not int or v < 0 for v in
                       (r.violation_seconds, r.recovery_seconds, r.cooldown_seconds, r.minimum))
                or r.minimum < 1):
            raise ValueError("Invalid alert rule")
    limit = Decimal(data["budget_usd"])
    if not limit.is_finite() or limit <= 0:
        raise ValueError("Invalid spend limit")
    return objectives, rules, limit


def evaluate(snapshot, objectives):
    results = {}
    for name, obj in objectives.items():
        indicator = snapshot.indicators.get(name)
        if indicator and not indicator.applicable:
            status = "NOT_APPLICABLE"
        elif not indicator or indicator.value is None or indicator.samples < obj.minimum:
            status = "UNKNOWN"
        else:
            value, target = Decimal(str(indicator.value)), Decimal(str(obj.target))
            met = value >= target if obj.direction == "min" else value <= target
            status = "MET" if met else "BREACHED"
        results[name] = dict(status=status, target=obj.target, direction=obj.direction,
                             samples=indicator.samples if indicator else 0,
                             value=indicator.value if indicator else None, dimension=obj.dimension)
    return results
