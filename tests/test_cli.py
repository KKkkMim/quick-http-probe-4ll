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
