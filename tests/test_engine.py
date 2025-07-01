"""Unit tests for the sequential execution engine."""

from __future__ import annotations

import io
import unittest

from flowline.engine import SequentialExecutor, run_workflow
from flowline.errors import StepExecutionError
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
