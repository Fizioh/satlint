# Validation report: prediction of satellite trails, protocol v1.0 and v1.1

- Date run: 2026-12-24
- Commits: ZTF on b266ab1 (run on a machine of the author's, satlint installed from that
  commit, 2 parts; 6 images whose orbital elements failed on SatChecker outages run again
  the same day); DECam on 2cfbe4d (protocol 1.1) in
  <https://github.com/Fizioh/satlint/actions/runs/51606395397>
- Author: Yassine Benosmane
- Status: Draft
- Reproduce with: `scripts/prediction_sample.py` (steps `list` and `run`), or the
  Prediction sample workflow

## Question

How far is the real trail from the track `satlint predict` gives, across it and along it,
and how does that distance grow with the age of the orbital elements? The claims and
their thresholds are those of [the protocol](prediction-protocol.md): version 1.0, fixed
on 2026-12-14, and version 1.1, accepted on 2026-12-24 during this run.

## Protocol

[prediction-protocol.md](prediction-protocol.md). Version 1.1 differs from 1.0 only by the
gate of the reference trails (200″ across the track instead of 200 px), because the DECam
run showed that 200 px is only 53″ there. Results are given for both versions; on ZTF
(about 1″ per pixel) they select the same candidates.

## Data

The images are listed here before anything is run on them, as the protocol asks. The rule
that chose them is in `scripts/prediction_sample.py`, fixed before the lists were made.

**ZTF.** 20 pointings (right ascension every 18 degrees, declination 10 and 40 degrees in
turn) and 10 dates spread over 2025 (every 36.5 days from 2025-01-15). For each pointing
and date, the first science image of the 14 days that follow, quality flags clear. Of the
200 pointing-date pairs, 136 had an image (the others were out of season for that
pointing). Listed on 2026-12-24:
[prediction-images-ztf.tsv](prediction-images-ztf.tsv) (136 images).

**DECam.** One night a week in 2025 (50 nights from 2025-01-06), whatever the pointing:
the first public `instcal` exposure of each night; first CCD only. A grid of pointings like
ZTF's was tried first and gave no image (DECam points at survey fields, so few exposures
fall within 1 degree of an arbitrary point within 14 days); the rule was changed before any
DECam image was listed or opened. Of the 50 nights, 36 had a public exposure. Listed on
2026-12-24, before any of them was run:
[prediction-images-decam.tsv](prediction-images-decam.tsv) (36 images).

The protocol asked for 200 ZTF and 50 DECam images; the counts above are what the rule
gives, and the report keeps them.

| Source | Access date | Licence |
| --- | --- | --- |
| ZTF science images, IRSA | 2026-12-24 | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |
| DECam images, NOIRLab Astro Data Archive | 2026-12-24 | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |
| Orbital elements, SatChecker | at the run | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |

## Reference trails

Candidates come from the gate of the protocol (exactly one sunlit prediction within 200 px
across a detected streak, same direction to 2 degrees). Each candidate is then checked by
eye on its cutout, and kept or rejected.

| | ZTF | DECam |
| --- | --- | --- |
| Images run | 136 | 36 |
| Candidates, protocol 1.0 gate (200 px) | 16 | 0 |
| Candidates, protocol 1.1 gate (200″) | 16 | 3 (three pieces of one STARLINK-34189 trail) |
| Kept by eye | TBD | TBD |
| Rejected by eye | TBD | TBD |

## Results

TBD.

| Claim | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Predictions follow the real trail across the track | median cross-track offset ≤ 10 arcsec, elements < 2 days old | TBD | TBD |
| The corridor means what it says | coverage ≥ 90% on the held-out half | TBD | TBD |
| Check: objects predicted by both satlint and SatChecker | expected ≥ 98% | ZTF: 30 of 30 (136 images); DECam: 5 of 6 (36 images, 83%), explained below | — |

## Error analysis

**The check against SatChecker.** `prediction_sample.py compare` asks SatChecker's
field-of-view service for the same site, start time and duration, and counts an object
when one of its positions, or the segment between two consecutive ones, falls inside the
image.

- A first version missed satellites that cross a small image between two of SatChecker's
  samples, a second apart (DECam: three objects crossing one CCD in 0.06 to 0.4 s). Fixed
  before these figures (#51, #52).
- The one DECam object left, STARLINK-34189, has no elements in SatChecker's field-of-view
  service around that exposure (asked with every `data_source`), while SatChecker's
  `tles-at-epoch` service, which satlint uses, gave elements for it. The two services of
  SatChecker do not use the same elements; this is not a fault of satlint's propagation or
  projection, so it is reported, not counted as a bug.
- SatChecker's answers were not stable over the day: one of three runs of the ZTF check,
  in the afternoon of 2026-12-24, gave 25 of 30 instead of 30 of 30, and the five objects
  came back on the next run. The figure above is the last run.

TBD: the offsets, once the candidates are checked by eye.

## Limitations

Those of the protocol, plus: fewer images than the protocol asked for (seasons), one CCD
per DECam image.

## Changes since the previous report

First report.
