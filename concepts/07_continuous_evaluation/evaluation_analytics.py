"""Compare only complete runs with matching methodology and case populations."""

from decimal import Decimal

METHOD = ("dataset_version", "dataset_sha256", "evaluator_version", "execution_mode")
APPLICATION = ("model", "prompt_version", "application_version", "generation", "retrieval_id")
TREND = ("task_success_rate", "coverage", "quality_pass_rate", "known_cost_usd",
         "average_ms", "p50_ms", "p95_ms", "p99_ms")


def compare(before, after):
    if not before or not after:
        return {"comparable": False, "reason": "missing run"}
    a, b = before["config"], after["config"]
    changes = [key for key in APPLICATION if a[key] != b[key]]
    reasons = [key for key in METHOD if a[key] != b[key]]
    if before["example_ids"] != after["example_ids"]:
        reasons.append("example_ids")
    if any(r["status"] != "completed" for r in (before, after)):
        reasons.append("incomplete run")
    result = dict(comparable=not reasons, exclusions=reasons, application_changes=changes)
    if reasons:
        return result
    left, right = before["metrics"], after["metrics"]
    deltas = {}
    for key in TREND:
        if left[key] is None or right[key] is None:
            deltas[key] = None
        elif key == "known_cost_usd":
            deltas[key] = (str(Decimal(right[key]) - Decimal(left[key]))
                           if left["cost_complete"] and right["cost_complete"] else None)
        else:
            deltas[key] = round(right[key] - left[key], 8)
    return {**result, "delta": deltas}


def trends(runs):
    return [{"run_id": r["run_id"], "started_at": r["started_at"], "status": r["status"],
             "config": r["config"], "metrics": r["metrics"], "categories": r["categories"]}
            for r in sorted(runs, key=lambda r: (r["started_at"], r["run_id"]))]
