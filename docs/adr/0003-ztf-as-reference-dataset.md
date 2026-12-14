# ADR-0003: Use ZTF as the main reference data, HST to compare with acstools

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

satlint needs public images with trails to be validated against. ZTF science images are public (IRSA), numerous, ground-based and wide-field, like most surveys affected by satellite trails. HST images have a reference trail detector (acstools) but are taken from orbit.

## Decision

We will use ZTF as the main reference dataset, and HST ACS images to compare satlint's detection with acstools, because ZTF is representative of ground-based surveys and HST gives an established detector to compare with.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| HST as the main reference | observer in orbit: the prediction does not apply as for a ground site |
| DECam as the main reference | kept as a second ground-based dataset, to check that results hold for another instrument |

## Consequences

- Positive: validation on the kind of data most affected.
- Negative: HST prediction is not supported until a space-based observer is added.
- Follow-up: archive sample workflow for ZTF; DECam and HST next.

## Evidence

- Archive sample workflow (pull request #22): first runs on real ZTF images.
