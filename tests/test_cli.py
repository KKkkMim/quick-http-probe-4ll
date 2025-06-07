"""Unit tests for the command-line interface."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from flowline.cli import main


@contextlib.contextmanager
def captured_output() -> tuple[io.StringIO, io.StringIO]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        yield out, err


class CliTests(unittest.TestCase):
    def test_default_config(self) -> None:
        with captured_output() as (out, err):
            code = main([])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), "Hello from flowline!\n")
        self.assertEqual(err.getvalue(), "")

