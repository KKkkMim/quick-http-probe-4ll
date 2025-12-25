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

    def test_unregistered_action_in_precomputed_plan_raises(self) -> None:
        workflow = Workflow.from_dict(
            {"name": "custom", "steps": [{"id": "a", "action": "grep", "message": "x"}]}
        )
        # Construct a plan directly to bypass planner validation.
        from flowline.planner import StepPlan

        plan = ExecutionPlan(
            workflow_name="custom",
            steps=(StepPlan(0, workflow.steps[0], frozenset(), frozenset()),),
        )
        with self.assertRaises(RegistryError):
            SequentialExecutor(output=io.StringIO()).run(plan)

    def test_facade_exports_components(self) -> None:
        self.assertEqual(DEFAULT_MAX_READ_BYTES, 10 * 1024 * 1024)
        self.assertEqual(default_registry().actions(), ("assert", "echo", "read_file", "set", "write_file"))

    def test_context_error_is_step_execution_error(self) -> None:
        workflow = Workflow.from_dict(
            {"name": "bad", "steps": [{"id": "e", "action": "echo", "message": "{nope}"}]}
        )
        with self.assertRaises(ContextError) as ctx:
            run_workflow(workflow, output=io.StringIO())
        self.assertIsInstance(ctx.exception, StepExecutionError)
        self.assertEqual(ctx.exception.step_id, "e")

    def test_read_file_size_limit_raises_step_io_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "big.txt").write_text("x" * 32, encoding="utf-8")
            workflow = Workflow.from_dict(
                {
                    "name": "big",
                    "steps": [{"id": "r", "action": "read_file", "path": "big.txt", "key": "data"}],
                },
                base_dir=base,
            )
            with self.assertRaises(StepIOError) as ctx:
                run_workflow(workflow, output=io.StringIO(), max_read_bytes=8)
            self.assertIn("max_read_bytes", str(ctx.exception))

    def test_executor_rejects_invalid_max_read_bytes(self) -> None:
        with self.assertRaises(ValueError):
            SequentialExecutor(max_read_bytes=-1)

    def test_custom_registry_via_facade(self) -> None:
        registry = StepRegistry()
        registry.register("echo", lambda step, ctx: "custom")
        workflow = Workflow.from_dict(
            {"name": "x", "steps": [{"id": "s", "action": "echo", "message": "ignored"}]}
        )
        result = run_workflow(workflow, output=io.StringIO(), registry=registry)
        self.assertEqual(result.step_results[0].output, "custom")

    def test_execution_context_can_be_used_directly(self) -> None:
        context = ExecutionContext({"name": "Ada"})
        self.assertEqual(context.resolve("{name}", step_id="s", action="echo"), "Ada")
        context.set("greeting", "Hello, {name}")
        self.assertEqual(context.snapshot()["greeting"], "Hello, {name}")


if __name__ == "__main__":
    unittest.main()
