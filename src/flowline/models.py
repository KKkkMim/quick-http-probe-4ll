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

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValidationError("step 'id' must be a non-empty string")
        if self.action not in SUPPORTED_ACTIONS:
            raise ValidationError(
                f"step '{self.id}' has unsupported action '{self.action}'; "
                f"expected one of {sorted(SUPPORTED_ACTIONS)}"
            )
        if self.action == "echo" and not isinstance(self.message, str):
            raise ValidationError(f"step '{self.id}' requires a string 'message'")
        if self.action == "set":
            if not isinstance(self.key, str) or not self.key.strip():
                raise ValidationError(f"step '{self.id}' requires a non-empty string 'key'")

    @classmethod
    def from_dict(cls, data: Any) -> Step:
        if not isinstance(data, dict):
            raise ValidationError("each step must be a JSON object")
        unknown = set(data) - {"id", "action", "message", "key", "value"}
        if unknown:
            raise ValidationError(
                f"step contains unknown field(s): {', '.join(sorted(unknown))}"
            )
        if "id" not in data:
            raise ValidationError("step is missing required field 'id'")
        if "action" not in data:
            raise ValidationError(f"step '{data['id']}' is missing required field 'action'")
        return cls(
            id=data["id"],
            action=data["action"],
            message=data.get("message", ""),
            key=data.get("key"),
            value=data.get("value"),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"id": self.id, "action": self.action}
        if self.action == "echo":
            result["message"] = self.message
        else:
            result["key"] = self.key
            result["value"] = self.value
        return result


@dataclass(frozen=True)
class Workflow:
    """An ordered sequence of steps."""

    name: str
    steps: tuple[Step, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValidationError("workflow 'name' must be a non-empty string")
        if isinstance(self.steps, (str, bytes)) or not isinstance(self.steps, (tuple, list)):
            raise ValidationError("workflow 'steps' must be a list")
        steps = tuple(Step.from_dict(step) if isinstance(step, dict) else step for step in self.steps)
        for step in steps:
            if not isinstance(step, Step):
                raise ValidationError("workflow 'steps' may only contain Step objects")
        seen: set[str] = set()
        for step in steps:
            if step.id in seen:
                raise ValidationError(f"duplicate step id '{step.id}'")
            seen.add(step.id)
        object.__setattr__(self, "steps", steps)

    @classmethod
    def from_dict(cls, data: Any) -> Workflow:
        if not isinstance(data, dict):
            raise ValidationError("workflow configuration must be a JSON object")
        unknown = set(data) - {"name", "steps"}
        if unknown:
            raise ValidationError(
                f"workflow contains unknown field(s): {', '.join(sorted(unknown))}"
            )
        if "name" not in data:
            raise ValidationError("workflow is missing required field 'name'")
        if "steps" not in data:
            raise ValidationError("workflow is missing required field 'steps'")
        return cls(name=data["name"], steps=tuple(Step.from_dict(s) for s in data["steps"]))

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "steps": [step.to_dict() for step in self.steps]}
