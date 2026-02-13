"""Schema and semantic validation for Flowline workflow definitions.

The JSON Schema in ``config/schema.json`` is the source of truth for structural
rules. This module implements a small, zero-dependency validator for the subset
of JSON Schema used there, then applies semantic checks that schema languages
cannot express: duplicate step IDs, context dependency ordering, and safe file
paths.

Every failure raises :class:`~flowline.errors.ValidationError` with a stable
``reason`` and a JSON ``path`` pointing at the offending location.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path, PureWindowsPath
from typing import Any

from .context import PLACEHOLDER
from .errors import ConfigError, ValidationError
from .models import SUPPORTED_ACTIONS, STEP_FIELDS

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "config" / "schema.json"

# Fields of a step whose string contents may reference context keys.
TEMPLATED_FIELDS = ("message", "value", "expected", "path")

# Reasons carried by ValidationError.reason (stable API contract).
REASON_INVALID_JSON = "INVALID_JSON"
REASON_INVALID_SCHEMA = "INVALID_SCHEMA"
REASON_MISSING_FIELD = "MISSING_FIELD"
REASON_UNKNOWN_FIELD = "UNKNOWN_FIELD"
REASON_INVALID_TYPE = "INVALID_TYPE"
REASON_INVALID_ARGUMENT = "INVALID_ARGUMENT"
REASON_EMPTY_WORKFLOW = "EMPTY_WORKFLOW"
REASON_DUPLICATE_STEP_ID = "DUPLICATE_STEP_ID"
REASON_UNSUPPORTED_ACTION = "UNSUPPORTED_ACTION"
REASON_MALFORMED_DEPENDENCY = "MALFORMED_DEPENDENCY"
REASON_UNSAFE_PATH = "UNSAFE_PATH"

_KEY_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_DRIVE_LETTER = re.compile(r"^[A-Za-z]:")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def load_schema() -> dict[str, Any]:
    """Load the bundled workflow JSON Schema."""
    try:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot load workflow schema '{SCHEMA_PATH}': {exc}") from exc
    if not isinstance(schema, dict):
        raise ConfigError(f"workflow schema '{SCHEMA_PATH}' must be a JSON object")
    return schema


def validate_json_syntax(raw: str, *, source: str = "<memory>") -> Any:
    """Decode ``raw`` as strict JSON, rejecting NaN/Infinity constants."""

    def _reject_constant(token: str) -> Any:
        raise ValueError(f"non-standard JSON constant '{token}'")

    try:
        return json.loads(raw, parse_constant=_reject_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ConfigError(
            f"invalid JSON in '{source}': {exc}",
            reason=REASON_INVALID_JSON,
        ) from exc


def _fail(message: str, *, path: str, reason: str, step_id: str | None = None) -> None:
    raise ValidationError(message, reason=reason, path=path, step_id=step_id)


def _resolve_ref(ref: str, root: dict[str, Any]) -> dict[str, Any]:
    if not ref.startswith("#/"):
        _fail(f"unsupported schema reference '{ref}'", path="$", reason=REASON_INVALID_SCHEMA)
    node: Any = root
    for part in ref[2:].split("/"):
        if not isinstance(node, dict) or part not in node:
            _fail(f"unresolvable schema reference '{ref}'", path="$", reason=REASON_INVALID_SCHEMA)
        node = node[part]
    if not isinstance(node, dict):
        _fail(f"unresolvable schema reference '{ref}'", path="$", reason=REASON_INVALID_SCHEMA)
    return node


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "unknown"


def _validate_schema(
    instance: Any,
    schema: dict[str, Any],
    path: str,
    root: dict[str, Any],
    *,
    step_id: str | None = None,
    allow_empty_steps: bool = False,
) -> None:
    """Validate ``instance`` against the supported subset of JSON Schema."""
    if "$ref" in schema:
        _validate_schema(instance, _resolve_ref(schema["$ref"], root), path, root, step_id=step_id)
        return
