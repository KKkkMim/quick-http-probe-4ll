"""Thin compatibility facade over the planner, executor, and step registry.

The engine no longer implements step behavior itself: planning lives in
:mod:`flowline.planner`, execution state in :mod:`flowline.context`, action
dispatch in :mod:`flowline.steps.registry`, and step execution in
:mod:`flowline.executor`.
"""

from __future__ import annotations

from typing import Any, TextIO

from .context import DEFAULT_MAX_READ_BYTES
from .executor import SequentialExecutor
from .models import RunResult, Workflow
from .planner import ExecutionPlan, StepPlan, plan_workflow
from .steps.registry import StepRegistry, default_registry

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
