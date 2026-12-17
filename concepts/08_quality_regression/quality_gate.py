"""Illustrative CI policy. Unknown evidence cannot silently become a pass."""

import json
from math import isfinite
from pathlib import Path

DEFAULT = Path(__file__).with_name("quality_gate_policy.json")
RELATIVE = {"max_cost_increase_pct": "average_cost", "max_p95_increase_pct": "p95_ms",
            "p95_warning_pct": "p95_ms"}
REQUIRED = {"task_success_rate", "max_drop_pp", "coverage", "completion_rate",
            "evidence", "abstention", *RELATIVE}


def validate(policy):
    if not isinstance(policy, dict) or set(policy) != {"version", "minimum_evaluated", "minimum_category_evaluated",
                       "partial_run", "missing_metric", "rules", "critical_categories"}:
        raise ValueError("Invalid policy fields")
    if not isinstance(policy["version"], str) or not policy["version"].strip():
        raise ValueError("Missing policy version")
    for key in ("minimum_evaluated", "minimum_category_evaluated"):
        if type(policy[key]) is not int or policy[key] < 1:
            raise ValueError("Sample sizes must be positive integers")
    for key in ("partial_run", "missing_metric"):
        if policy[key] not in ("FAIL", "INCONCLUSIVE"):
            raise ValueError("Invalid evidence policy")
    if not isinstance(policy["rules"], dict) or set(policy["rules"]) != REQUIRED or not isinstance(policy["critical_categories"], dict):
        raise ValueError("Invalid rule set")
    for group in ("rules", "critical_categories"):
        for key, spec in policy[group].items():
            if not key.strip() or not isinstance(spec, dict) or set(spec) != {"severity", "threshold"} or spec["severity"] not in ("block", "warning"):
                raise ValueError("Invalid rule")
            value = spec["threshold"]
            maximum = 1
            if group == "rules":
                maximum = float("inf") if key in RELATIVE else 100 if key == "max_drop_pp" else 1
            if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= maximum:
                raise ValueError("Invalid threshold")
    return policy


def load_policy(path=DEFAULT):
    return validate(json.loads(Path(path).read_text()))


def decide(analysis, baseline, candidate, policy):
    validate(policy)
    checks = []

    def check(name, old, new, threshold, result, explanation, severity="block"):
        checks.append(dict(name=name, baseline=old, candidate=new, threshold=threshold,
                           result=result, explanation=explanation, severity=severity))

    def insufficient(name, old, new, threshold, why, handling="INCONCLUSIVE", severity="block"):
        check(name, old, new, threshold, "missing" if handling == "INCONCLUSIVE" else "fail",
              why, severity)
        checks[-1]["insufficient"] = True

    def threshold(name, delta, spec, observed, maximum=False):
        limit, severity = spec["threshold"], spec["severity"]
        args = name, delta["baseline"], delta["candidate"], limit
        if observed is None:
            insufficient(*args, "Required value or denominator unavailable",
                         policy["missing_metric"], severity)
            return
        passed = observed <= limit if maximum else observed >= limit
        check(*args, "pass" if passed else "fail",
              f"Observed {observed:.6g}, required {'<=' if maximum else '>='} {limit}", severity)

    a, b = baseline["metrics"], candidate["metrics"]
    minimum = policy["minimum_evaluated"]
    if not analysis["comparable"]:
        insufficient("comparability", None, None, "compatible", ", ".join(analysis["reasons"]))
    elif candidate["status"] != "completed" or analysis["missing_records"]:
        insufficient("run_integrity", baseline["status"], candidate["status"], "complete records",
                     "Incomplete run or absent example records", policy["partial_run"])
    elif min(a["evaluated"], b["evaluated"]) < minimum:
        insufficient("sample_size", a["evaluated"], b["evaluated"], minimum,
                     "Insufficient evaluated examples")
    else:
        check("sample_size", a["evaluated"], b["evaluated"], minimum, "pass", "Enough evaluated cases")
        for key, spec in policy["rules"].items():
            if key in ("evidence", "abstention") and all(
                m.get(key, {}).get("applicable") == 0 for m in (a, b)
            ):
                continue
            if key in RELATIVE:
                delta = analysis["metrics"][RELATIVE[key]]
                threshold(key, delta, spec, delta["relative_pct"], True)
            elif key == "max_drop_pp":
                delta = analysis["metrics"]["task_success_rate"]
                pp = delta["change_pp"]
                threshold(key, delta, spec, -pp if pp is not None else None, True)
            else:
                delta = analysis["metrics"][key]
                threshold(key, delta, spec, delta["candidate"])
        for name, spec in policy["critical_categories"].items():
            group = analysis["categories"].get(name, {})
            old, new = group.get("baseline_evaluated"), group.get("candidate_evaluated")
            required = policy["minimum_category_evaluated"]
            if old is None or new is None or min(old, new) < required:
                insufficient(f"category.{name}.sample_size", old, new, required,
                             "Insufficient evaluated category samples", severity=spec["severity"])
            else:
                threshold(f"category.{name}", group, spec, group["candidate"])

    blocks = [c for c in checks if c["severity"] == "block" and c["result"] == "fail"]
    warnings = [c for c in checks if c["severity"] == "warning" and c["result"] != "pass"]
    missing = [c for c in checks if c.get("insufficient")]
    decision = "FAIL" if blocks else "INCONCLUSIVE" if any(
        c["severity"] == "block" for c in missing) else "PASS"
    return dict(checks=checks, blocking_violations=blocks, warnings=warnings, missing_evidence=missing,
                decision=decision, deployment_eligible=decision == "PASS")
