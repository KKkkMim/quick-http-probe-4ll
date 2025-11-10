"""Flowline: a zero-dependency, config-driven workflow runner."""

from __future__ import annotations

from .config import load_default_workflow, load_workflow
from .context import ExecutionContext
from .engine import SequentialExecutor, run_workflow
from .errors import ConfigError, FlowlineError, StepExecutionError, ValidationError
from .models import RunResult, Step, StepResult, Workflow

__version__ = "0.1.0"

__all__ = [
    "ConfigError",
    "FlowlineError",
    "RunResult",
    "SequentialExecutor",
    "Step",
    "StepExecutionError",
    "StepResult",
    "ValidationError",
    "Workflow",
    "__version__",
    "load_default_workflow",
    "load_workflow",
    "run_workflow",
]
