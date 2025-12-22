"""Unit tests for the executor, plan execution, and facade boundaries."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from flowline import ExecutionContext, ExecutionPlan, SequentialExecutor, plan_workflow, run_workflow
from flowline.engine import DEFAULT_MAX_READ_BYTES, default_registry
from flowline.errors import ContextError, RegistryError, StepExecutionError, StepIOError
from flowline.models import Workflow
from flowline.steps.registry import StepRegistry


class ExecutorTests(unittest.TestCase):
    def test_execute_precomputed_plan(self) -> None:
        workflow = Workflow.from_dict(
            {
                "name": "plan",
                "steps": [
                    {"id": "a", "action": "set", "key": "who", "value": "Ada"},
                    {"id": "b", "action": "echo", "message": "Hi, {who}"},
                ],
            }
        )
        plan = plan_workflow(workflow)
        out = io.StringIO()
        result = SequentialExecutor(output=out).run(plan)
        self.assertEqual(out.getvalue(), "Hi, Ada\n")
        self.assertEqual(result.context, {"who": "Ada"})
        self.assertEqual(len(result.step_results), 2)

    def test_plan_retains_base_dir_for_file_steps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            workflow = Workflow.from_dict(
                {
                    "name": "files",
                    "steps": [{"id": "w", "action": "write_file", "path": "n.txt", "message": "ok"}],
                },
                base_dir=base,
            )
            plan = plan_workflow(workflow)
            SequentialExecutor(output=io.StringIO()).run(plan)
            self.assertEqual((base / "n.txt").read_text(encoding="utf-8"), "ok")
