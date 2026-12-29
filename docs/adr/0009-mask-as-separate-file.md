# ADR-0009: Write the streak mask to a separate file by default

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

Users need a mask of the trail pixels; writing into their image changes a file they may not want changed.

## Decision

We will write the mask to a separate FITS file by default, and set a bit in the image's data quality extension only with `--write-dq`, because changing the user's data must be a deliberate choice.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Always write into the DQ extension | changes user files by default |
| Mask only in the catalogue | not usable by image tools |

## Consequences

- Positive: user files are untouched unless asked.
- Negative: one more file to manage.
- Follow-up: none.

## Evidence

- Pull requests #14, #16.
