# ADR-0011: Ship satlint as a library, a command line and an MCP server

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

Users run satlint from Python pipelines, from a shell, and increasingly through AI assistants that call tools.

## Decision

We will expose the same functions as a Python library, as the `satlint` command, and as MCP tools (`satlint-mcp`), because each reaches a different user without duplicating logic.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Library only | harder to try |
| Web service only | forces users to upload their data |

## Consequences

- Positive: one code path for every entry point (`satlint.run`).
- Negative: three interfaces to keep consistent.
- Follow-up: `query_catalog` tool once the catalogue is published.

## Evidence

- Pull requests #7, #14, #19.
