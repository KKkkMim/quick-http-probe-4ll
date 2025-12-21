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
