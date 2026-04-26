"""Expression parsing and ``${vars.path}`` interpolation for Flowline.

Expressions are resolved from a nested context dictionary. A string that is
exactly one expression resolves to the original typed value; expressions
embedded inside longer strings are stringified. Literal ``{key}`` placeholders
remain supported for backward compatibility and share the same context lookup.

Expression syntax::

    ${vars.name}                  simple path
    ${vars.user.profile.email}    nested dict path
    ${vars.items[0].label}        list index (non-negative integer)
    ${vars.config["a.b"]}         quoted dict key (single or double quotes)

Invalid expressions (unbalanced braces, empty segments, negative or
non-integer indices, trailing dots, unauthorized roots) are rejected by
:func:`parse_expression` / :func:`validate_expressions` before execution.
"""

from __future__ import annotations

import re
from typing import Any

from .errors import ContextError, ValidationError

EXPRESSION = re.compile(r"\$\{([^{}]*)\}")
ROOT = "vars"
_SEGMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_INDEX = re.compile(r"\[(\d+)\]")
_QUOTED = re.compile(r"""\[(['"])(.*?)\1\]""")
REASON_INVALID_EXPRESSION = "INVALID_EXPRESSION"

# Fields of a step whose string contents may contain expressions or placeholders.
TEMPLATED_FIELDS = ("message", "value", "expected", "path")


class ExpressionError(ValueError):
    """Raised when an expression string cannot be parsed or resolved."""

    def __init__(self, expression: str, reason: str) -> None:
        self.expression = expression
        self.reason = reason
        super().__init__(f"invalid expression '${{{expression}}}': {reason}")


def parse_expression(body: str) -> tuple[str | int, ...]:
    """Parse the body of a ``${...}`` expression into path segments.
