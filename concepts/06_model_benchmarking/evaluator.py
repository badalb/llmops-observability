"""Golden labels are read only by validation and scoring."""

import json
from pathlib import Path

DATASET = Path(__file__).with_name("datasets") / "golden_dataset_v1.json"
RULES = {
    "classification": "exact_label", "extraction": "required_fields",
    "reasoning": "conclusion_and_evidence", "structured": "strict_object",
    "evidence": "exact_evidence", "abstention": "explicit_abstention",
}


def matches(rule, actual, expected):
    if not isinstance(actual, dict):
        return False
    if rule != "required_fields" and actual.keys() != expected.keys():
        return False
    for key, value in expected.items():
        got = actual.get(key)
        if type(got) is not type(value):
            return False
        if key == "evidence":
            if not all(isinstance(item, str) for item in got) or sorted(got) != sorted(value):
                return False
        elif got != value:
            return False
    return True


def load_dataset(path=DATASET):
    data = json.loads(path.read_text())
    if not isinstance(data.get("version"), str) or not data["version"] or not data.get("examples"):
        raise ValueError("Missing dataset version or examples")
    ids = set()
    for case in data["examples"]:
        category = case.get("category")
        expected = case.get("expected")
        if (not all(isinstance(case.get(k), str) and case[k].strip() for k in ("id", "input"))
                or case["id"] in ids or category not in RULES
                or case.get("criteria") != RULES[category]
                or case.get("difficulty") not in {"easy", "medium", "hard"}
                or not isinstance(expected, dict) or not expected):
            raise ValueError("Invalid or duplicate benchmark example")
        ids.add(case["id"])
        if category in ("reasoning", "evidence"):
            evidence = expected.get("evidence")
            if not isinstance(evidence, list) or not evidence or not all(
                isinstance(e, str) and e and e in case["input"] for e in evidence
            ):
                raise ValueError("Invalid evidence IDs")
        if category == "reasoning" and not expected.get("conclusion"):
            raise ValueError("Missing conclusion")
        if category == "classification" and not isinstance(expected.get("label"), str):
            raise ValueError("Missing label")
        if category == "abstention" and expected.get("abstain") is not True:
            raise ValueError("Invalid abstention")
    return data


def evaluate(case, response, status="success"):
    if status != "success":
        reason = "execution failed"
    elif not response or not response.strip():
        reason = "missing response"
    else:
        try:
            actual = json.loads(response)
        except (ValueError, RecursionError):
            reason = "invalid JSON"
        else:
            reason = "pass" if matches(case["criteria"], actual, case["expected"]) else (
                "failed " + case["criteria"])
    return {"category": case["category"], "passed": reason == "pass",
            "score": int(reason == "pass"), "reason": reason}
