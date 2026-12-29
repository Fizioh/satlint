# ADR-0005: Use Skyfield for topocentric RA/Dec and astropy.wcs for pixels

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

Predicted positions must be turned into sky coordinates seen from the observatory, then into pixels of the image, including its distortion (SIP, TPV).

## Decision

We will compute topocentric positions with Skyfield's frames and time scales, and project them to pixels with astropy.wcs from the image header, because Skyfield handles satellite frames and observer positions directly, and astropy.wcs reads every distortion model found in real headers.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| astropy coordinates for every step | possible, but more code for the satellite frames and observer positions that Skyfield provides |
| Own projection code | would not handle the distortion models of real headers |

## Consequences

- Positive: the tests check satlint's positions against Skyfield's own satellite positions to within 1 arcsecond; real distortion models (SIP, TPV) are handled.
- Negative: two astronomy libraries as dependencies.
- Follow-up: none.

## Evidence

- Pull request #6; pull request #24 (TPV distortion on real ZTF images).
