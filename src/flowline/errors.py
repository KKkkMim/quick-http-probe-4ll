"""Exception hierarchy for Flowline.

All expected failures derive from :class:`FlowlineError` so callers (and the CLI)
can handle configuration, planning, registry, and execution failures uniformly.
"""

from __future__ import annotations


class FlowlineError(Exception):
    """Base class for all expected Flowline failures."""


class ConfigError(FlowlineError):
    """Raised when a configuration file cannot be read or parsed."""


class ValidationError(FlowlineError):
    """Raised when workflow or step data does not satisfy the schema."""


class StepExecutionError(FlowlineError):
    """Raised when a workflow step cannot be executed."""

    def __init__(self, step_id: str, action: str, reason: str) -> None:
        self.step_id = step_id
        self.action = action
        self.reason = reason
        super().__init__(f"step '{step_id}' ({action}) failed: {reason}")


class AssertionFailure(StepExecutionError):
    """Raised when an ``assert`` step does not hold."""

    def __init__(self, step_id: str, reason: str) -> None:
        super().__init__(step_id, "assert", reason)
