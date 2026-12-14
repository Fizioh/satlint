# ADR-0001: Use SatChecker as a data source, not a copy

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

The IAU CPS SatChecker service already predicts which satellites cross a field of view and serves archived orbital elements back to 1959. satlint needs historical elements for archive images, and has no reason to rebuild a service the community already maintains.

## Decision

We will call SatChecker for historical orbital elements, and implement the prediction and everything after it (projection into pixels, detection, matching, outputs) in satlint, because that link from prediction to the image is what does not exist yet.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Copy SatChecker's prediction code into satlint | duplicates a maintained service and its future fixes |
| Use SatChecker's field-of-view prediction as the result | gives sky positions, not pixels in a given image, and no link to detection |

## Consequences

- Positive: no archive of elements to maintain; satlint stays small.
- Negative: satlint depends on an outside service's availability and response time.
- Follow-up: cache elements locally; retry and explain failures; cite SatChecker in DATA_LICENSES.md.

## Evidence

- `satlint.sources` (pull requests #5, #9).
- Live data check workflow: SatChecker answers for every object of an epoch in one request.
