"""Typed data models for workflows and execution results."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from .errors import ValidationError

Action = Literal["echo", "set"]
SUPPORTED_ACTIONS: frozenset[str] = frozenset({"echo", "set"})


@dataclass(frozen=True)
class Step:
    """A single unit of work inside a workflow.

    ``echo`` writes ``message`` to the configured output stream.
    ``set`` stores ``value`` under ``key`` in the execution context.
    Both actions support ``{key}`` placeholders resolved from the context.
    """

    id: str
    action: Action
    message: str = ""
    key: str | None = None
    value: Any = None

