"""Shared settings. Reading configuration never creates an LLM client."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values


@dataclass(frozen=True)
class Settings:
    execution_mode: str
    model: str
    api_key: str | None = field(repr=False)


def load_settings(env_file: Path = Path(__file__).resolve().parents[1] / ".env") -> Settings:
    values = {**dotenv_values(env_file), **os.environ}
    mode = values.get("LLM_EXECUTION_MODE") or "mock"
    if mode not in {"mock", "live"}:
        raise ValueError("LLM_EXECUTION_MODE must be mock or live")

    key = values.get("OPENAI_API_KEY") if mode == "live" else None
    if mode == "live" and not (key or "").strip():
        raise ValueError("Live mode requires OPENAI_API_KEY")

    return Settings(mode, values.get("OPENAI_MODEL") or "gpt-4o-mini", key)
