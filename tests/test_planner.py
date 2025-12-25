"""Unit tests for workflow dependency planning."""

from __future__ import annotations

import unittest
from pathlib import Path

from flowline.errors import PlanningError
from flowline.models import Workflow
from flowline.planner import ExecutionPlan, StepPlan, plan_workflow
from flowline.steps.registry import StepRegistry


class PlannerTests(unittest.TestCase):
    def test_plan_records_reads_and_writes(self) -> None:
        workflow = Workflow.from_dict(
            {
                "name": "deps",
                "steps": [
                    {"id": "a", "action": "set", "key": "who", "value": "Ada"},
                    {"id": "b", "action": "echo", "message": "hi {who}"},
                    {"id": "c", "action": "set", "key": "note", "value": {"to": "{who}"}},
                ],
            }
        )
        plan = plan_workflow(workflow)
        self.assertIsInstance(plan, ExecutionPlan)
        self.assertEqual(plan.workflow_name, "deps")
        self.assertEqual(len(plan.steps), 3)
        self.assertEqual(plan.steps[0], StepPlan(0, workflow.steps[0], frozenset(), frozenset({"who"})))
        self.assertEqual(plan.steps[1].reads, frozenset({"who"}))
        self.assertEqual(plan.steps[1].writes, frozenset())
        self.assertEqual(plan.steps[1].dependencies, frozenset({"who"}))
        self.assertEqual(plan.steps[2].reads, frozenset({"who"}))
        self.assertEqual(plan.produces, frozenset({"who", "note"}))
        self.assertEqual(plan.required_keys, frozenset({"who"}))

    def test_required_keys_accounts_for_initial_context(self) -> None:
        workflow = Workflow.from_dict(
            {
                "name": "seeded",
                "steps": [{"id": "e", "action": "echo", "message": "{who} {extra}"}],
            }
        )
        plan = plan_workflow(workflow, known_keys={"who"})
        self.assertEqual(plan.required_keys, frozenset({"extra"}))
        self.assertEqual(plan.known_keys, frozenset({"who"}))

    def test_empty_plan(self) -> None:
        plan = plan_workflow(Workflow(name="empty", steps=[]))
        self.assertEqual(plan.steps, ())
        self.assertEqual(plan.produces, frozenset())
        self.assertEqual(plan.required_keys, frozenset())

    def test_strict_mode_flags_undefined_key_before_execution(self) -> None:
        workflow = Workflow.from_dict(
            {
                "name": "strict",
                "steps": [
                    {"id": "a", "action": "echo", "message": "{missing}"},
                ],
            }
        )
        with self.assertRaises(PlanningError) as ctx:
            plan_workflow(workflow, strict=True)
        self.assertEqual(ctx.exception.step_id, "a")
        self.assertIn("missing", str(ctx.exception))

    def test_strict_mode_accepts_prior_writes(self) -> None:
        workflow = Workflow.from_dict(
            {
                "name": "strict-ok",
                "steps": [
                    {"id": "a", "action": "set", "key": "x", "value": 1},
                    {"id": "b", "action": "assert", "key": "x", "expected": "{x}"},
                ],
            }
        )
        plan = plan_workflow(workflow, strict=True)
        self.assertEqual(plan.required_keys, frozenset())

    def test_strict_mode_detects_self_reference_without_prior_value(self) -> None:
        workflow = Workflow.from_dict(
            {
                "name": "self-ref",
                "steps": [{"id": "a", "action": "set", "key": "x", "value": "{x}"}],
            }
        )
        with self.assertRaises(PlanningError):
            plan_workflow(workflow, strict=True)

    def test_plan_checks_registry_support(self) -> None:
        workflow = Workflow.from_dict(
            {"name": "custom", "steps": [{"id": "a", "action": "echo", "message": "hi"}]}
        )
        empty = StepRegistry({})
        with self.assertRaises(PlanningError) as ctx:
            plan_workflow(workflow, registry=empty)
        self.assertEqual(ctx.exception.step_id, "a")
        self.assertIn("echo", str(ctx.exception))

    def test_plan_preserves_base_dir(self) -> None:
        base = Path("/tmp/workflows")
        workflow = Workflow.from_dict({"name": "files", "steps": []}, base_dir=base)
        self.assertEqual(plan_workflow(workflow).base_dir, base)


if __name__ == "__main__":
    unittest.main()
