# ADR-0006: Plug existing streak detectors behind one interface

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

Several streak detectors exist (acstools findsat_mrt, Hough transforms, Rubin's maskStreaks, ASTA). satlint's contribution is linking prediction and detection, not another blind detector.

## Decision

We will define one detector interface, ship a Hough detector and an adapter for findsat_mrt, and let other packages register detectors through an entry point, because this reuses existing work and lets detectors be compared on the same data. maskStreaks is not integrated.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Write a new blind detector | not where satlint adds value |
| Integrate maskStreaks | tied to the Rubin software stack |

## Consequences

- Positive: detectors are interchangeable and comparable with `satlint-bench`.
- Negative: optional dependencies (scikit-image, acstools, photutils).
- Follow-up: compare detectors under the injection-recovery protocol.

## Evidence

- Pull requests #13, #18.
