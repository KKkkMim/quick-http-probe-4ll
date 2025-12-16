"""Execution engine for planned Flowline workflows."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, TextIO

from .context import DEFAULT_MAX_READ_BYTES, ExecutionContext
from .errors import StepExecutionError
from .models import RunResult, StepResult, Workflow
from .planner import ExecutionPlan, plan_workflow
from .steps.registry import StepRegistry, default_registry


class SequentialExecutor:
    """Execute an :class:`~flowline.planner.ExecutionPlan` step by step.

    Action dispatch is delegated to a :class:`~flowline.steps.registry.StepRegistry`,
    while mutable state and I/O settings live in
    :class:`~flowline.context.ExecutionContext`.
    """

    def __init__(
        self,
        *,
        output: TextIO | None = None,
        log_output: TextIO | None = None,
        verbose: bool = False,
        max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
        registry: StepRegistry | None = None,
    ) -> None:
        if max_read_bytes <= 0:
            raise ValueError("max_read_bytes must be positive")
        self.output: TextIO = output if output is not None else sys.stdout
        self.log_output: TextIO = log_output if log_output is not None else sys.stderr
        self.verbose = verbose
        self.max_read_bytes = max_read_bytes
        self.registry = registry if registry is not None else default_registry()

    def run(
        self,
        workflow: Workflow | ExecutionPlan,
        *,
        initial_context: dict[str, Any] | None = None,
    ) -> RunResult:
        """Run a workflow (or a precomputed plan) and collect its results."""
        plan, base_dir, workflow_name = self._prepare(workflow, initial_context)
        context = ExecutionContext(
            initial_context,
            base_dir=base_dir,
            output=self.output,
            log_output=self.log_output,
            verbose=self.verbose,
            max_read_bytes=self.max_read_bytes,
        )
        results: list[StepResult] = []
        for step_plan in plan.steps:
            step = step_plan.step
            handler = self.registry.get(step.action)
            try:
                output = handler(step, context)
            except StepExecutionError:
                raise
            except Exception as exc:  # pragma: no cover - defensive guard for custom handlers
                raise StepExecutionError(step.id, step.action, str(exc)) from exc
            results.append(StepResult(step_id=step.id, action=step.action, output=output))
        return RunResult(
            workflow_name=workflow_name,
            step_results=tuple(results),
            context=context.snapshot(),
        )

    def _prepare(
        self,
        workflow: Workflow | ExecutionPlan,
        initial_context: dict[str, Any] | None,
    ) -> tuple[ExecutionPlan, Path | None, str]:
        if isinstance(workflow, ExecutionPlan):
            return workflow, workflow.base_dir, workflow.workflow_name
        plan = plan_workflow(
            workflow,
            registry=self.registry,
            known_keys=frozenset(initial_context or {}),
        )
        return plan, plan.base_dir, workflow.name
