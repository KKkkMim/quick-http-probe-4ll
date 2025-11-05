"""Unit tests for the sequential execution engine."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path

from flowline.engine import SequentialExecutor, run_workflow
from flowline.errors import AssertionFailure, StepExecutionError
from flowline.models import Workflow


class EngineTests(unittest.TestCase):
    def test_echo_writes_message(self) -> None:
        out = io.StringIO()
        workflow = Workflow.from_dict(
            {"name": "echo", "steps": [{"id": "s1", "action": "echo", "message": "hello"}]}
        )
        result = run_workflow(workflow, output=out)
        self.assertEqual(out.getvalue(), "hello\n")
        self.assertEqual(len(result.step_results), 1)
        self.assertEqual(result.step_results[0].output, "hello")
        self.assertEqual(result.context, {})

    def test_set_and_echo_share_context(self) -> None:
        out = io.StringIO()
        workflow = Workflow.from_dict(
            {
                "name": "context",
                "steps": [
                    {"id": "a", "action": "set", "key": "who", "value": "world"},
                    {"id": "b", "action": "echo", "message": "hello, {who}!"},
                    {"id": "c", "action": "set", "key": "greeting", "value": "hi {who}"},
                ],
            }
        )
        result = run_workflow(workflow, output=out)
        self.assertEqual(out.getvalue(), "hello, world!\n")
        self.assertEqual(result.context, {"who": "world", "greeting": "hi world"})

    def test_initial_context_is_copied(self) -> None:
        initial = {"who": "Ada"}
        out = io.StringIO()
        workflow = Workflow.from_dict(
            {"name": "seed", "steps": [{"id": "e", "action": "echo", "message": "{who}"}]}
        )
        result = run_workflow(workflow, output=out, initial_context=initial)
        self.assertEqual(result.context, {"who": "Ada"})
        self.assertEqual(out.getvalue(), "Ada\n")
        initial["who"] = "changed"
        self.assertEqual(result.context["who"], "Ada")

    def test_non_string_values_are_preserved(self) -> None:
        workflow = Workflow.from_dict(
            {"name": "typed", "steps": [{"id": "n", "action": "set", "key": "count", "value": 42}]}
        )
        result = run_workflow(workflow, output=io.StringIO())
        self.assertEqual(result.context["count"], 42)
        self.assertEqual(result.step_results[0].output, "42")

    def test_placeholder_resolution_in_containers(self) -> None:
        workflow = Workflow.from_dict(
            {
                "name": "containers",
                "steps": [
                    {"id": "a", "action": "set", "key": "name", "value": "Ada"},
                    {"id": "b", "action": "set", "key": "payload", "value": {"who": "{name}", "items": ["{name}"]}},
                ],
            }
        )
        result = run_workflow(workflow, output=io.StringIO())
        self.assertEqual(result.context["payload"], {"who": "Ada", "items": ["Ada"]})

    def test_unknown_placeholder_raises_step_error(self) -> None:
        workflow = Workflow.from_dict(
            {"name": "bad", "steps": [{"id": "e", "action": "echo", "message": "{missing}"}]}
        )
        with self.assertRaises(StepExecutionError) as ctx:
            run_workflow(workflow, output=io.StringIO())
        self.assertIn("missing", str(ctx.exception))
        self.assertEqual(ctx.exception.step_id, "e")
        self.assertEqual(ctx.exception.action, "echo")

    def test_steps_run_in_order_until_failure(self) -> None:
        out = io.StringIO()
        workflow = Workflow.from_dict(
            {
                "name": "order",
                "steps": [
                    {"id": "first", "action": "echo", "message": "one"},
                    {"id": "second", "action": "echo", "message": "{undefined}"},
                    {"id": "third", "action": "echo", "message": "three"},
                ],
            }
        )
        with self.assertRaises(StepExecutionError):
            SequentialExecutor(output=out).run(workflow)
        self.assertEqual(out.getvalue(), "one\n")

    def test_verbose_logs_to_log_output(self) -> None:
        out, log = io.StringIO(), io.StringIO()
        workflow = Workflow.from_dict(
            {"name": "v", "steps": [{"id": "s", "action": "set", "key": "k", "value": "v"}]}
        )
        result = run_workflow(workflow, output=out, log_output=log, verbose=True)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("[set] k = v", log.getvalue())
        self.assertEqual(result.context, {"k": "v"})

    def test_result_to_dict(self) -> None:
        workflow = Workflow.from_dict(
            {"name": "d", "steps": [{"id": "s", "action": "echo", "message": "x"}]}
        )
        result = run_workflow(workflow, output=io.StringIO())
        self.assertEqual(
            result.to_dict(),
            {
                "workflow_name": "d",
                "step_results": [{"step_id": "s", "action": "echo", "output": "x"}],
                "context": {},
            },
        )

    def test_empty_workflow(self) -> None:
        result = run_workflow(Workflow(name="empty", steps=[]), output=io.StringIO())
        self.assertEqual(result.step_results, ())

    def test_assert_success_and_failure(self) -> None:
        workflow = Workflow.from_dict(
            {
                "name": "checks",
                "steps": [
                    {"id": "a", "action": "set", "key": "answer", "value": 42},
                    {"id": "b", "action": "assert", "key": "answer", "expected": 42},
                    {"id": "c", "action": "set", "key": "target", "value": 42},
                    {"id": "d", "action": "assert", "key": "answer", "expected": "{target}"},
                ],
            }
        )
        result = run_workflow(workflow, output=io.StringIO(), verbose=True)
        self.assertEqual(len(result.step_results), 4)
        self.assertIn("answer == 42", result.step_results[1].output)

        bad = Workflow.from_dict(
            {
                "name": "bad-check",
                "steps": [
                    {"id": "a", "action": "set", "key": "x", "value": 1},
                    {"id": "b", "action": "assert", "key": "x", "expected": 2},
                ],
            }
        )
        with self.assertRaises(AssertionFailure) as ctx:
            run_workflow(bad, output=io.StringIO())
        self.assertEqual(ctx.exception.step_id, "b")
        self.assertIn("expected x == 2, got 1", str(ctx.exception))

    def test_assert_undefined_key_fails(self) -> None:
        workflow = Workflow.from_dict(
            {"name": "missing", "steps": [{"id": "b", "action": "assert", "key": "x", "expected": 1}]}
        )
        with self.assertRaises(AssertionFailure) as ctx:
            run_workflow(workflow, output=io.StringIO())
        self.assertIn("not defined", str(ctx.exception))

    def test_write_and_read_file_with_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workflow = Workflow.from_dict(
                {
                    "name": "files",
                    "steps": [
                        {"id": "a", "action": "set", "key": "name", "value": "Ada"},
                        {
                            "id": "w",
                            "action": "write_file",
                            "path": "nested/out.txt",
                            "message": "Hello, {name}!",
                        },
                        {"id": "r", "action": "read_file", "path": "nested/out.txt", "key": "content"},
                        {"id": "c", "action": "assert", "key": "content", "expected": "Hello, Ada!"},
                    ],
                },
                base_dir=base,
            )
            result = run_workflow(workflow, output=io.StringIO(), verbose=True)
            self.assertEqual(result.context["content"], "Hello, Ada!")
            self.assertEqual((base / "nested" / "out.txt").read_text(encoding="utf-8"), "Hello, Ada!")

    def test_file_path_from_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workflow = Workflow.from_dict(
                {
                    "name": "dynamic-path",
                    "steps": [
                        {"id": "a", "action": "set", "key": "fname", "value": "data.json"},
                        {"id": "w", "action": "write_file", "path": "{fname}", "message": '{"ok": true}'},
                        {"id": "r", "action": "read_file", "path": "{fname}", "key": "raw"},
                    ],
                },
                base_dir=base,
            )
            result = run_workflow(workflow, output=io.StringIO())
            self.assertEqual(json.loads(result.context["raw"]), {"ok": True})

    def test_read_file_missing_raises_step_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workflow = Workflow.from_dict(
                {
                    "name": "missing-file",
                    "steps": [
                        {"id": "r", "action": "read_file", "path": "nope.txt", "key": "data"}
                    ],
                },
                base_dir=Path(tmp),
            )
            with self.assertRaises(StepExecutionError) as ctx:
                run_workflow(workflow, output=io.StringIO())
            self.assertEqual(ctx.exception.action, "read_file")
            self.assertIn("cannot read", str(ctx.exception))

    def test_read_file_enforces_size_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.txt"
            path.write_text("x" * 50, encoding="utf-8")
            workflow = Workflow.from_dict(
                {
                    "name": "big",
                    "steps": [{"id": "r", "action": "read_file", "path": "big.txt", "key": "data"}],
                },
                base_dir=Path(tmp),
            )
            with self.assertRaises(StepExecutionError) as ctx:
                run_workflow(workflow, output=io.StringIO(), max_read_bytes=10)
            self.assertIn("max_read_bytes", str(ctx.exception))
            with self.assertRaises(ValueError):
                SequentialExecutor(max_read_bytes=0)

    def test_write_file_to_existing_directory_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workflow = Workflow.from_dict(
                {
                    "name": "dir-target",
                    "steps": [{"id": "w", "action": "write_file", "path": ".", "message": "hi"}],
                },
                base_dir=Path(tmp),
            )
            with self.assertRaises(StepExecutionError) as ctx:
                run_workflow(workflow, output=io.StringIO())
            self.assertIn("cannot write", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
