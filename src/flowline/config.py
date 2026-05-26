"""JSON configuration loading and default merging for Flowline workflows."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Mapping

from .errors import ConfigError, ValidationError
from .models import Workflow
from .validation import (
    REASON_INVALID_JSON,
    validate_data,
    validate_json_syntax,
)

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "default.json"


def load_default_data() -> dict[str, Any]:
    """Read and decode the bundled ``config/default.json`` as a plain dict."""
    try:
        raw = DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConfigError(f"cannot read bundled config '{DEFAULT_CONFIG_PATH}': {exc}") from exc
    data = validate_json_syntax(raw, source=str(DEFAULT_CONFIG_PATH))
    if not isinstance(data, dict):
        raise ConfigError(f"bundled config '{DEFAULT_CONFIG_PATH}' must be a JSON object")
    return data


def merge_default_config(
    data: Mapping[str, Any],
    *,
    defaults: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Deep-merge ``data`` over ``defaults`` without mutating either input.

    Mapping values are merged recursively; arrays and scalars from ``data``
    replace the corresponding default values. When ``defaults`` is omitted,
    the bundled ``config/default.json`` is used as the base.
    """
    if not isinstance(data, Mapping):
        raise ConfigError("workflow configuration must be a JSON object")
    base = load_default_data() if defaults is None else defaults
    if not isinstance(base, Mapping):
        raise ConfigError("default configuration must be a JSON object")
    merged = copy.deepcopy(dict(base))
    for key, value in data.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, Mapping):
            merged[key] = merge_default_config(value, defaults=merged[key])
        else:
            merged[key] = copy.deepcopy(dict(value) if isinstance(value, Mapping) else value)
    return merged


def parse_workflow(
    data: Any,
    *,
    source: str = "<memory>",
    base_dir: Path | None = None,
    known_keys: frozenset[str] | set[str] | None = None,
    allow_empty_steps: bool = False,
) -> Workflow:
    """Validate a decoded JSON object against the schema and build a :class:`Workflow`.

    Validation failures are re-raised with ``source`` included in the message
    while preserving the stable ``reason``, ``path`` and ``step_id`` fields.
    """
    try:
        validate_data(
            data,
            base_dir=base_dir,
            known_keys=known_keys,
            allow_empty_steps=allow_empty_steps,
        )
        return Workflow.from_dict(data, base_dir=base_dir)
    except ValidationError as exc:
        raise ValidationError(
            f"invalid workflow in {source}: {exc}",
            reason=exc.reason,
            path=exc.path,
            step_id=exc.step_id,
        ) from exc


def load_workflow(
    path: str | Path,
    *,
    known_keys: frozenset[str] | set[str] | None = None,
    allow_empty_steps: bool = False,
    merge_defaults: bool = False,
    defaults: Mapping[str, Any] | None = None,
) -> Workflow:
    """Read and validate a workflow JSON file.

    The parent directory of ``path`` is attached as ``base_dir`` so relative
    file paths in steps resolve next to the workflow definition. When
    ``merge_defaults`` or ``defaults`` is supplied, the decoded object is
    merged over the default configuration before validation.
    """
    config_path = Path(path)
    try:
        raw = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config '{config_path}': {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"config '{config_path}' is not valid UTF-8: {exc}") from exc
    try:
        data = validate_json_syntax(raw, source=str(config_path))
    except ConfigError as exc:
        raise ConfigError(str(exc), reason=REASON_INVALID_JSON) from exc
    if merge_defaults or defaults is not None:
        data = merge_default_config(data, defaults=defaults)
    base_dir = config_path.resolve().parent
    return parse_workflow(
        data,
        source=str(config_path),
        base_dir=base_dir,
        known_keys=known_keys,
        allow_empty_steps=allow_empty_steps,
    )


def load_default_workflow(
    *,
    known_keys: frozenset[str] | set[str] | None = None,
    allow_empty_steps: bool = False,
) -> Workflow:
    """Load the bundled ``config/default.json`` workflow."""
    return load_workflow(
        DEFAULT_CONFIG_PATH,
        known_keys=known_keys,
        allow_empty_steps=allow_empty_steps,
    )
