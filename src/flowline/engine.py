"""Sequential execution engine for Flowline workflows."""

from __future__ import annotations

import re
import sys
from typing import Any, TextIO

from .errors import StepExecutionError
from .models import RunResult, Step, StepResult, Workflow

_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _resolve(value: Any, context: dict[str, Any]) -> Any:
    """Substitute ``{key}`` placeholders in strings using the run context."""
    if not isinstance(value, str):
        return value

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in context:
            raise StepExecutionError("placeholder", "resolve", f"unknown context key '{key}'")
        return str(context[key])

    return _PLACEHOLDER.sub(replace, value)


class SequentialExecutor:
    """Execute workflow steps in declaration order, sharing a context dict."""

