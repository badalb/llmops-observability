"""Illustrative rates per million tokens, effective from the specified instant."""

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class Price:
    provider: str
    model: str
    currency: str
    input_per_million: Decimal
    cached_per_million: Decimal
    output_per_million: Decimal
    version: str
    effective: datetime

    def __post_init__(self):
        for rate in (self.input_per_million, self.cached_per_million, self.output_per_million):
            if not isinstance(rate, Decimal) or not rate.is_finite() or rate < 0:
                raise ValueError("Rates must be finite non-negative Decimals")
        if self.effective.utcoffset() is None:
            raise ValueError("Effective time requires a timezone")
        if not all(s.strip() for s in (self.provider, self.model, self.version, self.currency)):
            raise ValueError("Missing pricing metadata")


class Registry:
    def __init__(self, prices: list[Price]):
        self.prices = tuple(prices)
        for key in ("effective", "version"):
            keys = {(p.provider, p.model, getattr(p, key)) for p in prices}
            if len(keys) != len(prices):
                raise ValueError(f"Ambiguous pricing {key}")

    def resolve(self, provider: str, model: str, timestamp: datetime) -> Price | None:
        if timestamp.utcoffset() is None:
            raise ValueError("Usage time requires a timezone")
        eligible = (p for p in self.prices if p.provider == provider and p.model == model
                    and p.effective <= timestamp)
        return max(eligible, key=lambda p: p.effective, default=None)


def load_registry(path: Path = Path(__file__).with_name("pricing_catalog.json")) -> Registry:
    rows = json.loads(path.read_text(), parse_float=Decimal)["prices"]
    for row in rows:
        row["effective"] = datetime.fromisoformat(row["effective"])
        for field in ("input_per_million", "cached_per_million", "output_per_million"):
            row[field] = Decimal(row[field])
    return Registry([Price(**row) for row in rows])
