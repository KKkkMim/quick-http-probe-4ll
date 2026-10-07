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
from .expressions import (
    REASON_INVALID_EXPRESSION,
    find_unbalanced_expressions,
    validate_expressions,
)
from .models import (
    MAX_RETRIES,
    MAX_TIMEOUT,
    SUPPORTED_ACTIONS,
    STEP_FIELDS,
    validate_retry_backoff,
    validate_retry_count,
    validate_timeout,
)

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
REASON_INVALID_RETRIES = "INVALID_RETRIES"
REASON_INVALID_RETRY_BACKOFF = "INVALID_RETRY_BACKOFF"
REASON_INVALID_TIMEOUT = "INVALID_TIMEOUT"
REASON_CIRCULAR_REFERENCE = "CIRCULAR_REFERENCE"
REASON_INVALID_EXPRESSION = REASON_INVALID_EXPRESSION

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

    def _reject_object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key '{key}'")
            result[key] = value
        return result

    try:
        return json.loads(
            raw,
            parse_constant=_reject_constant,
            object_pairs_hook=_reject_object_pairs,
        )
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
        _validate_schema(
            instance,
            _resolve_ref(schema["$ref"], root),
            path,
            root,
            step_id=step_id,
            allow_empty_steps=allow_empty_steps,
        )
        return

    if "allOf" in schema:
        for sub_schema in schema["allOf"]:
            _validate_schema(
                instance,
                sub_schema,
                path,
                root,
                step_id=step_id,
                allow_empty_steps=allow_empty_steps,
            )

    numeric = schema.get("exclusiveMinimum")
    if numeric is not None and isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if instance <= numeric:
            _fail(
                f"{path} must be greater than {numeric}",
                path=path,
                reason=REASON_INVALID_ARGUMENT,
                step_id=step_id,
            )
    maximum = schema.get("maximum")
    if maximum is not None and isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if instance > maximum:
            _fail(
                f"{path} must be at most {maximum}",
                path=path,
                reason=REASON_INVALID_ARGUMENT,
                step_id=step_id,
            )
    minimum = schema.get("minimum")
    if minimum is not None and isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if instance < minimum:
            _fail(
                f"{path} must be at least {minimum}",
                path=path,
                reason=REASON_INVALID_ARGUMENT,
                step_id=step_id,
            )

    if "const" in schema and (type(instance) is not type(schema["const"]) or instance != schema["const"]):
        _fail(
            f"{path} must be {schema['const']!r}",
            path=path,
            reason=REASON_INVALID_ARGUMENT,
            step_id=step_id,
        )

    expected = schema.get("type")
    if expected is not None:
        allowed = (expected,) if isinstance(expected, str) else tuple(expected)
        actual = _json_type(instance)
        ok = actual in allowed or (actual == "integer" and "number" in allowed)
        if not ok:
            _fail(
                f"{path} must be {' or '.join(allowed)}, got {actual}",
                path=path,
                reason=REASON_INVALID_TYPE,
                step_id=step_id,
            )

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            _fail(f"{path} must not be blank", path=path, reason=REASON_INVALID_ARGUMENT, step_id=step_id)
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            _fail(
                f"{path} exceeds maxLength {schema['maxLength']}",
                path=path,
                reason=REASON_INVALID_ARGUMENT,
                step_id=step_id,
            )
        pattern = schema.get("pattern")
        if pattern is not None and not re.search(pattern, instance):
            _fail(
                f"{path} value {instance!r} does not match required format",
                path=path,
                reason=REASON_INVALID_ARGUMENT,
                step_id=step_id,
            )

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            if not (allow_empty_steps and path == "$.steps" and len(instance) == 0):
                _fail(
                    f"{path} must contain at least {schema['minItems']} item(s)",
                    path=path,
                    reason=REASON_EMPTY_WORKFLOW if path == "$.steps" else REASON_INVALID_ARGUMENT,
                    step_id=step_id,
                )
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            _fail(
                f"{path} must contain at most {schema['maxItems']} item(s)",
                path=path,
                reason=REASON_INVALID_ARGUMENT,
                step_id=step_id,
            )
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                _validate_schema(
                    item,
                    item_schema,
                    f"{path}[{index}]",
                    root,
                    step_id=step_id if index == 0 and step_id is None else step_id,
                    allow_empty_steps=allow_empty_steps,
                )
        elif isinstance(item_schema, list):
            for index, (item, sub_schema) in enumerate(zip(instance, item_schema)):
                _validate_schema(item, sub_schema, f"{path}[{index}]", root)

    if isinstance(instance, dict):
        properties: dict[str, Any] = schema.get("properties", {})
        required: list[str] = schema.get("required", [])
        for key in required:
            if key not in instance:
                _fail(
                    f"{path} is missing required field '{key}'",
                    path=path,
                    reason=REASON_MISSING_FIELD,
                    step_id=step_id,
                )
        if schema.get("additionalProperties") is False:
            unknown = sorted(set(instance) - set(properties))
            if unknown:
                _fail(
                    f"{path} contains unsupported field(s): {', '.join(unknown)}",
                    path=path,
                    reason=REASON_UNKNOWN_FIELD,
                    step_id=step_id,
                )
        for key, sub_schema in properties.items():
            if key in instance:
                _validate_schema(
                    instance[key],
                    sub_schema,
                    f"{path}.{key}",
                    root,
                    step_id=step_id if key != "id" else str(instance[key]),
                    allow_empty_steps=allow_empty_steps,
                )
        if schema.get("additionalProperties") is True:
            for key, value in instance.items():
                if key not in properties:
                    _check_json_value(value, f"{path}.{key}", step_id=step_id)

        if "allOf" in schema:
            for sub_schema in schema["allOf"]:
                _validate_schema(
                    instance,
                    sub_schema,
                    path,
                    root,
                    step_id=step_id,
                    allow_empty_steps=allow_empty_steps,
                )

    if "oneOf" in schema:
        matches = 0
        errors: list[str] = []
        for sub_schema in schema["oneOf"]:
            try:
                _validate_schema(
                    instance,
                    sub_schema,
                    path,
                    root,
                    step_id=step_id,
                    allow_empty_steps=allow_empty_steps,
                )
            except ValidationError as exc:
                errors.append(exc.reason)
            else:
                matches += 1
        if matches == 0:
            _describe_step_failure(instance, path, errors)
        elif matches > 1:
            _fail(
                f"{path} matches multiple step definitions",
                path=path,
                reason=REASON_INVALID_SCHEMA,
                step_id=step_id,
            )


