"""Configuration proximity is investigation context, never proof of cause."""

from datetime import timedelta

from .monitoring_models import Correlation

SIGNALS = {
    "prompt_version": ("task_success", "Replay matched tasks against both prompt revisions."),
    "model": ("average_cost_usd", "Compare model rates and token mix for the same workload."),
    "application_version": ("p95_ms", "Inspect stage spans across the deployment boundary."),
    "retrieval": ("evidence", "Check index freshness and retrieved evidence coverage."),
    "provider": ("completion_rate", "Compare timeouts with the simulated provider incident."),
}


def correlate(snapshot, slos, changes, horizon=timedelta(minutes=5)):
    matches = []
    for event in changes:
        if (event.application, event.environment) != (snapshot.application, snapshot.environment):
            continue
        if not snapshot.window.end - horizon <= event.timestamp < snapshot.window.end:
            continue
        if event.workload not in snapshot.metadata["workload"] or event.kind not in SIGNALS:
            continue
        if event.kind != "provider" and event.current not in snapshot.metadata[event.kind]:
            continue
        metric, question = SIGNALS[event.kind]
        item = slos[metric]
        if item["status"] == "BREACHED":
            observation = f"{metric}={item['value']} versus {item['direction']} target {item['target']}"
            matches.append(Correlation(event, observation, question))
    return matches
