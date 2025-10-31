"""Unit tests for JSON configuration loading."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from flowline.config import load_default_workflow, load_workflow, parse_workflow
from flowline.errors import ConfigError, ValidationError


class ConfigTests(unittest.TestCase):
    def test_load_default_workflow(self) -> None:
        workflow = load_default_workflow()
        self.assertEqual(workflow.name, "default")
        self.assertEqual(len(workflow.steps), 1)
        self.assertEqual(workflow.steps[0].message, "Hello from flowline!")

    def test_load_workflow_from_temp_file(self) -> None:
        data = {
            "name": "custom",
            "steps": [{"id": "s1", "action": "echo", "message": "ok"}],
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "workflow.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            workflow = load_workflow(path)
            self.assertEqual(workflow.to_dict(), data)

    def test_missing_file_raises_config_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing.json"
            with self.assertRaises(ConfigError):
                load_workflow(path)

    def test_invalid_json_raises_config_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_workflow(path)

    def test_invalid_schema_raises_validation_error_with_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.json"
            path.write_text('{"name": "x", "steps": [{"id": "s", "action": "noop"}]}', encoding="utf-8")
            with self.assertRaises(ValidationError) as ctx:
                load_workflow(path)
            self.assertIn(str(path), str(ctx.exception))

    def test_parse_workflow_accepts_decoded_object(self) -> None:
        workflow = parse_workflow({"name": "inline", "steps": []})
        self.assertEqual(workflow.name, "inline")
        self.assertIsNone(workflow.base_dir)

    def test_load_workflow_attaches_base_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "flow.json"
            path.write_text('{"name": "x", "steps": []}', encoding="utf-8")
            workflow = load_workflow(path)
            self.assertEqual(workflow.base_dir, path.resolve().parent)

    def test_non_utf8_config_raises_config_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad-utf8.json"
            path.write_bytes(b'{"name": "\xff"}')
            with self.assertRaises(ConfigError):
                load_workflow(path)


if __name__ == "__main__":
    unittest.main()
