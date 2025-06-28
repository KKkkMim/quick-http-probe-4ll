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
