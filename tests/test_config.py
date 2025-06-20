"""Unit tests for JSON configuration loading."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from flowline.config import load_default_workflow, load_workflow, parse_workflow
from flowline.errors import ConfigError, ValidationError


class ConfigTests(unittest.TestCase):
    def test_load_default_workflow(self) -> None:
        workflow = load_default_workflow()
        self.assertEqual(workflow.name, "default")
        self.assertEqual(len(workflow.steps), 1)
        self.assertEqual(workflow.steps[0].message, "Hello from flowline!")

