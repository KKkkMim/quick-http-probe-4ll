"""Thin compatibility facade over the planner, executor, and step registry.

The engine no longer implements step behavior itself: planning lives in
:mod:`flowline.planner`, execution state in :mod:`flowline.context`, action
dispatch in :mod:`flowline.steps.registry`, and step execution in
:mod:`flowline.executor`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, TextIO

from .errors import AssertionFailure, StepExecutionError
from .models import RunResult, Step, StepResult, Workflow

_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
DEFAULT_MAX_READ_BYTES = 10 * 1024 * 1024


def _resolve(
    value: Any,
    context: dict[str, Any],
    *,
    step_id: str = "placeholder",
    action: str = "resolve",
) -> Any:
    """Substitute ``{key}`` placeholders in strings, lists and dicts using context."""
    if isinstance(value, str):
        full = _PLACEHOLDER.fullmatch(value)
        if full is not None:
            key = full.group(1)
            if key not in context:
                raise StepExecutionError(
                    step_id, action, f"unknown context key '{key}'"
                )
            return context[key]

        def replace(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in context:
                raise StepExecutionError(
                    step_id, action, f"unknown context key '{key}'"
                )
            return str(context[key])

        return _PLACEHOLDER.sub(replace, value)
    if isinstance(value, list):
        return [_resolve(item, context, step_id=step_id, action=action) for item in value]
    if isinstance(value, dict):
        return {
            k: _resolve(v, context, step_id=step_id, action=action)
            for k, v in value.items()
        }
    return value


def _resolve_path(
    raw_path: str,
    context: dict[str, Any],
    base_dir: Path | None,
    *,
    step_id: str,
    action: str,
) -> Path:
    """Resolve a (possibly templated) file path relative to the workflow directory."""
    resolved = _resolve(raw_path, context, step_id=step_id, action=action)
    if not isinstance(resolved, str) or not resolved.strip():
        raise StepExecutionError(step_id, action, "resolved file path is empty")
    path = Path(resolved)
    if not path.is_absolute() and base_dir is not None:
        path = base_dir / path
    return path


class SequentialExecutor:
    """Execute workflow steps in declaration order, sharing a context dict."""

    def __init__(
        self,
        *,
        output: TextIO | None = None,
        log_output: TextIO | None = None,
        verbose: bool = False,
        max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
    ) -> None:
        if max_read_bytes <= 0:
            raise ValueError("max_read_bytes must be positive")
        self.output: TextIO = output if output is not None else sys.stdout
        self.log_output: TextIO = log_output if log_output is not None else sys.stderr
        self.verbose = verbose
        self.max_read_bytes = max_read_bytes

    def run(self, workflow: Workflow, *, initial_context: dict[str, Any] | None = None) -> RunResult:
        context: dict[str, Any] = dict(initial_context) if initial_context else {}
        results: list[StepResult] = []
        for step in workflow.steps:
            output = self._execute_step(step, context, workflow.base_dir)
            results.append(StepResult(step_id=step.id, action=step.action, output=output))
        return RunResult(workflow_name=workflow.name, step_results=tuple(results), context=context)

    def _execute_step(
        self,
        step: Step,
        context: dict[str, Any],
        base_dir: Path | None = None,
    ) -> str:
        try:
            if step.action == "echo":
                message = str(_resolve(step.message, context, step_id=step.id, action=step.action))
                print(message, file=self.output)
                return message

            if step.action == "set":
                assert step.key is not None
                resolved = _resolve(step.value, context, step_id=step.id, action=step.action)
                context[step.key] = resolved
                if self.verbose:
                    print(f"[set] {step.key} = {resolved}", file=self.log_output)
                return str(resolved)

            if step.action == "assert":
                assert step.key is not None
                if step.key not in context:
                    raise AssertionFailure(step.id, f"context key '{step.key}' is not defined")
                actual = context[step.key]
                expected = _resolve(step.expected, context, step_id=step.id, action=step.action)
                if actual != expected:
                    raise AssertionFailure(
                        step.id,
                        f"expected {step.key} == {expected!r}, got {actual!r}",
                    )
                summary = f"{step.key} == {actual!r}"
                if self.verbose:
                    print(f"[assert] {summary}", file=self.log_output)
                return summary

            if step.action == "read_file":
                assert step.key is not None and step.path is not None
                path = _resolve_path(
                    step.path, context, base_dir, step_id=step.id, action=step.action
                )
                try:
                    size = path.stat().st_size
                    if size > self.max_read_bytes:
                        raise StepExecutionError(
                            step.id,
                            step.action,
                            f"file '{path}' exceeds max_read_bytes ({self.max_read_bytes})",
                        )
                    content = path.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError) as exc:
                    raise StepExecutionError(
                        step.id, step.action, f"cannot read '{path}': {exc}"
                    ) from exc
                context[step.key] = content
                if self.verbose:
                    print(f"[read_file] {step.key} <- {path}", file=self.log_output)
                return content

            if step.action == "write_file":
                assert step.path is not None
                path = _resolve_path(
                    step.path, context, base_dir, step_id=step.id, action=step.action
                )
                content = str(_resolve(step.message, context, step_id=step.id, action=step.action))
                try:
                    if path.parent and not path.parent.exists():
                        path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(content, encoding="utf-8")
                except OSError as exc:
                    raise StepExecutionError(
                        step.id, step.action, f"cannot write '{path}': {exc}"
                    ) from exc
                if self.verbose:
                    print(f"[write_file] {path} <- {content!r}", file=self.log_output)
                return content
        except StepExecutionError:
            raise
        except Exception as exc:  # pragma: no cover - defensive guard for custom streams
            raise StepExecutionError(step.id, step.action, str(exc)) from exc
        raise StepExecutionError(step.id, step.action, f"unsupported action '{step.action}'")


def run_workflow(
    workflow: Workflow,
    *,
    output: TextIO | None = None,
    log_output: TextIO | None = None,
    initial_context: dict[str, Any] | None = None,
    verbose: bool = False,
    max_read_bytes: int = DEFAULT_MAX_READ_BYTES,
) -> RunResult:
    """Convenience wrapper around :class:`SequentialExecutor`."""
    return SequentialExecutor(
        output=output,
        log_output=log_output,
        verbose=verbose,
        max_read_bytes=max_read_bytes,
    ).run(workflow, initial_context=initial_context)
