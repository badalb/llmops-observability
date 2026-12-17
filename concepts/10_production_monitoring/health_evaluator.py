from .monitoring_models import Health


def classify(snapshot, slos):
    dimensions = {}
    for dimension in ("availability", "performance", "quality", "financial", "agents", "completeness"):
        states = {s["status"] for s in slos.values() if s["dimension"] == dimension}
        if "BREACHED" in states:
            dimensions[dimension] = Health.CRITICAL if dimension == "availability" else Health.DEGRADED
        elif "UNKNOWN" in states or dimension == "completeness" and not snapshot.complete:
            dimensions[dimension] = Health.UNKNOWN
        elif "MET" in states:
            dimensions[dimension] = Health.HEALTHY
    signals = snapshot.indicators["security"].value
    dimensions["security"] = (Health.UNKNOWN if signals is None else
                              Health.CRITICAL if signals else Health.HEALTHY)
    if (snapshot.financial["utilization"] or 0) > 1:
        dimensions["financial"] = Health.DEGRADED
    precedence = [Health.CRITICAL, Health.UNKNOWN, Health.DEGRADED, Health.HEALTHY]
    return next(s for s in precedence if s in dimensions.values()), dimensions
