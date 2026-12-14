# Instructions for AI coding agents

This file tells AI coding agents how to work in this repository. Humans should read
[CONTRIBUTING.md](CONTRIBUTING.md) and [docs/development-process.md](docs/development-process.md).

## Project

satlint predicts, detects and catalogs satellite contamination in astronomical images. It
links prediction (where a satellite should cross an exposure, from orbital elements) and
detection (streaks found in the pixels), and outputs a mask, a catalogue and the list of
streaks with no predicted counterpart.

## Layout

- `src/satlint/`: the library and the CLI (the MCP server is planned)
- `tests/`: tests; synthetic images and orbits are built by the tests (`tests/conftest.py`, `tests/orbits.py`); a small real file, when one is needed, goes in `tests/fixtures/`
- `docs/`: documentation, architecture decision records (`docs/adr/`) and validation
  reports (`docs/validation/`)

## Setup

```bash
uv venv && uv pip install -e ".[dev]"
# or
pip install -e ".[dev]"
```

## Commands

```bash
ruff check .
ruff format .
pytest
```

Run all three before you report a task as done.

## Conventions

- Commits and pull request titles follow Conventional Commits (see CONTRIBUTING.md).
- One concern per pull request.
- Every pull request references its issue (`Closes #12`).
- Write code, comments, commit messages and documentation in English.

## Rules

- Never merge a pull request. A human maintainer reviews and merges every change.
- Never invent numbers. Results tables stay TBD until a reproducible measurement exists,
  produced by a command that is written down next to the result.
- Tests must not hit the network. Mock HTTP calls; build synthetic data in the tests, and keep any small real file in `tests/fixtures/`.
- No secrets in code, tests, fixtures or logs. Space-Track credentials are read only from
  environment variables.
- Do not add links to Linear or Notion.
- Do not mention clients or client missions.
- ADRs are written by the human maintainer. You may propose options in an issue; you do
  not author the decision.
- Keep it simple: the smallest change that meets the issue's acceptance criterion.
