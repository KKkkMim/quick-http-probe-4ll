"""Typed data models for workflows and execution results."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from .errors import ValidationError

Action = Literal["echo", "set", "assert", "read_file", "write_file"]
SUPPORTED_ACTIONS: frozenset[str] = frozenset(
    {"echo", "set", "assert", "read_file", "write_file"}
)
STEP_FIELDS: frozenset[str] = frozenset(
    {
        "id",
        "action",
        "message",
        "key",
        "value",
        "expected",
        "path",
        "when",
        "retries",
        "retry_backoff",
        "timeout",
    }
)
WORKFLOW_FIELDS: frozenset[str] = frozenset({"name", "steps", "vars"})

MAX_RETRIES = 10
MAX_TIMEOUT = 3600.0
DEFAULT_RETRY_BACKOFF = 0.0


def validate_retry_count(value: Any, step_id: str) -> int:
    """Validate ``retries`` as an integer in ``[0, MAX_RETRIES]`` (no booleans)."""
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_RETRIES:
        raise ValidationError(
            f"step '{step_id}' field 'retries' must be an integer between 0 and {MAX_RETRIES}",
            reason="INVALID_RETRIES",
            path="$.steps",
            step_id=step_id,
        )
    return value


def validate_retry_backoff(value: Any, step_id: str) -> float:
    """Validate ``retry_backoff`` as a finite number in ``[0, 60]`` (no booleans)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(
            f"step '{step_id}' field 'retry_backoff' must be a number between 0 and 60",
            reason="INVALID_RETRY_BACKOFF",
            path="$.steps",
            step_id=step_id,
        )
    number = float(value)
    if not _finite(number) or not 0.0 <= number <= 60.0:
        raise ValidationError(
            f"step '{step_id}' field 'retry_backoff' must be a finite number between 0 and 60",
            reason="INVALID_RETRY_BACKOFF",
            path="$.steps",
            step_id=step_id,
        )
    return number


