"""Execution context state and ``{key}`` placeholder resolution."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, TextIO

from .errors import ContextError, StepExecutionError

PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
DEFAULT_MAX_READ_BYTES = 10 * 1024 * 1024


def placeholder_keys(value: Any) -> frozenset[str]:
    """Collect placeholder names referenced by a string or container."""
    if isinstance(value, str):
        return frozenset(match.group(1) for match in PLACEHOLDER.finditer(value))
    if isinstance(value, list):
        return frozenset().union(*(placeholder_keys(item) for item in value)) if value else frozenset()
    if isinstance(value, dict):
        return frozenset().union(*(placeholder_keys(item) for item in value.values())) if value else frozenset()
    return frozenset()


def resolve_placeholders(
    value: Any,
    context: dict[str, Any],
    *,
    step_id: str = "placeholder",
    action: str = "resolve",
) -> Any:
    """Substitute ``{key}`` placeholders in strings, lists and dicts using context.

    A string that is exactly one placeholder resolves to the original typed value;
    placeholders embedded in longer strings are stringified.
    """
    if isinstance(value, str):
        full = PLACEHOLDER.fullmatch(value)
        if full is not None:
            key = full.group(1)
            if key not in context:
                raise ContextError(step_id, action, key)
            return context[key]

        def replace(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in context:
                raise ContextError(step_id, action, key)
            return str(context[key])
