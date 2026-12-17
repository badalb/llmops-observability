"""In-memory alert lifecycle. Emissions are simulated and never leave the process."""

from dataclasses import asdict
from hashlib import sha256

from .monitoring_models import Alert, State


class AlertEngine:
    def __init__(self, rules):
        self.rules = rules
        self.instances = {}
        self.last = {}

    def update(self, snapshot, slos, budgets):
        now = snapshot.window.end
        output = []
        for rule in self.rules:
            key = "|".join((snapshot.application, snapshot.environment, snapshot.source, rule.name))
            fingerprint = sha256(key.encode()).hexdigest()
            alert = self.instances.setdefault(fingerprint, Alert(fingerprint, rule.name, rule.severity))
            if fingerprint in self.last and now < self.last[fingerprint]:
                raise ValueError("Out-of-order monitoring window")
            if self.last.get(fingerprint) == now:
                continue
            self.last[fingerprint] = now
            sli = snapshot.indicators[rule.metric]
            bad = None
            if (sli.applicable and sli.value is not None and sli.samples >= rule.minimum
                    and (snapshot.complete or rule.metric in ("telemetry", "security"))):
                if rule.condition == "breach":
                    status = slos[rule.metric]["status"]
                    if status in ("MET", "BREACHED"):
                        bad = status == "BREACHED"
                elif rule.condition == "exhausted":
                    status = budgets[rule.metric].status
                    if status != "UNKNOWN":
                        bad = status in ("EXCEEDED", "EXHAUSTED")
                else:
                    bad = sli.value > rule.threshold if rule.condition == "above" else sli.value < rule.threshold
            if not snapshot.complete and rule.metric == "security" and not bad:
                bad = None
            previous = alert.state
            if bad is None:
                # A gap cannot confirm sustained failure or recovery.
                if previous == State.PENDING:
                    alert.state = State.NORMAL
                elif previous == State.RECOVERING:
                    alert.state = State.FIRING
            elif bad:
                if previous in (State.NORMAL, State.RESOLVED):
                    alert.state, alert.since = State.PENDING, now
                if previous == State.RECOVERING or (alert.state == State.PENDING and
                        (now - alert.since).total_seconds() >= rule.violation_seconds):
                    alert.state = State.FIRING
            elif previous in (State.FIRING, State.RECOVERING):
                if previous == State.FIRING:
                    alert.state, alert.since = State.RECOVERING, now
                if (now - alert.since).total_seconds() >= rule.recovery_seconds:
                    alert.state = State.RESOLVED
            else:
                alert.state = State.NORMAL
            notify = (alert.state == State.FIRING and previous in (State.NORMAL, State.PENDING, State.RESOLVED)
                      and (alert.last_notification is None or
                           (now - alert.last_notification).total_seconds() >= rule.cooldown_seconds))
            if notify:
                alert.last_notification = now
            if previous != alert.state:
                alert.since = now
            if alert.state != State.NORMAL or previous == State.PENDING:
                output.append({**asdict(alert), "previous": previous, "would_notify": notify,
                               "evidence_missing": bad is None})
        return output
