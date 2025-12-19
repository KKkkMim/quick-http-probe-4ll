"""Lookup table mapping step actions to their handler callables."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from ..context import ExecutionContext
from ..errors import RegistryError
from ..models import Step
from .handlers import (
    handle_assert,
    handle_echo,
    handle_read_file,
    handle_set,
    handle_write_file,
)

StepHandler = Callable[[Step, ExecutionContext], str]


class StepRegistry:
    """Registry of step action names to handler functions.

    Handlers are stored by action name so the executor never branches on action
    strings directly. Custom actions can be registered on a private registry and
    passed to :class:`~flowline.executor.SequentialExecutor`.
    """

    def __init__(self, handlers: Mapping[str, StepHandler] | None = None) -> None:
        self._handlers: dict[str, StepHandler] = {}
        if handlers:
            for action, handler in handlers.items():
                self.register(action, handler)

    def register(
        self,
        action: str,
        handler: StepHandler,
        *,
        overwrite: bool = False,
    ) -> None:
        if not isinstance(action, str) or not action.strip():
            raise RegistryError("step action name must be a non-empty string")
        if not callable(handler):
            raise RegistryError(f"handler for action '{action}' must be callable")
        if action in self._handlers and not overwrite:
            raise RegistryError(f"step action '{action}' is already registered")
        self._handlers[action] = handler

    def get(self, action: str) -> StepHandler:
        try:
            return self._handlers[action]
        except KeyError:
            raise RegistryError(f"unsupported step action '{action}'") from None

    def supports(self, action: str) -> bool:
        return action in self._handlers

    def actions(self) -> tuple[str, ...]:
        return tuple(sorted(self._handlers))

    def copy(self) -> StepRegistry:
        return StepRegistry(self._handlers)


def default_registry() -> StepRegistry:
    """Build a registry populated with all built-in workflow actions."""
    return StepRegistry(
        {
            "echo": handle_echo,
            "set": handle_set,
            "assert": handle_assert,
            "read_file": handle_read_file,
            "write_file": handle_write_file,
        }
    )
