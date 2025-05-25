"""Sequential execution engine for Flowline workflows."""

from __future__ import annotations

import re
import sys
from typing import Any, TextIO

from .errors import StepExecutionError
from .models import RunResult, Step, StepResult, Workflow

_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


