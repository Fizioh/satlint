# ADR-0012: Distribute on PyPI only until v1.0

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

satlint is written in Python, and all its dependencies install with pip on Linux, macOS and Windows.

## Decision

We will publish on PyPI only, with trusted publishing from tagged releases, until v1.0, because one channel is enough and conda packaging can follow demand.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| PyPI and conda-forge from the start | a second channel to maintain before there are users |

## Consequences

- Positive: one release process.
- Negative: conda users install with pip.
- Follow-up: configure the PyPI trusted publisher before tagging v0.1 (January 2027).

## Evidence

- Pull request #11; `docs/releasing.md`.
