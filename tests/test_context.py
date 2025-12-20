"""Unit tests for execution context and placeholder resolution."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from flowline.context import ExecutionContext, placeholder_keys, resolve_path, resolve_placeholders
from flowline.errors import ContextError, StepExecutionError


class ContextTests(unittest.TestCase):
    def test_placeholder_keys_in_nested_structures(self) -> None:
        value = {"a": "{first}", "b": ["{second}", "plain {first}"], "c": 42}
        self.assertEqual(placeholder_keys(value), frozenset({"first", "second"}))
        self.assertEqual(placeholder_keys("no keys"), frozenset())
        self.assertEqual(placeholder_keys([]), frozenset())

    def test_full_placeholder_preserves_type(self) -> None:
        context = {"count": 7, "flag": False}
        self.assertEqual(resolve_placeholders("{count}", context), 7)
        self.assertIs(resolve_placeholders("{flag}", context), False)
        self.assertEqual(resolve_placeholders("n={count}", context), "n=7")

    def test_nested_containers_are_resolved(self) -> None:
        context = {"name": "Ada"}
        resolved = resolve_placeholders({"who": "{name}", "list": ["{name}"]}, context)
        self.assertEqual(resolved, {"who": "Ada", "list": ["Ada"]})

    def test_missing_key_raises_context_error(self) -> None:
        with self.assertRaises(ContextError) as ctx:
            resolve_placeholders("{missing}", {}, step_id="s1", action="echo")
        self.assertEqual(ctx.exception.step_id, "s1")
        self.assertEqual(ctx.exception.action, "echo")
        self.assertEqual(ctx.exception.key, "missing")
        self.assertIn("unknown context key 'missing'", str(ctx.exception))
        self.assertIsInstance(ctx.exception, StepExecutionError)

    def test_context_snapshot_is_isolated(self) -> None:
        initial = {"a": 1}
        context = ExecutionContext(initial)
        self.assertEqual(context.snapshot(), {"a": 1})
        context.set("b", 2)
        self.assertEqual(initial, {"a": 1})
        self.assertEqual(context.snapshot(), {"a": 2})
        self.assertTrue(context.contains("a"))
        self.assertEqual(context.get("a"), 1)

    def test_context_get_missing_raises_context_error(self) -> None:
        context = ExecutionContext()
        with self.assertRaises(ContextError):
            context.get("nope", step_id="s", action="assert")

    def test_context_rejects_non_positive_max_read_bytes(self) -> None:
        with self.assertRaises(ValueError):
            ExecutionContext(max_read_bytes=0)

    def test_resolve_path_relative_to_base_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            context = ExecutionContext({"name": "file.txt"}, base_dir=base)
            self.assertEqual(
                context.resolve_path("{name}", step_id="r", action="read_file"),
                base / "file.txt",
            )

    def test_resolve_path_rejects_blank_result(self) -> None:
        context = ExecutionContext({"blank": "  "})
        with self.assertRaises(StepExecutionError) as ctx:
            context.resolve_path("{blank}", step_id="r", action="read_file")
        self.assertIn("empty", str(ctx.exception))

    def test_resolve_path_without_base_dir(self) -> None:
        context = ExecutionContext()
        self.assertEqual(
            resolve_path("/abs/out.txt", {}, None, step_id="w", action="write_file"),
            Path("/abs/out.txt"),
        )

    def test_custom_streams_are_used(self) -> None:
        out, log = io.StringIO(), io.StringIO()
        context = ExecutionContext(output=out, log_output=log)
        print("hi", file=context.output)
        print("log", file=context.log_output)
        self.assertEqual(out.getvalue(), "hi\n")
        self.assertEqual(log.getvalue(), "log\n")


if __name__ == "__main__":
    unittest.main()
