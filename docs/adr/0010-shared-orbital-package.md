# ADR-0010: Share the orbital code with Marsad in a separate package, later

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

Marsad computes satellite passes over maritime areas with the same orbital machinery as satlint. Sharing it avoids two copies drifting apart.

## Decision

We will extract the shared orbital code into a separate package, after satlint's v0.1 (decided 2026-12-14), because the duplicated code is small today and a new package to maintain before satlint is validated is not worth it yet.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Extract now | one more repository to maintain before any validation |
| Never share | two copies that drift apart |

## Consequences

- Positive: no extra repository now.
- Negative: some duplication until then.
- Follow-up: decide the package's scope in phase 2.

## Evidence

- Planning decision of 2026-12-14.
