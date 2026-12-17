"""Policy constraints and a separate three-objective Pareto comparison."""

from dataclasses import dataclass
from decimal import Decimal
from math import isfinite


@dataclass(frozen=True)
class Constraints:
    min_success: float = 0.85
    max_p95_ms: float = 300
    max_average_usd: Decimal = Decimal("0.001")
    min_completion: float = 0.90


def comparable(row):
    return row.get("cost_complete") and all(
        row.get(k) is not None and isfinite(row[k])
        for k in ("success_rate", "average_cost_usd", "p95_ms", "completion_rate")
    )


def select(models, limits=Constraints()):
    eligible = [
        name for name, row in models.items()
        if comparable(row) and row["success_rate"] >= limits.min_success
        and row["completion_rate"] >= limits.min_completion
        and row["p95_ms"] <= limits.max_p95_ms
        and row["average_cost_usd"] <= limits.max_average_usd
    ]
    return min(eligible, key=lambda name: (models[name]["average_cost_usd"], name), default=None)


def frontier(models):
    points = {name: (-row["success_rate"], row["average_cost_usd"], row["p95_ms"])
              for name, row in models.items() if comparable(row)}

    def dominates(a, b):
        return a != b and all(x <= y for x, y in zip(a, b))

    return sorted(name for name, point in points.items()
                  if not any(dominates(other, point) for other in points.values()))
