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

    The expression must start with ``vars`` and may be followed by dict keys
    (dot notation or bracket-quoted) and list indices. Returns an empty tuple
    for the bare ``${vars}`` root reference.
    """
    text = body.strip()
    if not text:
        raise ExpressionError(body, "expression body is empty")
    if text.startswith(("{", "}")) or "{" in text or "}" in text:
        raise ExpressionError(body, "nested or unbalanced braces are not allowed")
    match = _SEGMENT.match(text)
    if match is None:
        raise ExpressionError(body, "expression must start with an identifier")
    root = match.group(0)
    if root != ROOT:
        raise ExpressionError(body, f"unsupported root '{root}'; expected '{ROOT}'")
    rest = text[match.end():]
    segments: list[str | int] = []
    while rest:
        if rest.startswith("."):
            rest = rest[1:]
            key = _SEGMENT.match(rest)
            if key is None:
                raise ExpressionError(body, "expected an identifier after '.'")
            segments.append(key.group(0))
            rest = rest[key.end():]
        elif rest.startswith("["):
            quoted = _QUOTED.match(rest)
            if quoted is not None:
                key_text = quoted.group(2)
                if not key_text:
                    raise ExpressionError(body, "bracket key must not be empty")
                segments.append(key_text)
                rest = rest[quoted.end():]
                continue
            index = _INDEX.match(rest)
            if index is None:
                raise ExpressionError(body, "bracket segment must be an index or a quoted key")
            segments.append(int(index.group(1)))
            rest = rest[index.end():]
        else:
            raise ExpressionError(body, f"unexpected character {rest[0]!r} in path")
    return tuple(segments)


def expression_keys(value: Any) -> frozenset[str]:
    """Collect context root keys referenced by expressions in ``value``.

    Also includes legacy ``{key}`` placeholders so static validation behaves
    consistently for both syntaxes.
    """
    if isinstance(value, str):
        keys: set[str] = set()
        for match in EXPRESSION.finditer(value):
            try:
                segments = parse_expression(match.group(1))
            except ExpressionError:
                continue
            if segments:
                root = segments[0]
                if isinstance(root, str):
                    keys.add(root)
        # Legacy placeholders are handled by context.placeholder_keys.
        from .context import placeholder_keys

        keys.update(placeholder_keys(value))
        return frozenset(keys)
    if isinstance(value, list):
        return frozenset().union(*(expression_keys(item) for item in value)) if value else frozenset()
    if isinstance(value, dict):
        return frozenset().union(*(expression_keys(item) for item in value.values())) if value else frozenset()
    return frozenset()


def expression_segments(value: Any) -> tuple[tuple[str | int, ...], ...]:
    """Return parsed path segments for all valid expressions in ``value``."""
    if isinstance(value, str):
        paths: list[tuple[str | int, ...]] = []
        for match in EXPRESSION.finditer(value):
            try:
                paths.append(parse_expression(match.group(1)))
            except ExpressionError:
                continue
        return tuple(paths)
    if isinstance(value, list):
        result: list[tuple[str | int, ...]] = []
        for item in value:
            result.extend(expression_segments(item))
        return tuple(result)
    if isinstance(value, dict):
        result = []
        for item in value.values():
            result.extend(expression_segments(item))
        return tuple(result)
    return ()


