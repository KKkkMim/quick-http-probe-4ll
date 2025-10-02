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

