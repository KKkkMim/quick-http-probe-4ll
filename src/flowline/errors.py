"""Exception hierarchy, stable error codes, and CLI exit status mapping.

All expected failures derive from :class:`FlowlineError`. Each exception class
carries a stable ``error_code`` string and a ``exit_code`` integer so library
callers and the CLI agree on a single error contract.
"""

from __future__ import annotations

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_USAGE = 2
EXIT_CONFIG = 3
EXIT_VALIDATION = 4
EXIT_PLANNING = 5
EXIT_EXECUTION = 6


class FlowlineError(Exception):
    """Base class for all expected Flowline failures."""

    error_code: str = "FLOWLINE_ERROR"
    exit_code: int = EXIT_UNEXPECTED

    def __init__(self, message: str, *, reason: str | None = None) -> None:
        self.reason: str = reason or self.error_code
        super().__init__(message)


class ConfigError(FlowlineError):
    """Raised when a configuration file cannot be read, decoded, or parsed as JSON."""

    error_code = "CONFIG_ERROR"
    exit_code = EXIT_CONFIG


class ValidationError(FlowlineError):
    """Raised when workflow or step data does not satisfy the schema or semantics."""

    error_code = "VALIDATION_ERROR"
    exit_code = EXIT_VALIDATION

    def __init__(
        self,
        message: str,
        *,
        reason: str | None = None,
        path: str = "$",
        step_id: str | None = None,
    ) -> None:
        self.path = path
        self.step_id = step_id
        super().__init__(message, reason=reason)


class PlanningError(FlowlineError):
    """Raised when a workflow cannot be turned into an execution plan."""

    error_code = "PLANNING_ERROR"
    exit_code = EXIT_PLANNING

    def __init__(self, reason: str, *, step_id: str | None = None) -> None:
        self.step_id = step_id
        message = (
            f"workflow planning failed: {reason}"
            if step_id is None
            else f"workflow planning failed at step '{step_id}': {reason}"
        )
        super().__init__(message, reason="PLAN_FAILED")


class RegistryError(FlowlineError):
    """Raised when a step action is unknown or cannot be registered."""

    error_code = "REGISTRY_ERROR"
    exit_code = EXIT_PLANNING


class StepExecutionError(FlowlineError):
    """Raised when a workflow step cannot be executed."""

    error_code = "STEP_EXECUTION_ERROR"
    exit_code = EXIT_EXECUTION

    def __init__(self, step_id: str, action: str, reason: str, *, error_code: str | None = None) -> None:
        self.step_id = step_id
        self.action = action
        if error_code is not None:
            self.error_code = error_code
        super().__init__(f"step '{step_id}' ({action}) failed: {reason}", reason=reason)


class ContextError(StepExecutionError):
    """Raised when a placeholder references a key missing from the context."""

    error_code = "CONTEXT_ERROR"

    def __init__(self, step_id: str, action: str, key: str) -> None:
        self.key = key
        super().__init__(step_id, action, f"unknown context key '{key}'")


class AssertionFailure(StepExecutionError):
    """Raised when an ``assert`` step does not hold."""

    error_code = "ASSERTION_FAILURE"

    def __init__(self, step_id: str, reason: str) -> None:
        super().__init__(step_id, "assert", reason)


class StepIOError(StepExecutionError):
    """Raised when a file step cannot read, write, or validate its target."""

    error_code = "STEP_IO_ERROR"


def exit_code_for(exc: BaseException) -> int:
    """Map an exception to the stable process exit status."""
    if isinstance(exc, FlowlineError):
        return exc.exit_code
    return EXIT_UNEXPECTED
