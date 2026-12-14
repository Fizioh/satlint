# ADR-0002: Combine SatChecker, CelesTrak and Space-Track for orbital elements

- Status: Proposed (draft prepared with AI assistance from the maintainer's decisions of
  2026-12-14; becomes Accepted when the maintainer reviews and signs it)
- Date: 2026-12-14
- Deciders: Yassine Benosmane

## Context

Archive images need the elements valid at their exposure time; recent images can use current elements. Starlink operators publish more precise elements (supplemental GP) on CelesTrak. Space-Track is the primary public catalogue but needs an account and has strict rate limits.

## Decision

We will use CelesTrak (active catalogue plus Starlink supplemental GP) for exposures within 3 days of now, SatChecker for older exposures and as a fallback, and Space-Track only as a last fallback when the user has set credentials, with every download cached locally, because this gives the best available elements without requiring any account.

## Alternatives considered

| Option | Why it was not chosen |
| --- | --- |
| Space-Track only | needs an account for every user; rate limits |
| CelesTrak only | no history: archive images need past elements |
| SatChecker only | does not carry the Starlink supplemental elements |

## Consequences

- Positive: works without any account; best elements for Starlink.
- Negative: three clients to maintain; the CelesTrak active catalogue has no rocket bodies or debris, so on recent images their trails come out unmatched.
- Follow-up: document coverage differences in the README.

## Evidence

- Pull requests #5, #9, #12.
