"""Sequential execution engine for Flowline workflows."""

from __future__ import annotations

import re
import sys
from typing import Any, TextIO

from .errors import StepExecutionError
from .models import RunResult, Step, StepResult, Workflow

_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _resolve(value: Any, context: dict[str, Any]) -> Any:
    """Substitute ``{key}`` placeholders in strings using the run context."""
    if not isinstance(value, str):
        return value

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in context:
            raise StepExecutionError("placeholder", "resolve", f"unknown context key '{key}'")
        return str(context[key])

    return _PLACEHOLDER.sub(replace, value)


class SequentialExecutor:
    """Execute workflow steps in declaration order, sharing a context dict."""

    def __init__(
        self,
        *,
        output: TextIO | None = None,
        log_output: TextIO | None = None,
        verbose: bool = False,
    ) -> None:
        self.output: TextIO = output if output is not None else sys.stdout
        self.log_output: TextIO = log_output if log_output is not None else sys.stderr
        self.verbose = verbose

    def run(self, workflow: Workflow, *, initial_context: dict[str, Any] | None = None) -> RunResult:
        context: dict[str, Any] = dict(initial_context) if initial_context else {}
        results: list[StepResult] = []
        for step in workflow.steps:
            output = self._execute_step(step, context)
            results.append(StepResult(step_id=step.id, action=step.action, output=output))
        return RunResult(workflow_name=workflow.name, step_results=tuple(results), context=context)
