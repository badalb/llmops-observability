import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

from .quality_gate import decide
from .regression_analyzer import analyze


def report(baseline, candidate, policy, tracer):
    with tracer.start_as_current_span("quality_gate", record_exception=False,
                                      set_status_on_exception=False) as span:
        analysis = analyze(baseline, candidate)
        gate = decide(analysis, baseline, candidate, policy)
        regressions = [p for p in analysis["examples"] if p["outcome"] == "regression"]
        improvements = [p for p in analysis["examples"] if p["outcome"] == "improvement"]
        span.set_attributes({
            "app.gate.baseline_id": baseline["run_id"], "app.gate.candidate_id": candidate["run_id"],
            "app.gate.policy": policy["version"], "app.dataset.version": candidate["config"]["dataset_version"],
            "app.gate.comparable": analysis["comparable"], "app.gate.decision": gate["decision"],
            "app.gate.blocks": len(gate["blocking_violations"]), "app.gate.warnings": len(gate["warnings"]),
            "app.gate.regressions": len(regressions), "app.gate.eligible": gate["deployment_eligible"],
        })
        result = dict(report_id=str(uuid4()), created_at=datetime.now(UTC).isoformat(),
                      baseline_id=baseline["run_id"], candidate_id=candidate["run_id"],
                      policy_version=policy["version"],
                      baseline_config=baseline["config"], candidate_config=candidate["config"],
                      sample_counts={side: {key: run["metrics"][key] for key in ("expected", "attempted", "evaluated")}
                                     for side, run in (("baseline", baseline), ("candidate", candidate))},
                      baseline_status=baseline["status"], candidate_status=candidate["status"],
                      policy_sha256=hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest(),
                      analysis=analysis, regressions=regressions, improvements=improvements, **gate)
        return json.loads(json.dumps(result, default=str, allow_nan=False))


def summary(result):
    details = [f"{c['name']} ({c['explanation']})" for c in result["checks"] if c["result"] != "pass"]
    return (f"{result['decision']} baseline={result['baseline_id']} candidate={result['candidate_id']} "
            f"eligible={result['deployment_eligible']} " + " | ".join(details))
