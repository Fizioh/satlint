# ADR-0007: Find faint trails with a classic matched filter along predicted tracks

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

Blind detectors miss trails a little above the noise. Where a satellite is predicted, its trail lies on a known line, shifted across it by the error of the elements.

## Decision

We will search along each predicted track with a classic matched filter: a cross-track profile made of the median of the pixels along lines parallel to the track, filtered with the expected trail cross-section, its peak kept above a fixed signal-to-noise ratio, because this uses the prediction to gain sensitivity with a simple, well-understood method.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Learned detector (neural network) | needs labelled training data and is harder to validate |
| Blind detectors only | miss faint trails |

## Consequences

- Positive: fainter trails found near their prediction.
- Negative: trails with no prediction are not helped.
- Follow-up: measure completeness under the injection-recovery protocol.

## Evidence

- Pull request #17; protocol `docs/validation/injection-recovery-protocol.md`.
