from decimal import Decimal

from .monitoring_models import ErrorBudget, SLI, SLO


def calculate(indicator: SLI, objective: SLO):
    target = Decimal(str(objective.target))
    if objective.direction != "min" or not 0 <= target <= 1:
        raise ValueError("Requires a success fraction target")
    n, good = indicator.samples, indicator.good
    if n < 0 or good is not None and not 0 <= good <= n:
        raise ValueError("Invalid population")
    if not indicator.applicable or not n or n < objective.minimum or good is None or indicator.value is None:
        return ErrorBudget(objective.target, n, good, None, None, None, None, None, None, None, "UNKNOWN")
    failed = n - good
    allowed_rate = 1 - target
    permitted = int(allowed_rate * n)
    remaining = permitted - failed
    burn = float(Decimal(failed) / n / allowed_rate) if allowed_rate else None
    status = "EXCEEDED" if remaining < 0 else "EXHAUSTED" if remaining == 0 and failed else "AVAILABLE"
    return ErrorBudget(objective.target, n, good, failed, permitted, failed, remaining,
                       100 * failed / permitted if permitted else None, failed / n, burn, status)
