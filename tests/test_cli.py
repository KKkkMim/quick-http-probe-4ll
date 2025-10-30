"""Unit tests for the command-line interface."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from flowline.cli import main


@contextlib.contextmanager
def captured_output() -> tuple[io.StringIO, io.StringIO]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        yield out, err


class CliTests(unittest.TestCase):
    def test_default_config(self) -> None:
        with captured_output() as (out, err):
            code = main([])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), "Hello from flowline!\n")
        self.assertEqual(err.getvalue(), "")

    def test_example_config(self) -> None:
        with captured_output() as (out, err):
            code = main(["--config", "examples/hello.json"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), "Hello, flowline!\n")
        self.assertEqual(err.getvalue(), "")

    def test_json_output(self) -> None:
        with captured_output() as (out, err):
            code = main(["--config", "examples/hello.json", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["workflow_name"], "hello-context")
        self.assertEqual(len(payload["step_results"]), 3)
        self.assertEqual(payload["context"]["greeting"], "Hello")

    def test_verbose_writes_summary_to_stderr(self) -> None:
        with captured_output() as (out, err):
            code = main(["-v"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), "Hello from flowline!\n")
        self.assertIn("[greet] echo: Hello from flowline!", err.getvalue())
        self.assertIn("completed: 1 step(s)", err.getvalue())

    def test_missing_config_returns_error(self) -> None:
        with captured_output() as (out, err):
            code = main(["--config", "does-not-exist.json"])
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("error:", err.getvalue())

    def test_invalid_workflow_returns_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"name": "x", "steps": [{"id": "s", "action": "??"}]}', encoding="utf-8")
            with captured_output() as (out, err):
                code = main(["-c", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("error:", err.getvalue())

    def test_full_workflow_via_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            data = {
                "name": "cli-full",
                "steps": [
                    {"id": "a", "action": "set", "key": "msg", "value": "saved"},
                    {"id": "b", "action": "write_file", "path": "note.txt", "message": "{msg}"},
                    {"id": "c", "action": "read_file", "path": "note.txt", "key": "loaded"},
                    {"id": "d", "action": "assert", "key": "loaded", "expected": "saved"},
                    {"id": "e", "action": "echo", "message": "result: {loaded}"},
                ],
            }
            cfg = base / "workflow.json"
            cfg.write_text(json.dumps(data), encoding="utf-8")
            with captured_output() as (out, err):
                code = main(["-c", str(cfg)])
            self.assertEqual(code, 0)
            self.assertEqual(out.getvalue(), "result: saved\n")
            self.assertEqual(err.getvalue(), "")
            self.assertEqual((base / "note.txt").read_text(encoding="utf-8"), "saved")

            with captured_output() as (out, err):
                code = main(["-c", str(cfg), "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(len(payload["step_results"]), 5)
            self.assertEqual(payload["context"]["loaded"], "saved")

    def test_assert_failure_returns_step_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fail.json"
            path.write_text(
                json.dumps(
                    {
                        "name": "fail",
                        "steps": [
                            {"id": "a", "action": "set", "key": "x", "value": 1},
                            {"id": "b", "action": "assert", "key": "x", "expected": 2},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            with captured_output() as (out, err):
                code = main(["-c", str(path), "--json"])
            self.assertEqual(code, 1)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("step 'b' (assert) failed", err.getvalue())

    def test_version_flag(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            with captured_output() as (out, _):
                main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("0.1.0", out.getvalue())


if __name__ == "__main__":
    unittest.main()
