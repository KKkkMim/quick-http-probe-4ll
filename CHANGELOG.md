# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2025-10-05

### Added

- Zero-dependency Python 3 package scaffold with `pyproject.toml`, `LICENSE`, `.gitignore`,
  and `.editorconfig`.
- Typed workflow models (`Step`, `Workflow`, `StepResult`, `RunResult`) with schema validation
  and an `errors` exception hierarchy.
- JSON config loader supporting bundled `config/default.json` and arbitrary workflow files.
- `SequentialExecutor` with `echo` and `set` actions plus `{key}` context interpolation.
- `flowline` CLI entry point with `--config`, `--verbose`, `--json`, and `--version` flags.
- Example workflow `examples/hello.json`, README quick start, and unit tests.
