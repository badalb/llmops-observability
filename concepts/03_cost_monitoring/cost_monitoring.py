"""Price immutable usage events and report monetary subtotals per currency."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from importlib import import_module
from typing import Literal

from .pricing import Registry

# Numbered concept directories require dynamic imports.
tokens = import_module("concepts.02_token_monitoring.token_usage")
UsageEvent = tokens.UsageEvent
ZERO = Decimal("0")
MILLION = Decimal("1000000")


@dataclass(frozen=True)
class CostRecord:
    event: UsageEvent
    provider: str
    pricing_version: str | None
    currency: str | None
    status: Literal["calculated", "estimated", "unknown", "unpriced"]
    input_cost: Decimal | None = None
    cached_input_cost: Decimal | None = None
    output_cost: Decimal | None = None
    total_cost: Decimal | None = None
    cache_savings: Decimal | None = None


def calculate(event: UsageEvent, provider: str, registry: Registry) -> CostRecord:
    price = registry.resolve(provider, event.model, event.timestamp)
    usage = event.usage
    if usage.usage_source == "unknown":
        return CostRecord(event, provider, price.version if price else None,
                          price.currency if price else None, "unknown")
    if price is None:
        return CostRecord(event, provider, None, None, "unpriced")

    cached = usage.cached_input_tokens or 0
    regular = (usage.input_tokens - cached) * price.input_per_million / MILLION
    discounted = cached * price.cached_per_million / MILLION
    output = usage.output_tokens * price.output_per_million / MILLION
    savings = cached * (price.input_per_million - price.cached_per_million) / MILLION
    estimated = usage.usage_source == "estimated" or usage.cached_input_tokens is None
    return CostRecord(event, provider, price.version, price.currency,
                      "estimated" if estimated else "calculated",
                      regular, discounted, output, regular + discounted + output, savings)


def summarize(records: list[CostRecord]) -> dict:
    currencies = defaultdict(list)
    for record in records:
        if record.total_cost is not None:
            currencies[record.currency].append(record)
    amounts = {}
    for currency, rows in currencies.items():
        total = sum(r.total_cost for r in rows)
        estimated = sum((r.total_cost for r in rows if r.status == "estimated"), ZERO)
        amounts[currency] = {
            "calculated": total - estimated,
            "estimated": estimated,
            "known_total": total,
            "average": total / len(rows),
            "input_including_cached": sum(r.input_cost + r.cached_input_cost for r in rows),
            "output": sum(r.output_cost for r in rows),
            "cache_savings": sum(r.cache_savings for r in rows),
        }
    return {
        "amounts": amounts,
        "unknown": sum(r.status == "unknown" for r in records),
        "unpriced": sum(r.status == "unpriced" for r in records),
    }


class Ledger:
    def __init__(self, registry: Registry):
        self.registry = registry
        self.usage = tokens.UsageCollector()
        self.records: dict[str, CostRecord] = {}

    def record(self, event: UsageEvent, provider: str) -> CostRecord:
        if event.event_id not in self.records:
            self.records[event.event_id] = calculate(event, provider, self.registry)
        self.usage.record(event)
        return self.records[event.event_id]

    def report(self) -> dict:
        rows = list(self.records.values())
        report = {"overall": summarize(rows), "duplicate_deliveries": self.usage.duplicates}
        for field in ("request_id", "tenant_id", "model", "operation", "pricing_version"):
            groups = defaultdict(list)
            for row in rows:
                key = row.pricing_version if field == "pricing_version" else getattr(row.event, field)
                groups[key or "unresolved"].append(row)
            report["by_" + field] = {key: summarize(group) for key, group in groups.items()}
        return report


def budget(summary: dict, currency: str, limit: Decimal,
           warning: Decimal = Decimal("0.8"), reached: Decimal = Decimal("1")) -> dict:
    """Evaluate a single tenant's calculated and combined exposure independently."""
    if limit <= 0 or not ZERO < warning < reached:
        raise ValueError("Invalid budget or thresholds")

    def level(amount):
        if amount >= limit * reached:
            return "reached_or_exceeded"
        return "warning" if amount >= limit * warning else "below_warning"

    amounts = summary["amounts"]
    current = amounts.get(currency)
    incomplete = bool(summary["unknown"] or summary["unpriced"] or amounts.keys() - {currency})
    result = {"currency": currency, "limit": limit, "incomplete": incomplete}
    if not current:
        return {**result, "status": "no_known_cost"}
    return {
        **result,
        "calculated_percent": current["calculated"] * 100 / limit,
        "estimated_percent": current["estimated"] * 100 / limit,
        "status": level(current["calculated"]),
        "including_estimates": level(current["known_total"]),
    }
