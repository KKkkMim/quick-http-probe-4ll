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
