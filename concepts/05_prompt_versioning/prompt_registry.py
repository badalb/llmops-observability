"""Load immutable prompt revisions from local JSON artifacts."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from .prompt_renderer import variables


@dataclass(frozen=True, slots=True)
class Generation:
    temperature: float
    max_output_tokens: int

    def __post_init__(self):
        if type(self.temperature) not in (int, float) or not 0 <= self.temperature <= 2:
            raise ValueError("Invalid temperature")
        if type(self.max_output_tokens) is not int or self.max_output_tokens <= 0:
            raise ValueError("Invalid output limit")
        object.__setattr__(self, "temperature", float(self.temperature))


@dataclass(frozen=True, slots=True)
class Prompt:
    name: str
    version: str
    description: str
    system_template: str
    user_template: str
    required_variables: tuple[str, ...]
    model: str
    generation: Generation
    created_at: datetime
    content_hash: str = field(init=False)

    def __post_init__(self):
        fields = (self.name, self.version, self.description, self.system_template,
                  self.user_template, self.model)
        if not all(isinstance(s, str) and s.strip() for s in fields):
            raise ValueError("Expected non-empty prompt fields")
        if not re.fullmatch(r"[0-9]+\.[0-9]+", self.version):
            raise ValueError("Expected major.minor version")
        if not isinstance(self.generation, Generation):
            raise ValueError("Invalid generation configuration")
        if not isinstance(self.created_at, datetime) or self.created_at.utcoffset() is None:
            raise ValueError("Creation time requires a timezone")
        object.__setattr__(self, "created_at", self.created_at.astimezone(UTC))
        names = self.required_variables
        if not isinstance(names, (tuple, list)) or not all(isinstance(n, str) for n in names):
            raise ValueError("Invalid variable list")
        used = variables(self.system_template) | variables(self.user_template)
        if set(names) != used or len(names) != len(used):
            raise ValueError("Variables must exactly match template fields")
        object.__setattr__(self, "required_variables", tuple(sorted(names)))
        payload = {
            "system_template": self.system_template, "user_template": self.user_template,
            "required_variables": self.required_variables, "model": self.model,
            "generation": asdict(self.generation),
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        object.__setattr__(self, "content_hash", hashlib.sha256(encoded.encode()).hexdigest())


class Registry:
    def __init__(self):
        self._entries: dict[tuple[str, str], Prompt] = {}

    def register(self, prompt: Prompt):
        key = (prompt.name, prompt.version)
        if key in self._entries:
            kind = "Duplicate" if self._entries[key] == prompt else "Conflicting"
            raise ValueError(f"{kind} prompt version")
        self._entries[key] = prompt

    def get(self, name: str, version: str) -> Prompt:
        return self._entries[name, version]

    def versions(self, name: str) -> list[str]:
        return sorted((v for n, v in self._entries if n == name),
                      key=lambda v: tuple(map(int, v.split("."))))

    @classmethod
    def load(cls, directory: Path = Path(__file__).with_name("prompts")):
        registry = cls()
        for path in sorted(directory.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                data["created_at"] = datetime.fromisoformat(data["created_at"])
                data["generation"] = Generation(**data["generation"])
                registry.register(Prompt(**data))
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f"Invalid prompt file {path.name}") from exc
        return registry
