"""Adapters receive the task and prompt, never the reference output."""

import json
from dataclasses import dataclass
from importlib import import_module
from time import perf_counter
from typing import Protocol

tokens = import_module("concepts.02_token_monitoring.token_usage")
MODELS = ("mock-small", "mock-medium", "mock-large")


@dataclass(frozen=True)
class Outcome:
    response: str | None
    usage: tokens.TokenUsage
    duration_ms: float
    status: str = "success"


class Adapter(Protocol):
    def execute(self, model, example_id, messages, generation) -> Outcome: ...


# Fixed synthetic predictions. Changing a golden label cannot change these responses.
FIXTURES = {
    "t01": {"label": "network"}, "t02": {"service": "Juniper", "region": "west-2"},
    "t03": {"conclusion": "disk_full", "evidence": ["E1"]},
    "t04": {"service": "Maple", "replicas": 4}, "t05": {"evidence": ["E3", "E2"]},
    "t06": {"abstain": True}, "t07": {"label": "identity"},
    "t08": {"ticket": "INC-208", "priority": "P2"},
    "t09": {"conclusion": "expired_cert", "evidence": ["E2"]},
    "t10": {"enabled": False, "timeout_ms": 750}, "t11": {"evidence": ["E1"]},
    "t12": {"abstain": True}, "t13": {"label": "storage"},
    "t14": {"source": "zone-a", "destination": "zone-c"},
    "t15": {"conclusion": "worker_loss", "evidence": ["E2", "E3"]},
    "t16": {"code": 503, "retryable": True}, "t17": {"evidence": ["E1", "E3"]},
    "t18": {"abstain": True},
}
ERRORS = {
    "mock-small": {"t03": {"conclusion": "cpu_busy", "evidence": ["E2"]},
                   "t05": {"evidence": ["E2"]}, "t10": {"enabled": 0, "timeout_ms": 750},
                   "t18": {"abstain": False}},
    "mock-medium": {"t15": {"conclusion": "worker_loss", "evidence": ["E2"]}},
    "mock-large": {},
}


class MockAdapter:
    def execute(self, model, example_id, messages, generation):
        index = MODELS.index(model)
        number = int(example_id[1:])
        status = "failed" if index == 0 and number == 14 else "success"
        missing = (index, number) in {(0, 12), (1, 17)}
        prediction = ERRORS[model].get(example_id, FIXTURES[example_id])
        text = None if missing or status == "failed" else json.dumps(prediction)
        usage = tokens.TokenUsage("provider_reported", 100 + number + index * 10,
                                  4 if text is None else 12 + index * 6 + number % 5, 0)
        return Outcome(text, usage, (80, 160, 320)[index] + number * 4, status)


class LiveAdapter:
    def __init__(self, settings, max_calls):
        if settings.execution_mode != "live" or not (settings.api_key or "").strip() or max_calls < 1:
            raise ValueError("Live mode requires credentials and a positive call limit")
        from openai import OpenAI
        self.client = OpenAI(api_key=settings.api_key, max_retries=0, timeout=30)
        self.remaining = max_calls

    def execute(self, model, example_id, messages, generation):
        if self.remaining <= 0:
            raise ValueError("Call limit exhausted")
        self.remaining -= 1
        start = perf_counter()
        usage = tokens.TokenUsage("unknown")
        try:
            result = self.client.chat.completions.create(
                model=model, temperature=generation.temperature,
                max_completion_tokens=generation.max_output_tokens,
                messages=[{"role": "system", "content": messages[0]},
                          {"role": "user", "content": messages[1]}],
                response_format={"type": "json_object"},
            )
            elapsed = (perf_counter() - start) * 1000
            if result.usage:
                cached = getattr(result.usage.prompt_tokens_details, "cached_tokens", None)
                usage = tokens.TokenUsage("provider_reported", result.usage.prompt_tokens,
                                          result.usage.completion_tokens, cached)
            text = result.choices[0].message.content if result.choices else None
            return Outcome(text, usage, elapsed)
        except Exception:
            # Provider errors may contain sensitive request or credential fragments.
            return Outcome(None, usage, (perf_counter() - start) * 1000, "failed")
