"""Flowline: a zero-dependency, config-driven workflow runner."""

from __future__ import annotations

from .config import load_default_workflow, load_workflow
from .context import ExecutionContext
from .engine import SequentialExecutor, run_workflow
from .errors import (
    EXIT_CONFIG,
    EXIT_EXECUTION,
    EXIT_OK,
    EXIT_PLANNING,
    EXIT_UNEXPECTED,
    EXIT_USAGE,
    EXIT_VALIDATION,
    AssertionFailure,
    ConfigError,
    ContextError,
    FlowlineError,
    PlanningError,
    RegistryError,
    StepExecutionError,
    StepIOError,
    ValidationError,
    exit_code_for,
)
from .executor import SequentialExecutor as Executor
from .models import RunResult, Step, StepResult, Workflow
from .planner import ExecutionPlan, StepPlan, plan_workflow
from .steps.registry import StepRegistry, default_registry
from .validation import check_path_safety, validate_data, validate_json_syntax, validate_workflow

__version__ = "0.1.0"

__all__ = [
    "EXIT_CONFIG",
    "EXIT_EXECUTION",
    "EXIT_OK",
    "EXIT_PLANNING",
    "EXIT_UNEXPECTED",
    "EXIT_USAGE",
    "EXIT_VALIDATION",
    "AssertionFailure",
    "ConfigError",
    "ContextError",
    "ExecutionContext",
    "ExecutionPlan",
    "Executor",
    "FlowlineError",
    "PlanningError",
    "RegistryError",
    "RunResult",
    "SequentialExecutor",
    "Step",
    "StepExecutionError",
    "StepIOError",
    "StepPlan",
    "StepRegistry",
    "StepResult",
    "ValidationError",
    "Workflow",
    "__version__",
    "check_path_safety",
    "default_registry",
    "exit_code_for",
    "load_default_workflow",
    "load_workflow",
    "plan_workflow",
    "run_workflow",
    "validate_data",
    "validate_json_syntax",
    "validate_workflow",
]
