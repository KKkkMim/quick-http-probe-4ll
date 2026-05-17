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


def parse_workflow(
    data: Any,
    *,
    source: str = "<memory>",
    base_dir: Path | None = None,
    known_keys: frozenset[str] | set[str] | None = None,
) -> Workflow:
    """Validate a decoded JSON object against the schema and build a :class:`Workflow`."""
    validate_data(data, base_dir=base_dir, known_keys=known_keys)
    try:
        return Workflow.from_dict(data, base_dir=base_dir)
    except ValidationError as exc:
        raise ValidationError(
            f"invalid workflow in {source}: {exc}",
            reason=exc.reason,
            path=exc.path,
            step_id=exc.step_id,
        ) from exc


def load_workflow(path: str | Path, *, known_keys: frozenset[str] | set[str] | None = None) -> Workflow:
    """Read and validate a workflow JSON file.

    The parent directory of ``path`` is attached as ``base_dir`` so relative
    file paths in steps resolve next to the workflow definition.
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
    base_dir = config_path.resolve().parent
    validate_data(data, base_dir=base_dir, known_keys=known_keys)
    return parse_workflow(
        data,
        source=str(config_path),
        base_dir=base_dir,
        known_keys=known_keys,
    )


def load_default_workflow() -> Workflow:
    """Load the bundled ``config/default.json`` workflow."""
    return load_workflow(DEFAULT_CONFIG_PATH)
