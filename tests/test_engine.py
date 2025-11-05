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


if __name__ == "__main__":
    unittest.main()
