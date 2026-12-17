"""Explicit, append-only local approvals kept outside the run file namespace."""

import hashlib
import json
import re
from datetime import UTC, datetime
from importlib import import_module

EvaluationStore = import_module("concepts.07_continuous_evaluation.evaluation_store").EvaluationStore


def index_examples(run):
    planned = run["example_ids"]
    rows = run["examples"]
    index = {row["example_id"]: row for row in rows}
    if len(index) != len(rows) or len(set(planned)) != len(planned):
        raise ValueError("Duplicate example ID")
    if not planned or set(index) - set(planned) or run["metrics"]["expected"] != len(planned):
        raise ValueError("Invalid example population")
    m = run["metrics"]
    if not (0 <= m["successful_tasks"] <= m["evaluated"] <= m["attempted"] <= len(planned)):
        raise ValueError("Invalid sample counts")
    if run["status"] == "completed" and m["attempted"] != len(planned):
        raise ValueError("Incorrect completed status")
    for row in rows:
        if row["status"] not in ("success", "failed", "missing", "unattempted"):
            raise ValueError("Invalid example status")
        if row["status"] == "success" and type(row["evaluation"]["passed"]) is not bool:
            raise ValueError("Missing binary result")
    if len(index) == len(planned):
        if (sum(r["status"] == "success" for r in rows) != m["evaluated"]
                or sum(r["status"] == "failed" for r in rows) != m["execution_failures"]
                or sum(r["status"] != "unattempted" for r in rows) != m["attempted"]
                or sum(r["status"] == "success" and r["evaluation"]["passed"] for r in rows)
                != m["successful_tasks"]):
            raise ValueError("Inconsistent example counts")
    return index


def validate_baseline(run):
    rows = index_examples(run)
    metrics = run["metrics"]
    config = run["config"]
    if (run["status"] != "completed" or len(rows) != metrics["expected"]
            or metrics["attempted"] != len(rows) or not metrics["evaluated"]
            or any(r["status"] not in {"success", "failed", "missing"} for r in rows.values())
            or not all(config.get(k) for k in ("model", "prompt_version", "application_version",
                                               "dataset_version", "dataset_sha256", "evaluator_version"))
            or not re.fullmatch(r"[a-f0-9]{64}", config["dataset_sha256"])
            or metrics.get("task_success_rate") != metrics["successful_tasks"] / len(rows)):
        raise ValueError("Invalid or incomplete baseline")


def digest(run):
    return hashlib.sha256(json.dumps(run, sort_keys=True, allow_nan=False).encode()).hexdigest()


class BaselineManager:
    def __init__(self, store):
        self.store = store
        self.directory = store.directory / "approvals"

    def history(self):
        return [json.loads(p.read_text()) for p in sorted(self.directory.glob("*.json"))]

    def approve(self, run_id, reason):
        run = self.store.load(run_id)
        validate_baseline(run)
        if run["run_id"] != run_id or not reason.strip():
            raise ValueError("Approval requires matching identity and a reason")
        self.directory.mkdir(exist_ok=True)
        history = self.history()
        event = {"run_id": run_id, "approved_at": datetime.now(UTC).isoformat(),
                 "reason": reason, "config": run["config"], "run_sha256": digest(run)}
        with (self.directory / f"{len(history)+1:08}.json").open("x") as file:
            json.dump(event, file, indent=2)
        return event

    def approved(self, run_id=None):
        history = self.history()
        if run_id is not None:
            history = [e for e in history if e["run_id"] == run_id]
        if not history:
            raise ValueError("No approved baseline")
        event = history[-1]
        run = self.store.load(event["run_id"])
        validate_baseline(run)
        if run["run_id"] != event["run_id"] or digest(run) != event["run_sha256"]:
            raise ValueError("Baseline identity changed")
        return run
