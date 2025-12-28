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

