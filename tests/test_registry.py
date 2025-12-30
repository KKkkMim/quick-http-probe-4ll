"""Unit tests for the step action registry and error hierarchy."""

from __future__ import annotations

import io
import unittest

from flowline.errors import (
    AssertionFailure,
    ConfigError,
    ContextError,
    FlowlineError,
    PlanningError,
    RegistryError,
    StepExecutionError,
    StepIOError,
    ValidationError,
)
from flowline.models import Step, Workflow
from flowline.steps.registry import StepRegistry, default_registry


class RegistryTests(unittest.TestCase):
    def test_default_registry_contains_all_builtin_actions(self) -> None:
        registry = default_registry()
        self.assertEqual(
            registry.actions(),
            ("assert", "echo", "read_file", "set", "write_file"),
        )
        for action in registry.actions():
            self.assertTrue(registry.supports(action))
            self.assertTrue(callable(registry.get(action)))

    def test_unknown_action_raises_registry_error(self) -> None:
        registry = default_registry()
        with self.assertRaises(RegistryError) as ctx:
            registry.get("shell")
        self.assertIn("shell", str(ctx.exception))

    def test_invalid_registration(self) -> None:
        registry = StepRegistry()
        with self.assertRaises(RegistryError):
            registry.register(" ", lambda step, ctx: "")
        with self.assertRaises(RegistryError):
            registry.register("echo", None)  # type: ignore[arg-type]

    def test_duplicate_registration_requires_overwrite(self) -> None:
        registry = default_registry()
        with self.assertRaises(RegistryError):
            registry.register("echo", lambda step, ctx: "override")
        registry.register("echo", lambda step, ctx: "override", overwrite=True)
        workflow = Workflow.from_dict(
            {"name": "custom", "steps": [{"id": "s", "action": "echo", "message": "ignored"}]}
        )
        from flowline.executor import SequentialExecutor

        result = SequentialExecutor(output=io.StringIO(), registry=registry).run(workflow)
        self.assertEqual(result.step_results[0].output, "override")
        self.assertEqual(default_registry().actions(), registry.actions())

    def test_copy_is_independent(self) -> None:
        original = default_registry()
        cloned = original.copy()
        cloned.register("custom", lambda step, ctx: "ok")
        self.assertTrue(cloned.supports("custom"))
        self.assertFalse(original.supports("custom"))

    def test_custom_action_in_executor(self) -> None:
        def shout(step: Step, ctx) -> str:
            return str(ctx.resolve(step.message, step_id=step.id, action=step.action)).upper()

        registry = default_registry()
        registry.register("shout", shout)
        workflow = Workflow.from_dict(
            {
                "name": "custom-action",
                "steps": [
                    {"id": "a", "action": "set", "key": "word", "value": "hi"},
                    {"id": "b", "action": "shout", "message": "{word}"},
                ],
            }
        )
        from flowline.executor import SequentialExecutor

        result = SequentialExecutor(output=io.StringIO(), registry=registry).run(workflow)
        self.assertEqual(result.step_results[1].output, "HI")


class ErrorHierarchyTests(unittest.TestCase):
    def test_all_errors_derive_from_flowline_error(self) -> None:
        for error_cls in (
            ConfigError,
            ValidationError,
            PlanningError,
            RegistryError,
            StepExecutionError,
            ContextError,
            AssertionFailure,
            StepIOError,
        ):
            with self.subTest(error=error_cls.__name__):
                self.assertTrue(issubclass(error_cls, FlowlineError))

    def test_step_error_subclasses_keep_step_metadata(self) -> None:
        context_error = ContextError("s1", "echo", "missing")
        self.assertEqual((context_error.step_id, context_error.action), ("s1", "echo"))
        self.assertEqual(context_error.key, "missing")
        self.assertIsInstance(context_error, StepExecutionError)

        io_error = StepIOError("s2", "read_file", "cannot read")
        self.assertEqual((io_error.step_id, io_error.action), ("s2", "read_file"))
        self.assertIn("cannot read", str(io_error))

        assertion = AssertionFailure("s3", "mismatch")
        self.assertEqual((assertion.step_id, assertion.action), ("s3", "assert"))

    def test_planning_error_message_includes_step_when_present(self) -> None:
        self.assertIn("step 's1'", str(PlanningError("bad", step_id="s1")))
        self.assertNotIn("step '", str(PlanningError("bad")))


if __name__ == "__main__":
    unittest.main()
