"""Process-local aliases and deterministic cohort selection."""

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256

from .prompt_registry import Prompt, Registry


@dataclass(frozen=True)
class Deployment:
    name: str
    environment: str
    previous_version: str | None
    new_version: str
    timestamp: datetime
    reason: str


class DeploymentManager:
    def __init__(self, registry: Registry, clock=lambda: datetime.now(UTC)):
        self.registry = registry
        self.clock = clock
        self._aliases = {}
        self._history: list[Deployment] = []

    @property
    def history(self):
        return tuple(self._history)

    def resolve(self, name: str, environment: str) -> Prompt:
        return self.registry.get(name, self._aliases[name, environment])

    def promote(self, name: str, environment: str, version: str, reason: str):
        if environment not in {"development", "staging", "production"} or not reason.strip():
            raise ValueError("Expected a supported environment and deployment reason")
        self.registry.get(name, version)
        previous = self._aliases.get((name, environment))
        if previous == version:
            raise ValueError("Version already deployed")
        timestamp = self.clock()
        if timestamp.utcoffset() is None:
            raise ValueError("Deployment time requires a timezone")
        event = Deployment(name, environment, previous, version, timestamp.astimezone(UTC), reason)
        self._aliases[name, environment] = version
        self._history.append(event)
        return event

    def rollback(self, name: str, environment: str, reason: str):
        for event in reversed(self._history):
            if (event.name, event.environment) == (name, environment) and event.previous_version:
                return self.promote(name, environment, event.previous_version, reason)
        raise ValueError("No previous deployment")


def route(stable: Prompt, candidate: Prompt, identifier: str, percentage: float):
    if type(percentage) not in (float, int) or not 0 <= percentage <= 100:
        raise ValueError("Expected candidate percentage from 0 to 100")
    if not identifier or stable.name != candidate.name or stable.version == candidate.version:
        raise ValueError("Expected an identifier and two revisions of the same prompt")
    digest = sha256(identifier.encode()).digest()
    bucket = int.from_bytes(digest[:4], "big")
    if bucket * 100 < percentage * 2**32:
        return candidate, "canary"
    return stable, "stable"