def _describe_step_failure(instance: Any, path: str, errors: list[str]) -> None:
    """Produce a specific diagnostic for a step that failed all ``oneOf`` variants."""
    if not isinstance(instance, dict):
        _fail(f"{path} must be a JSON object", path=path, reason=REASON_INVALID_TYPE)
    step_id = str(instance.get("id")) if isinstance(instance.get("id"), str) and instance["id"] else None
    unknown = sorted(set(instance) - STEP_FIELDS)
    if unknown:
        _fail(
            f"{path} contains unsupported field(s): {', '.join(unknown)}",
            path=path,
            reason=REASON_UNKNOWN_FIELD,
            step_id=step_id,
        )
    for field in ("id", "action"):
        if field not in instance:
            _fail(
                f"{path} is missing required field '{field}'",
                path=path,
                reason=REASON_MISSING_FIELD,
                step_id=step_id,
            )
    action = instance["action"]
    if not isinstance(action, str) or action not in SUPPORTED_ACTIONS:
        _fail(
            f"{path}.action has unsupported action {action!r}; "
            f"expected one of {', '.join(sorted(SUPPORTED_ACTIONS))}",
            path=f"{path}.action",
            reason=REASON_UNSUPPORTED_ACTION,
            step_id=step_id,
        )
    required_by_action: dict[str, tuple[str, ...]] = {
        "echo": ("message",),
        "set": ("key", "value"),
        "assert": ("key", "expected"),
        "read_file": ("path", "key"),
        "write_file": ("path", "message"),
    }
    for field in required_by_action[action]:
        if field not in instance:
            _fail(
                f"{path} is missing required field '{field}' for action '{action}'",
                path=path,
                reason=REASON_MISSING_FIELD,
                step_id=step_id,
            )
    for field, value in instance.items():
        if field == "message" and not isinstance(value, str):
            _fail(
                f"{path}.message must be a string",
                path=f"{path}.message",
                reason=REASON_INVALID_TYPE,
                step_id=step_id,
            )
        if field in ("key", "path", "id") and not isinstance(value, str):
            _fail(
                f"{path}.{field} must be a string",
                path=f"{path}.{field}",
                reason=REASON_INVALID_TYPE,
                step_id=step_id,
            )
    _fail(
        f"{path} is not a valid '{action}' step ({'; '.join(dict.fromkeys(errors))})",
        path=path,
        reason=REASON_INVALID_ARGUMENT,
        step_id=step_id,
    )


