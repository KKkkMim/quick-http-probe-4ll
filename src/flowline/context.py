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

        return PLACEHOLDER.sub(replace, value)
    if isinstance(value, list):
        return [resolve_placeholders(item, context, step_id=step_id, action=action) for item in value]
    if isinstance(value, dict):
        return {
            k: resolve_placeholders(v, context, step_id=step_id, action=action)
            for k, v in value.items()
        }
    return value


def resolve_path(
    raw_path: str,
    context: dict[str, Any],
    base_dir: Path | None,
    *,
    step_id: str,
    action: str,
) -> Path:
    """Resolve a (possibly templated) file path relative to the workflow directory."""
    resolved = resolve_placeholders(raw_path, context, step_id=step_id, action=action)
    if not isinstance(resolved, str) or not resolved.strip():
        raise StepExecutionError(step_id, action, "resolved file path is empty")
    path = Path(resolved)
    if not path.is_absolute() and base_dir is not None:
        path = base_dir / path
    return path


class ExecutionContext:
    """Holds mutable workflow state plus the I/O settings needed by steps."""

    def __init__(
        self,
        initial_context: dict[str, Any] | None = None,
        *,
        base_dir: Path | None = None,
        output: TextIO | None = None,
        log_output: TextIO | None = None,
        verbose: bool = False,
        max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
    ) -> None:
        if max_read_bytes <= 0:
            raise ValueError("max_read_bytes must be positive")
        self.data: dict[str, Any] = dict(initial_context) if initial_context else {}
        self.base_dir = base_dir
        self.output: TextIO = output if output is not None else sys.stdout
        self.log_output: TextIO = log_output if log_output is not None else sys.stderr
        self.verbose = verbose
        self.max_read_bytes = max_read_bytes

    def contains(self, key: str) -> bool:
        return key in self.data

    def get(self, key: str, *, step_id: str = "context", action: str = "resolve") -> Any:
        if key not in self.data:
            raise ContextError(step_id, action, key)
        return self.data[key]

    def set(self, key: str, value: Any) -> None:
        """Replace the entire context with a single key/value pair."""
        self.data = {key: value}

    def snapshot(self) -> dict[str, Any]:
        return dict(self.data)

    def resolve(self, value: Any, *, step_id: str, action: str) -> Any:
        return resolve_placeholders(value, self.data, step_id=step_id, action=action)

    def resolve_path(self, raw_path: str, *, step_id: str, action: str) -> Path:
        return resolve_path(raw_path, self.data, self.base_dir, step_id=step_id, action=action)
