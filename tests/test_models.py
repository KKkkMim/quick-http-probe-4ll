"""Unit tests for workflow data models and validation."""

from __future__ import annotations

import unittest
from pathlib import Path

from flowline.errors import ValidationError
from flowline.models import SUPPORTED_ACTIONS, Step, Workflow


class StepTests(unittest.TestCase):
    def test_echo_step_from_dict(self) -> None:
        step = Step.from_dict({"id": "greet", "action": "echo", "message": "hi"})
        self.assertEqual(step.id, "greet")
        self.assertEqual(step.action, "echo")
        self.assertEqual(step.message, "hi")
        self.assertEqual(step.to_dict(), {"id": "greet", "action": "echo", "message": "hi"})

    def test_set_step_from_dict(self) -> None:
        step = Step.from_dict({"id": "assign", "action": "set", "key": "name", "value": "Ada"})
        self.assertEqual(step.key, "name")
        self.assertEqual(step.value, "Ada")
        self.assertEqual(
            step.to_dict(),
            {"id": "assign", "action": "set", "key": "name", "value": "Ada"},
        )

    def test_all_supported_actions_declared(self) -> None:
        self.assertEqual(
            SUPPORTED_ACTIONS,
            frozenset({"echo", "set", "assert", "read_file", "write_file"}),
        )

    def test_assert_step_round_trip(self) -> None:
        data = {"id": "check", "action": "assert", "key": "count", "expected": 3}
        step = Step.from_dict(data)
        self.assertEqual(step.to_dict(), data)

    def test_assert_step_requires_expected(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            Step.from_dict({"id": "check", "action": "assert", "key": "count"})
        self.assertIn("expected", str(ctx.exception))

    def test_read_file_step_round_trip(self) -> None:
        data = {"id": "load", "action": "read_file", "path": "data.txt", "key": "text"}
        step = Step.from_dict(data)
        self.assertEqual(step.to_dict(), data)

    def test_write_file_step_round_trip(self) -> None:
        data = {"id": "save", "action": "write_file", "path": "out.txt", "message": "bye"}
        step = Step.from_dict(data)
        self.assertEqual(step.to_dict(), data)

    def test_rejects_missing_or_blank_id(self) -> None:
        for data in ({"action": "echo"}, {"id": "  ", "action": "echo"}, {"id": 3, "action": "echo"}):
            with self.subTest(data=data):
                with self.assertRaises(ValidationError):
                    Step.from_dict(data)

    def test_rejects_unsupported_action(self) -> None:
        with self.assertRaises(ValidationError):
            Step.from_dict({"id": "s", "action": "shell"})

    def test_rejects_non_object_step(self) -> None:
        with self.assertRaises(ValidationError):
            Step.from_dict(["echo"])

    def test_rejects_unknown_fields(self) -> None:
        with self.assertRaises(ValidationError):
            Step.from_dict({"id": "s", "action": "echo", "message": "hi", "extra": 1})

    def test_rejects_non_string_echo_and_write_message(self) -> None:
        for action in ("echo", "write_file"):
            with self.subTest(action=action):
                data = {"id": "s", "action": action, "message": 123}
                if action == "write_file":
                    data["path"] = "out.txt"
                with self.assertRaises(ValidationError):
                    Step.from_dict(data)

    def test_rejects_missing_set_assert_read_keys(self) -> None:
        cases = [
            {"id": "s", "action": "set", "value": "x"},
            {"id": "s", "action": "assert", "expected": "x"},
            {"id": "s", "action": "read_file", "path": "in.txt"},
            {"id": "s", "action": "set", "key": " ", "value": "x"},
        ]
        for data in cases:
            with self.subTest(data=data):
                with self.assertRaises(ValidationError):
                    Step.from_dict(data)

    def test_rejects_missing_file_paths(self) -> None:
        cases = [
            {"id": "s", "action": "read_file", "key": "text"},
            {"id": "s", "action": "write_file", "message": "hi"},
            {"id": "s", "action": "read_file", "key": "text", "path": "  "},
        ]
        for data in cases:
            with self.subTest(data=data):
                with self.assertRaises(ValidationError):
                    Step.from_dict(data)


class WorkflowTests(unittest.TestCase):
    def test_from_dict_round_trip(self) -> None:
        data = {
            "name": "demo",
            "steps": [
                {"id": "a", "action": "set", "key": "x", "value": 1},
                {"id": "b", "action": "echo", "message": "{x}"},
            ],
        }
        workflow = Workflow.from_dict(data)
        self.assertEqual(workflow.name, "demo")
        self.assertEqual(len(workflow.steps), 2)
        self.assertEqual(workflow.to_dict(), data)

    def test_all_actions_round_trip(self) -> None:
        data = {
            "name": "all",
            "steps": [
                {"id": "a", "action": "set", "key": "x", "value": "ok"},
                {"id": "b", "action": "assert", "key": "x", "expected": "ok"},
                {"id": "c", "action": "write_file", "path": "out.txt", "message": "{x}"},
                {"id": "d", "action": "read_file", "path": "out.txt", "key": "back"},
                {"id": "e", "action": "echo", "message": "{back}"},
            ],
        }
        workflow = Workflow.from_dict(data)
        self.assertEqual(workflow.to_dict(), data)

    def test_base_dir_is_accepted_and_not_serialized(self) -> None:
        base = Path("/tmp/flows")
        workflow = Workflow.from_dict({"name": "x", "steps": []}, base_dir=base)
        self.assertEqual(workflow.base_dir, base)
        self.assertEqual(workflow.to_dict(), {"name": "x", "steps": []})
        with self.assertRaises(ValidationError):
            Workflow(name="x", steps=[], base_dir="not-a-path")  # type: ignore[arg-type]

    def test_rejects_non_object(self) -> None:
        with self.assertRaises(ValidationError):
            Workflow.from_dict([])

    def test_rejects_missing_fields_and_unknown_keys(self) -> None:
        with self.assertRaises(ValidationError):
            Workflow.from_dict({"steps": []})
        with self.assertRaises(ValidationError):
            Workflow.from_dict({"name": "x"})
        with self.assertRaises(ValidationError):
            Workflow.from_dict({"name": "x", "steps": [], "version": 1})

    def test_rejects_blank_name_or_non_list_steps(self) -> None:
        with self.assertRaises(ValidationError):
            Workflow.from_dict({"name": " ", "steps": []})
        with self.assertRaises(ValidationError):
            Workflow.from_dict({"name": "ok", "steps": "echo"})

    def test_rejects_duplicate_step_ids(self) -> None:
        with self.assertRaises(ValidationError):
            Workflow.from_dict(
                {
                    "name": "dup",
                    "steps": [
                        {"id": "same", "action": "echo", "message": "1"},
                        {"id": "same", "action": "echo", "message": "2"},
                    ],
                }
            )

    def test_empty_steps_is_valid(self) -> None:
        workflow = Workflow(name="empty", steps=[])
        self.assertEqual(workflow.steps, ())


if __name__ == "__main__":
    unittest.main()
