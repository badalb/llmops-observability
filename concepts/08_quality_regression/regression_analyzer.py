"""Paired changes over Phase 7 observations. No inference or policy decisions."""

from decimal import Decimal
from importlib import import_module
from math import isfinite

from .baseline_manager import index_examples, validate_baseline

history = import_module("concepts.07_continuous_evaluation.evaluation_analytics")
LEGACY = {"scoring": "binary-v1", "metrics": "phase7-v1", "latency_source": "synthetic",
          "latency_unit": "ms", "currency": "USD", "rate_unit": "fraction"}
RATES = ("task_success_rate", "quality_pass_rate", "coverage", "completion_rate")
LOWER = {"average_cost", "cost_per_success", "p95_ms", "execution_failure_rate"}


def values(metrics):
    result = {key: metrics.get(key) for key in (*RATES, "p95_ms")}
    for key in ("schema", "evidence", "abstention"):
        result[key] = metrics.get(key, {}).get("rate")
    attempted = metrics["attempted"]
    result["execution_failure_rate"] = metrics["execution_failures"] / attempted if attempted else None
    known = metrics.get("known_cost_usd") if metrics.get("cost_complete") else None
    for key, count in (("average_cost", attempted), ("cost_per_success", metrics["successful_tasks"])):
        result[key] = Decimal(known) / count if known is not None and count else None
    return result


def change(before, after, *, lower=False, rate=True):
    for value in (before, after):
        if value is not None and (isinstance(value, bool) or not isfinite(value)
                                  or value < 0 or (rate and value > 1)):
            raise ValueError("Invalid metric")
    valid = before is not None and after is not None
    delta = after - before if valid else None
    direction = "unknown"
    if valid:
        direction = "unchanged" if delta == 0 else "improved" if (delta < 0) == lower else "deteriorated"
    return {"baseline": before, "candidate": after, "absolute_change": delta,
            "change_pp": round(delta * 100, 10) if valid and rate else None,
            "relative_pct": float(delta * 100 / before) if valid and before else None,
            "direction": direction}


def pair(left, right):
    if left is None or right is None:
        return "missing_baseline" if left is None else "missing_candidate"
    if "failed" in (left["status"], right["status"]):
        return "execution_failure"
    if left["status"] != "success" and right["status"] != "success":
        return "non_comparable"
    if left["status"] != "success":
        return "missing_baseline"
    if right["status"] != "success":
        return "missing_candidate"
    a, b = left["evaluation"]["passed"], right["evaluation"]["passed"]
    if a == b:
        return "stable_pass" if a else "stable_fail"
    return "regression" if a else "improvement"


def analyze(baseline, candidate):
    validate_baseline(baseline)
    a, b = baseline["config"], candidate["config"]
    left, right = index_examples(baseline), index_examples(candidate)
    reasons = [k for k in history.METHOD if a[k] != b[k]]
    for run in (baseline, candidate):
        method = run.get("methodology", LEGACY)
        reasons.extend(k for k, expected in LEGACY.items() if method.get(k) != expected)
        if run["config"]["execution_mode"] != "mock":
            reasons.append("execution_mode")
    if set(baseline["example_ids"]) != set(candidate["example_ids"]):
        reasons.append("example_ids")
    result = {"comparable": not reasons, "reasons": sorted(set(reasons)),
              "application_changes": [k for k in history.APPLICATION if a[k] != b[k]],
              "baseline_methodology": baseline.get("methodology", LEGACY),
              "candidate_methodology": candidate.get("methodology", LEGACY),
              "metrics": {}, "categories": {}, "examples": [], "missing_records": []}
    if reasons:
        return result

    first, second = values(baseline["metrics"]), values(candidate["metrics"])
    for key, value in first.items():
        result["metrics"][key] = change(value, second[key], lower=key in LOWER,
                                        rate=key not in ("average_cost", "cost_per_success", "p95_ms"))
    for name in sorted(baseline["categories"].keys() | candidate["categories"].keys()):
        x, y = (run["categories"].get(name, {}) for run in (baseline, candidate))
        result["categories"][name] = {
            **change(x.get("task_success_rate"), y.get("task_success_rate")),
            "baseline_n": x.get("expected"), "candidate_n": y.get("expected"),
            "baseline_evaluated": x.get("evaluated"), "candidate_evaluated": y.get("evaluated"),
        }
    for key in baseline["example_ids"]:
        if key not in right:
            result["missing_records"].append(key)
        outcome = pair(left.get(key), right.get(key))
        evaluation = (right.get(key) or {}).get("evaluation") or {}
        reason = evaluation.get("reason", "no result")
        if reason not in {"pass", "execution failed", "missing response", "invalid JSON", "no result",
                          "failed exact_label", "failed required_fields", "failed conclusion_and_evidence",
                          "failed strict_object", "failed exact_evidence", "failed explicit_abstention"}:
            reason = "unrecognized evaluation reason"
        result["examples"].append({"id": key, "outcome": outcome, "reason": reason,
                                   "baseline_status": left[key]["status"],
                                   "candidate_status": right.get(key, {}).get("status")})
    return result
