# ADR-0004: Propagate orbits with SGP4

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

Public orbital elements (TLE/OMM) are fitted for the SGP4 model; using another propagator on them adds error rather than removing it.

## Decision

We will propagate with SGP4 (the `sgp4` package, vectorised over all objects), because it is the model the elements are made for.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Numerical propagation (higher-order models) | needs state vectors and force models the public elements do not provide |
| Skyfield's per-satellite propagation | same model, slower than the vectorised array |

## Consequences

- Positive: fast enough to check every catalogued object against every image.
- Negative: accuracy is bounded by the elements themselves, mostly along the track.
- Follow-up: measure how fast elements drift with age (`satlint-consistency`).

## Evidence

- Pull request #6; pull request #10 (consistency measurement).
