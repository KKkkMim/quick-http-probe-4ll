"""Built-in step handlers for Flowline actions."""

from __future__ import annotations

from ..context import ExecutionContext
from ..errors import AssertionFailure, StepExecutionError, StepIOError
from ..models import Step


def handle_echo(step: Step, context: ExecutionContext) -> str:
    message = str(context.resolve(step.message, step_id=step.id, action=step.action))
    print(message, file=context.output)
    return message


def handle_set(step: Step, context: ExecutionContext) -> str:
    assert step.key is not None
    resolved = context.resolve(step.value, step_id=step.id, action=step.action)
    context.set(step.key, resolved)
    if context.verbose:
        print(f"[set] {step.key} = {resolved}", file=context.log_output)
    return str(resolved)


def handle_assert(step: Step, context: ExecutionContext) -> str:
    assert step.key is not None
    if not context.contains(step.key):
        raise AssertionFailure(step.id, f"context key '{step.key}' is not defined")
    actual = context.get(step.key, step_id=step.id, action=step.action)
    expected = context.resolve(step.expected, step_id=step.id, action=step.action)
    if actual != expected:
        raise AssertionFailure(
            step.id,
            f"expected {step.key} == {expected!r}, got {actual!r}",
        )
    summary = f"{step.key} == {actual!r}"
    if context.verbose:
        print(f"[assert] {summary}", file=context.log_output)
    return summary


def handle_read_file(step: Step, context: ExecutionContext) -> str:
    assert step.key is not None and step.path is not None
    path = context.resolve_path(step.path, step_id=step.id, action=step.action)
    try:
        size = path.stat().st_size
        if size > context.max_read_bytes:
            raise StepIOError(
                step.id,
                step.action,
                f"file '{path}' exceeds max_read_bytes ({context.max_read_bytes})",
            )
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise StepIOError(step.id, step.action, f"cannot read '{path}': {exc}") from exc
    context.set(step.key, content)
    if context.verbose:
        print(f"[read_file] {step.key} <- {path}", file=context.log_output)
    return content


def handle_write_file(step: Step, context: ExecutionContext) -> str:
    assert step.path is not None
    path = context.resolve_path(step.path, step_id=step.id, action=step.action)
    content = str(context.resolve(step.message, step_id=step.id, action=step.action))
    try:
        if path.parent and not path.parent.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise StepIOError(step.id, step.action, f"cannot write '{path}': {exc}") from exc
    if context.verbose:
        print(f"[write_file] {path} <- {content!r}", file=context.log_output)
    return content


__all__ = [
    "handle_assert",
    "handle_echo",
    "handle_read_file",
    "handle_set",
    "handle_write_file",
]
