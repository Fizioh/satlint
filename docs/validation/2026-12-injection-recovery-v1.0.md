# Validation report: injection-recovery bench, protocol v1.0

- Date run: TBD
- Commit: TBD (the commit of the Bench workflow run)
- Author: Yassine Benosmane
- Status: Draft
- Reproduce with: the Bench workflow (`.github/workflows/bench.yml`), run by hand with 200
  trials; or, per image and brightness, the commands of the protocol

## Question

For a trail of a given brightness, how often does each satlint detector find it, and how
often does it report a streak that is not there? The claims and their thresholds are those
of [the protocol](injection-recovery-protocol.md), version 1.0, fixed on 2026-12-14.

## Protocol

[injection-recovery-protocol.md](injection-recovery-protocol.md), version 1.0. Nothing in it
is changed by this report.

## Data

The images are listed here before the run, as the protocol asks.

**Noise:** Gaussian noise, 2048 × 2048, seed 0.

**ZTF (5 science images, IRSA).** Rule, fixed before any of them was opened: for each sky
position of the `night` sample of `scripts/ztf_sample.py`, in its order, the first science
image with `infobits=0` taken from 2025-04-01 to 2025-12-31; the first five positions that
have one. The search was made on 2026-12-21. The images of January 2025 used in the smoke
tests of the Archive sample workflow are left out on purpose: they had been looked at.

| # | Position (RA, Dec) | Image | Date (UTC) |
| --- | --- | --- | --- |
| 1 | 10.68, 41.27 | ztf_20250508487778_000695_zr_c11_o_q3_sciimg | 2025-05-08 11:42:24 |
| 2 | 150.1, 2.2 | ztf_20250405255174_000468_zr_c03_o_q2_sciimg | 2025-04-05 06:07:27 |
| 3 | 180.0, 30.0 | ztf_20250516238519_000671_zg_c03_o_q4_sciimg | 2025-05-16 05:43:30 |
| 4 | 240.0, 10.0 | ztf_20250406360289_000533_zg_c08_o_q3_sciimg | 2025-04-06 08:38:50 |
| 5 | 330.0, 10.0 | ztf_20250501439988_000545_zr_c05_o_q4_sciimg | 2025-05-01 10:33:41 |

The position 83.8, -5.4 had no image in that period and was skipped by the rule.

**DECam (5 images, NOIRLab):** not yet listed. satlint cannot download DECam images yet;
they will be listed here before they are run. Until then, the claim "on every image" is
tested on the noise and ZTF images only, and this report says so.

| Source | Access date | Licence |
| --- | --- | --- |
| ZTF science images, IRSA | 2026-12-21 | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |

## Results

TBD: filled from the tables of the Bench workflow run, with its link.

| Claim | Threshold | Result | Pass |
| --- | --- | --- | --- |
| The matched filter finds faint trails near their prediction | completeness at 1 sigma ≥ 0.8 on noise | TBD | TBD |
| It adds recoveries the blind detectors miss | completeness at 1 sigma above `hough` and `mrt`, intervals apart | TBD | TBD |
| No detector floods the catalogue | false positives per trial ≤ 0.05 at every brightness, on every image | TBD | TBD |

## Error analysis

TBD.

## Limitations

Those of the protocol, plus: no DECam images yet.

## Changes since the previous report

First report.
