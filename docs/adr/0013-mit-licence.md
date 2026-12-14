# ADR-0013: License satlint under MIT

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

satlint should be easy to reuse in observatory pipelines and other tools, including closed ones.

## Decision

We will license the code under MIT, because it is the simplest permissive licence and the most widely accepted in the scientific Python ecosystem. Data sources keep their own licences (DATA_LICENSES.md).

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Apache 2.0 (as Marsad) | longer; its patent clause adds little for this project |
| GPL | would keep some pipelines from adopting it |

## Consequences

- Positive: no barrier to reuse.
- Negative: no obligation to share modifications.
- Follow-up: none.

## Evidence

- Pull request #1.