def validate_timeout(value: Any, step_id: str) -> float | None:
    """Validate ``timeout`` as ``None`` or a positive finite number <= MAX_TIMEOUT."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(
            f"step '{step_id}' field 'timeout' must be a number between 0 and {MAX_TIMEOUT:g}",
            reason="INVALID_TIMEOUT",
            path="$.steps",
            step_id=step_id,
        )
    number = float(value)
    if not _finite(number) or not 0.0 < number <= MAX_TIMEOUT:
        raise ValidationError(
            f"step '{step_id}' field 'timeout' must be a positive finite number <= {MAX_TIMEOUT:g}",
            reason="INVALID_TIMEOUT",
            path="$.steps",
            step_id=step_id,
        )
    return number


def _finite(number: float) -> bool:
    import math

    return math.isfinite(number)


@dataclass(frozen=True)
class Step:
    """A single unit of work inside a workflow.

    - ``echo`` writes ``message`` to the configured output stream.
    - ``set`` stores ``value`` under ``key`` in the execution context.
    - ``assert`` checks that ``key`` equals ``expected`` in the context.
    - ``read_file`` reads ``path`` as UTF-8 text into ``key``.
    - ``write_file`` writes ``message`` as UTF-8 text to ``path``.

    Whole-string ``${vars.path}`` expressions preserve the original typed value.
    Embedded expressions and ``{key}`` placeholders are stringified. ``when``
    gates execution with a truthy expression/placeholder; ``retries``,
    ``retry_backoff`` and ``timeout`` control failure handling.
    """

    id: str
    action: Action
    message: str = ""
    key: str | None = None
    value: Any = None
    expected: Any = None
    path: str | None = None
    when: str | None = None
    retries: int = 0
    retry_backoff: float = DEFAULT_RETRY_BACKOFF
    timeout: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValidationError("step 'id' must be a non-empty string")
        if not isinstance(self.action, str) or self.action not in SUPPORTED_ACTIONS:
            raise ValidationError(
                f"step '{self.id}' has unsupported action {self.action!r}; "
                f"expected one of {', '.join(sorted(SUPPORTED_ACTIONS))}",
                reason="UNSUPPORTED_ACTION",
                step_id=self.id,
            )

        if self.action in ("echo", "write_file") and not isinstance(self.message, str):
            raise ValidationError(f"step '{self.id}' requires a string 'message'")
        if self.action in ("set", "assert", "read_file"):
            if not isinstance(self.key, str) or not self.key.strip():
                raise ValidationError(f"step '{self.id}' requires a non-empty string 'key'")
        if self.action in ("read_file", "write_file"):
            if not isinstance(self.path, str) or not self.path.strip():
                raise ValidationError(f"step '{self.id}' requires a non-empty string 'path'")
        if self.when is not None and not isinstance(self.when, str):
            raise ValidationError(f"step '{self.id}' field 'when' must be a string")
        validate_retry_count(self.retries, self.id)
        validate_retry_backoff(self.retry_backoff, self.id)
        validate_timeout(self.timeout, self.id)

    @classmethod
    def from_dict(cls, data: Any) -> Step:
        if not isinstance(data, dict):
            raise ValidationError("each step must be a JSON object")
        unknown = set(data) - STEP_FIELDS
        if unknown:
            raise ValidationError(
                f"step contains unknown field(s): {', '.join(sorted(unknown))}"
            )
        if "id" not in data:
            raise ValidationError("step is missing required field 'id'")
        if "action" not in data:
            raise ValidationError(f"step '{data['id']}' is missing required field 'action'")
        if data["action"] == "assert" and "expected" not in data:
            raise ValidationError(f"step '{data['id']}' is missing required field 'expected'")
        return cls(
            id=data["id"],
            action=data["action"],
            message=data.get("message", ""),
            key=data.get("key"),
            value=data.get("value"),
            expected=data.get("expected"),
            path=data.get("path"),
            when=data.get("when"),
            retries=data.get("retries", 0),
            retry_backoff=data.get("retry_backoff", DEFAULT_RETRY_BACKOFF),
            timeout=data.get("timeout"),
        )

    def to_dict(self, *, include_defaults: bool = False) -> dict[str, Any]:
        result: dict[str, Any] = {"id": self.id, "action": self.action}
        if self.action == "echo":
            result["message"] = self.message
        elif self.action == "set":
            result["key"] = self.key
            result["value"] = self.value
        elif self.action == "assert":
            result["key"] = self.key
            result["expected"] = self.expected
        elif self.action == "read_file":
            result["path"] = self.path
            result["key"] = self.key
        elif self.action == "write_file":
            result["path"] = self.path
            result["message"] = self.message
        if self.when is not None:
            result["when"] = self.when
        if include_defaults or self.retries != 0:
            result["retries"] = self.retries
        if include_defaults or self.retry_backoff != DEFAULT_RETRY_BACKOFF:
            result["retry_backoff"] = self.retry_backoff
        if self.timeout is not None:
            result["timeout"] = self.timeout
        return result


@dataclass(frozen=True)
class Workflow:
    """An ordered sequence of steps with optional initial ``vars``.

    ``base_dir`` is the directory of the workflow JSON file, used to resolve
    relative ``read_file`` / ``write_file`` paths. It is not part of the
    serialized workflow schema.
    """

    name: str
    steps: tuple[Step, ...] = field(default_factory=tuple)
    base_dir: Path | None = None
    vars: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValidationError("workflow 'name' must be a non-empty string")
        if isinstance(self.steps, (str, bytes)) or not isinstance(self.steps, (tuple, list)):
            raise ValidationError("workflow 'steps' must be a list")
        if self.vars is None:
            vars_dict: dict[str, Any] = {}
        elif isinstance(self.vars, dict):
            vars_dict = dict(self.vars)
        else:
            raise ValidationError("workflow 'vars' must be a JSON object")
        steps = tuple(Step.from_dict(step) if isinstance(step, dict) else step for step in self.steps)
        for step in steps:
            if not isinstance(step, Step):
                raise ValidationError("workflow 'steps' may only contain Step objects")
        seen: set[str] = set()
        for step in steps:
            if step.id in seen:
                raise ValidationError(f"duplicate step id '{step.id}'")
            seen.add(step.id)
        if self.base_dir is not None and not isinstance(self.base_dir, Path):
            raise ValidationError("workflow 'base_dir' must be a Path or None")
        object.__setattr__(self, "steps", steps)
        object.__setattr__(self, "vars", vars_dict)

    @classmethod
    def from_dict(cls, data: Any, *, base_dir: Path | None = None) -> Workflow:
        if not isinstance(data, dict):
            raise ValidationError("workflow configuration must be a JSON object")
        unknown = set(data) - WORKFLOW_FIELDS
        if unknown:
            raise ValidationError(
                f"workflow contains unknown field(s): {', '.join(sorted(unknown))}"
            )
        if "name" not in data:
            raise ValidationError("workflow is missing required field 'name'")
        if "steps" not in data:
            raise ValidationError("workflow is missing required field 'steps'")
        return cls(
            name=data["name"],
            steps=tuple(Step.from_dict(s) for s in data["steps"]),
            base_dir=base_dir,
            vars=data.get("vars", {}),
        )

    def to_dict(self, *, include_defaults: bool = False) -> dict[str, Any]:
        result: dict[str, Any] = {
            "name": self.name,
            "steps": [step.to_dict(include_defaults=include_defaults) for step in self.steps],
        }
        if self.vars:
            result["vars"] = dict(self.vars)
        return result


@dataclass(frozen=True)
class StepResult:
    """Outcome of one executed step."""

    step_id: str
    action: Action
    output: str = ""
    skipped: bool = False
    attempts: int = 1

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "step_id": self.step_id,
            "action": self.action,
            "output": self.output,
        }
        if self.skipped:
            result["skipped"] = True
        if self.attempts != 1:
            result["attempts"] = self.attempts
        return result


@dataclass(frozen=True)
class RunResult:
    """Outcome of a full workflow run."""

    workflow_name: str
    step_results: tuple[StepResult, ...] = field(default_factory=tuple)
    context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_name": self.workflow_name,
            "step_results": [r.to_dict() for r in self.step_results],
            "context": dict(self.context),
        }