def _check_json_value(value: Any, path: str, *, seen: set[int] | None = None, step_id: str | None = None) -> None:
    """Ensure a value can be represented in JSON without NaN, Infinity, or cycles."""
    if value is None or isinstance(value, (bool, int, str)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            _fail(f"{path} must be a finite number", path=path, reason=REASON_INVALID_ARGUMENT, step_id=step_id)
        return
    seen = seen if seen is not None else set()
    if isinstance(value, (list, dict)):
        marker = id(value)
        if marker in seen:
            _fail(f"{path} contains a circular reference", path=path, reason=REASON_INVALID_ARGUMENT, step_id=step_id)
        seen.add(marker)
        if isinstance(value, list):
            for index, item in enumerate(value):
                _check_json_value(item, f"{path}[{index}]", seen=seen, step_id=step_id)
        else:
            for key, item in value.items():
                if not isinstance(key, str):
                    _fail(
                        f"{path} object keys must be strings",
                        path=path,
                        reason=REASON_INVALID_ARGUMENT,
                        step_id=step_id,
                    )
                _check_json_value(item, f"{path}.{key}", seen=seen, step_id=step_id)
        seen.remove(marker)
        return
    _fail(
        f"{path} contains a non-JSON value of type {type(value).__name__}",
        path=path,
        reason=REASON_INVALID_ARGUMENT,
        step_id=step_id,
    )


def check_path_safety(
    raw_path: str,
    *,
    base_dir: Path | None = None,
    path: str = "$",
    step_id: str | None = None,
) -> Path:
    """Validate that ``raw_path`` stays inside the workflow directory.

    Rejects absolute paths, Windows drive prefixes, parent traversal, UNC paths,
    control characters, and symlinks that escape ``base_dir``. Raises
    :class:`~flowline.errors.ValidationError` on unsafe paths.
    """
    if not isinstance(raw_path, str) or not raw_path.strip():
        _fail(f"{path} must be a non-empty string", path=path, reason=REASON_INVALID_ARGUMENT, step_id=step_id)
    if _CONTROL_CHARS.search(raw_path):
        _fail(f"{path} contains control characters", path=path, reason=REASON_UNSAFE_PATH, step_id=step_id)
    if raw_path.startswith(("/", "\\")) or _DRIVE_LETTER.match(raw_path) or "\\" in raw_path:
        _fail(
            f"{path} must be a relative POSIX path without drive or UNC prefixes: {raw_path!r}",
            path=path,
            reason=REASON_UNSAFE_PATH,
            step_id=step_id,
        )
    parts = PureWindowsPath(raw_path).parts + Path(raw_path).parts
    if ".." in parts:
        _fail(
            f"{path} must not contain '..' traversal: {raw_path!r}",
            path=path,
            reason=REASON_UNSAFE_PATH,
            step_id=step_id,
        )
    candidate = Path(raw_path)
    if base_dir is not None:
        root = Path(base_dir).resolve()
        resolved = (root / candidate).resolve()
        try:
            resolved.relative_to(root)
        except ValueError:
            _fail(
                f"{path} escapes the workflow directory: {raw_path!r}",
                path=path,
                reason=REASON_UNSAFE_PATH,
                step_id=step_id,
            )
        return candidate
    return candidate


def _referenced_keys(value: Any) -> frozenset[str]:
    if isinstance(value, str):
        return frozenset(match.group(1) for match in PLACEHOLDER.finditer(value))
    if isinstance(value, list):
        return frozenset().union(*(_referenced_keys(item) for item in value)) if value else frozenset()
    if isinstance(value, dict):
        return frozenset().union(*(_referenced_keys(item) for item in value.values())) if value else frozenset()
    return frozenset()


def _step_read_keys(step: dict[str, Any]) -> frozenset[str]:
    keys: set[str] = set()
    for field in TEMPLATED_FIELDS:
        keys.update(_referenced_keys(step.get(field)))
    # An assert step also depends on the context key it checks.
    if step["action"] == "assert":
        keys.add(step["key"])
    return frozenset(keys)


def _step_written_keys(step: dict[str, Any]) -> frozenset[str]:
    return frozenset({step["key"]}) if "key" in step else frozenset()


def _check_dependencies(
    steps: list[dict[str, Any]],
    *,
    known_keys: frozenset[str],
) -> None:
    """Detect self-references, forward references, and undeclared context keys."""
    available = set(known_keys)
    for index, step in enumerate(steps):
        step_id = step["id"]
        path = f"$.steps[{index}]"
        reads = _step_read_keys(step)
        writes = _step_written_keys(step)
        # A step's own output key cannot be a dependency of its own arguments.
        missing = (reads - writes - available) if step["action"] == "set" else (reads - available)
        if missing:
            _fail(
                f"{path} ('{step_id}') references undefined context key(s) before they are set: "
                f"{', '.join(sorted(missing))}",
                path=path,
                reason=REASON_MALFORMED_DEPENDENCY,
                step_id=step_id,
            )
        available.update(writes)


def _check_workflow_semantics(
    data: dict[str, Any],
    *,
    base_dir: Path | None = None,
    known_keys: frozenset[str] = frozenset(),
    allow_empty_steps: bool = False,
) -> None:
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        _fail("$.name must be a non-empty string", path="$.name", reason=REASON_INVALID_ARGUMENT)
    steps = data.get("steps")
    if not isinstance(steps, list):
        _fail("$.steps must be a list", path="$.steps", reason=REASON_INVALID_TYPE)
    if not steps and not allow_empty_steps:
        _fail("$.steps must contain at least one step", path="$.steps", reason=REASON_EMPTY_WORKFLOW)

    seen: set[str] = set()
    for index, step in enumerate(steps):
        path = f"$.steps[{index}]"
        if not isinstance(step, dict):
            _fail(f"{path} must be a JSON object", path=path, reason=REASON_INVALID_TYPE)
        step_id = step.get("id")
        if not isinstance(step_id, str) or not step_id.strip():
            _fail(f"{path}.id must be a non-empty string", path=f"{path}.id", reason=REASON_INVALID_ARGUMENT)
        if step_id in seen:
            _fail(
                f"{path}.id duplicates step id '{step_id}'",
                path=f"{path}.id",
                reason=REASON_DUPLICATE_STEP_ID,
                step_id=step_id,
            )
        seen.add(step_id)

        action = step.get("action")
        if action not in SUPPORTED_ACTIONS:
            _fail(
                f"{path}.action has unsupported action {action!r}; "
                f"expected one of {', '.join(sorted(SUPPORTED_ACTIONS))}",
                path=f"{path}.action",
                reason=REASON_UNSUPPORTED_ACTION,
                step_id=step_id,
            )
        if "key" in step:
            key = step["key"]
            if not isinstance(key, str) or not _KEY_NAME.fullmatch(key):
                _fail(
                    f"{path}.key must be a valid context key name",
                    path=f"{path}.key",
                    reason=REASON_INVALID_ARGUMENT,
                    step_id=step_id,
                )
        for field in ("value", "expected"):
            if field in step:
                _check_json_value(step[field], f"{path}.{field}", step_id=step_id)
        if "message" in step:
            if not isinstance(step["message"], str):
                _fail(
                    f"{path}.message must be a string",
                    path=f"{path}.message",
                    reason=REASON_INVALID_TYPE,
                    step_id=step_id,
                )
            if _CONTROL_CHARS.search(step["message"].replace("\n", "").replace("\t", "")):
                _fail(
                    f"{path}.message contains control characters",
                    path=f"{path}.message",
                    reason=REASON_INVALID_ARGUMENT,
                    step_id=step_id,
                )
        if "path" in step:
            check_path_safety(
                step["path"],
                base_dir=base_dir,
                path=f"{path}.path",
                step_id=step_id,
            )
    _check_dependencies(steps, known_keys=known_keys)


def validate_data(
    data: Any,
    *,
    base_dir: Path | None = None,
    known_keys: frozenset[str] | set[str] | None = None,
    allow_empty_steps: bool = False,
) -> dict[str, Any]:
    """Validate a decoded workflow object against the schema and semantic rules.

    Returns the original ``data`` unchanged on success. Pass ``known_keys`` when
    the caller will seed the execution context with initial values.
    """
    schema = load_schema()
    _validate_schema(data, schema, "$", schema)
    initial = frozenset(known_keys) if known_keys is not None else frozenset()
    assert isinstance(data, dict)
    _check_workflow_semantics(data, base_dir=base_dir, known_keys=initial, allow_empty_steps=allow_empty_steps)
    return data


def validate_workflow(
    workflow: Any,
    *,
    known_keys: frozenset[str] | set[str] | None = None,
) -> None:
    """Apply the full validation contract to an already constructed :class:`Workflow`.

    Programmatic construction allows empty step lists; this function enforces
    the CLI/config contract including non-empty workflows.
    """
    validate_data(
        workflow.to_dict(),
        base_dir=workflow.base_dir,
        known_keys=known_keys,
        allow_empty_steps=False,
    )


__all__ = [
    "REASON_DUPLICATE_STEP_ID",
    "REASON_EMPTY_WORKFLOW",
    "REASON_INVALID_ARGUMENT",
    "REASON_INVALID_JSON",
    "REASON_INVALID_SCHEMA",
    "REASON_INVALID_TYPE",
    "REASON_MALFORMED_DEPENDENCY",
    "REASON_MISSING_FIELD",
    "REASON_UNSAFE_PATH",
    "REASON_UNSUPPORTED_ACTION",
    "REASON_UNKNOWN_FIELD",
    "SCHEMA_PATH",
    "check_path_safety",
    "load_schema",
    "validate_data",
    "validate_json_syntax",
    "validate_workflow",
]
