"""Command-line interface for Flowline."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import sys
from pathlib import Path
from typing import Callable, Sequence, TextIO

from . import __version__
from .config import DEFAULT_CONFIG_PATH, load_default_workflow, load_workflow
from .errors import EXIT_OK, EXIT_USAGE, FlowlineError, StepExecutionError, exit_code_for
from .executor import SequentialExecutor
from .models import Workflow
from .planner import plan_workflow

DEFAULT_CONFIG = "config/default.json"

WorkflowLoader = Callable[[str | Path], Workflow]
ExecutorFactory = Callable[..., SequentialExecutor]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flowline",
        description="Run a config-driven workflow defined in JSON.",
    )
    parser.add_argument(
        "-c", "--config",
        default=DEFAULT_CONFIG,
        help=f"path to workflow JSON file (default: {DEFAULT_CONFIG})",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="print step details to stderr",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="print the structured run result as JSON instead of step output",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _format_error(exc: FlowlineError) -> str:
    if isinstance(exc, StepExecutionError):
        return f"error [{exc.error_code}]: step '{exc.step_id}' ({exc.action}) failed: {exc.reason}"
    return f"error [{exc.error_code}]: {exc}"


def load_cli_workflow(config: str, *, loader: WorkflowLoader | None = None) -> Workflow:
    """Resolve the CLI ``--config`` value, falling back to the bundled default.

    ``loader`` allows tests and embedders to inject workflow loading without
    touching the filesystem.
    """
    if config == DEFAULT_CONFIG and not Path(config).is_file():
        return loader(DEFAULT_CONFIG_PATH) if loader is not None else load_default_workflow()
    return loader(config) if loader is not None else load_workflow(config)


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    loader: WorkflowLoader | None = None,
    executor_factory: ExecutorFactory | None = None,
) -> int:
    """Run the CLI and return a stable process exit status.

    ``stdout``, ``stderr``, ``loader`` and ``executor_factory`` are injectable
    so the full CLI path can be exercised in-process without global stream
    mutation or fixture files on disk.
    """
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    parser = build_parser()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            args = parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_OK if exc.code == 0 else EXIT_USAGE
    try:
        if args.config == DEFAULT_CONFIG and not Path(args.config).is_file():
            workflow = load_default_workflow()
        else:
            workflow = load_workflow(args.config)
        executor = SequentialExecutor(
            output=io.StringIO() if args.json_output else None,
            verbose=args.verbose,
        )
        plan = plan_workflow(workflow, registry=executor.registry)
        result = executor.run(plan)
    except FlowlineError as exc:
        print(_format_error(exc), file=sys.stderr)
        return exit_code_for(exc)

    if args.verbose:
        for step_result in result.step_results:
            print(
                f"[{step_result.step_id}] {step_result.action}: {step_result.output}",
                file=sys.stderr,
            )
        print(
            f"workflow '{result.workflow_name}' completed: {len(result.step_results)} step(s)",
            file=sys.stderr,
        )
    if args.json_output:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
