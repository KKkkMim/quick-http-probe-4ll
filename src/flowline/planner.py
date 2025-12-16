"""Dependency planning for Flowline workflows.

The planner inspects a :class:`~flowline.models.Workflow` before execution and
produces an immutable :class:`ExecutionPlan`: an ordered list of step plans with
the context keys each step reads and writes, plus the set of keys produced by the
workflow. This keeps static dependency analysis separate from execution state.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .context import placeholder_keys
from .errors import PlanningError
from .models import Step, Workflow
from .steps.registry import StepRegistry, default_registry

# Fields whose string contents are resolved against the context at run time.
_TEMPLATED_FIELDS = ("message", "value", "expected", "path")


@dataclass(frozen=True)
class StepPlan:
    """Static analysis of a single step."""

    index: int
    step: Step
    reads: frozenset[str]
    writes: frozenset[str]

    @property
    def dependencies(self) -> frozenset[str]:
        """Context keys that must exist before this step can run."""
        return self.reads - self.writes


@dataclass(frozen=True)
class ExecutionPlan:
    """Ordered, validated execution plan for a workflow."""

    workflow_name: str
    steps: tuple[StepPlan, ...]
    known_keys: frozenset[str] = frozenset()
    base_dir: Path | None = None

    @property
    def produces(self) -> frozenset[str]:
        """Context keys written by at least one step in this plan."""
        return frozenset().union(*(item.writes for item in self.steps)) if self.steps else frozenset()

    @property
    def required_keys(self) -> frozenset[str]:
        """Context keys that must be supplied in the initial context."""
        available = set(self.known_keys)
        required: set[str] = set()
        for item in self.steps:
            missing = item.dependencies - available
            required.update(missing)
            available.update(item.writes)
        return frozenset(required)


def _step_reads(step: Step) -> frozenset[str]:
    keys: set[str] = set()
    for field_name in _TEMPLATED_FIELDS:
        keys.update(placeholder_keys(getattr(step, field_name)))
    return frozenset(keys)


def _step_writes(step: Step) -> frozenset[str]:
    return frozenset({step.key}) if step.key is not None else frozenset()


def plan_workflow(
    workflow: Workflow,
    *,
    registry: StepRegistry | None = None,
    known_keys: frozenset[str] | set[str] | None = None,
    strict: bool = False,
) -> ExecutionPlan:
    """Analyze ``workflow`` and build its execution plan.

    Every action is checked against ``registry`` (the built-in registry by
    default). With ``strict=True``, a step that reads a context key which is
    neither initialized nor written by an earlier step raises
    :class:`~flowline.errors.PlanningError` before any step executes.
    """
    actions = registry if registry is not None else default_registry()
    initial_keys = frozenset(known_keys) if known_keys is not None else frozenset()
    plans: list[StepPlan] = []
    available = set(initial_keys)
    for index, step in enumerate(workflow.steps):
        if not actions.supports(step.action):
            raise PlanningError(
                f"unsupported action '{step.action}'",
                step_id=step.id,
            )
        reads = _step_reads(step)
        writes = _step_writes(step)
        if strict:
            missing = reads - available
            if missing:
                raise PlanningError(
                    f"undefined context key(s): {', '.join(sorted(missing))}",
                    step_id=step.id,
                )
        plans.append(StepPlan(index=index, step=step, reads=reads, writes=writes))
        available.update(writes)
    return ExecutionPlan(
        workflow_name=workflow.name,
        steps=tuple(plans),
        known_keys=initial_keys,
        base_dir=workflow.base_dir,
    )
