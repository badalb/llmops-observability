"""Single-pass substitution. Only {identifier} placeholders are supported."""

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .prompt_registry import Prompt

FIELD = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def variables(template: str) -> set[str]:
    remainder = FIELD.sub("", template)
    if "{" in remainder or "}" in remainder:
        raise ValueError("Unsupported template syntax")
    return set(FIELD.findall(template))


def render(prompt: "Prompt", values: dict[str, str]) -> tuple[str, str]:
    if set(prompt.required_variables) != values.keys():
        raise ValueError("Missing or unexpected variables")
    if not all(isinstance(value, str) for value in values.values()):
        raise ValueError("Expected string values")

    def substitute(template):
        return FIELD.sub(lambda match: values[match[1]], template)

    return substitute(prompt.system_template), substitute(prompt.user_template)
