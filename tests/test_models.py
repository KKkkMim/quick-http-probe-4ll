"""Unit tests for workflow data models and validation."""

from __future__ import annotations

import unittest

from flowline.errors import ValidationError
from flowline.models import Step, Workflow


class StepTests(unittest.TestCase):
    def test_echo_step_from_dict(self) -> None:
        step = Step.from_dict({"id": "greet", "action": "echo", "message": "hi"})
        self.assertEqual(step.id, "greet")
        self.assertEqual(step.action, "echo")
        self.assertEqual(step.message, "hi")
        self.assertEqual(step.to_dict(), {"id": "greet", "action": "echo", "message": "hi"})

