# Flowline

A zero-dependency, config-driven workflow runner built with the Python 3 standard library.

Flowline reads a JSON workflow definition and executes its steps in order. It is designed to be small,
predictable, and easy to extend without third-party packages.

## Requirements

- Python 3.10 or newer
- No runtime dependencies

## Installation

From the repository root (editable install):

```bash
python -m pip install -e .
```

Or run directly from the source tree with `PYTHONPATH=src`.

## Quick Start

Run the bundled default workflow:

```bash
python -m flowline.cli
```

Expected output:

```text
Hello from flowline!
```

Run an example workflow that passes values through a shared context:

```bash
python -m flowline.cli --config examples/hello.json
```

Expected output:

```text
Hello, flowline!
```

Once installed, the `flowline` console script is available:

```bash
flowline --config examples/hello.json --json
```

### CLI options

| Option | Description |
| --- | --- |
| `-c`, `--config PATH` | Path to a workflow JSON file (default: `config/default.json`) |
| `-v`, `--verbose` | Print step and run summaries to stderr |
| `--json` | Print the structured run result as JSON to stdout |
| `--version` | Show the installed version |

Errors are reported to stderr and exit with status `1`.

## Workflow Format

A workflow is a JSON object with a `name` and an ordered `steps` array:

```json
{
  "name": "hello-context",
  "steps": [
    {"id": "define_greeting", "action": "set", "key": "greeting", "value": "Hello"},
    {"id": "say_hello", "action": "echo", "message": "{greeting}, flowline!"}
  ]
}
```

### Steps

| Field | Required | Applies to | Description |
| --- | --- | --- | --- |
| `id` | yes | all | Unique non-empty step identifier |
| `action` | yes | all | `echo` or `set` |
| `message` | for `echo` | `echo` | Text printed to stdout; supports `{key}` placeholders |
| `key` | for `set` | `set` | Non-empty context key name |
| `value` | for `set` | `set` | Value stored in context; strings support `{key}` placeholders |

Step IDs must be unique within a workflow. Context values are resolved sequentially: a `set` step
makes its value available to all later steps. Referencing an undefined `{key}` raises a
`StepExecutionError`.

### Python API

```python
from flowline import load_workflow, run_workflow

workflow = load_workflow("examples/hello.json")
result = run_workflow(workflow)
print(result.context["greeting"])
```

## Project Layout

```text
config/default.json     Bundled default workflow
examples/hello.json     Example using context placeholders
src/flowline/           Package source (config, models, engine, cli, errors)
tests/                  Unit tests
```

## Development

Run the test suite with the built-in test runner:

```bash
python -m unittest discover -s tests -v
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release notes.

## License

MIT — see [LICENSE](LICENSE).
