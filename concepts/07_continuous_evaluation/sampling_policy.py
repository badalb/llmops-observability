"""Decisions use synthetic identifiers and categories only."""

from hashlib import sha256
from math import isfinite


class SamplingPolicy:
    def __init__(self, percentage, overrides=None, high_risk=(), risk_percentage=100):
        self.overrides = dict(overrides or {})
        for rate in (percentage, risk_percentage, *self.overrides.values()):
            if type(rate) not in (int, float) or not isfinite(rate) or not 0 <= rate <= 100:
                raise ValueError("Sampling rates must be percentages")
        self.default = percentage
        self.high_risk = frozenset(high_risk)
        self.risk_percentage = risk_percentage

    def rate(self, category):
        rate = self.overrides.get(category, self.default)
        return max(rate, self.risk_percentage) if category in self.high_risk else rate

    def selected(self, request_id, category):
        bucket = int.from_bytes(sha256(request_id.encode()).digest()[:4], "big")
        return bucket * 100 < self.rate(category) * 2**32

    def simulate(self, categories, per_category=2000):
        if not categories or per_category < 1:
            raise ValueError("Expected a nonempty population")
        groups = {}
        for category in categories:
            count = sum(self.selected(f"fictional-{category}-{i}", category)
                        for i in range(per_category))
            groups[category] = dict(total=per_category, selected=count,
                                    configured_pct=self.rate(category),
                                    actual_pct=100 * count / per_category)
        selected = sum(g["selected"] for g in groups.values())
        total = len(groups) * per_category
        return dict(total=total, selected=selected, actual_pct=100 * selected / total,
                    by_category=groups)
