# Validation report: injection-recovery bench, protocol v1.0

- Date run: 2026-12-27
- Commit: f57e762338f0958281eaccf4a6f038ce874356eb
- Run: <https://github.com/Fizioh/satlint/actions/runs/52180278052> (the download of one ZTF
  image was refused by the archive and run again in the same run). Earlier runs are
  superseded: on 59df4c0 (2026-12-24, run 51580295986), whose bench counted some trails
  already in the images as false positives; on d7d58ee (2026-12-24, run 51616340286) and
  on 421a957 (2026-12-25, run 51815494734), before the `hough` fixes described in Error analysis.
  The matched filter gave the same table in all three, `mrt` the same false positives and
  completeness within 0.01.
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

**DECam (5 images, NOIRLab Astro Data Archive).** Rule, fixed before any of them was
opened: for each sky position of `scripts/decam_sample.py`, in its order, the first two
public exposures calibrated by the Community Pipeline (`instcal`), centre within 1 degree,
taken from 2024-04-01 to 2024-12-31, one file per exposure; the first five. Only the first
CCD (HDU 1) is used. The list was made on 2026-12-24 with `--list`, which downloads nothing.
The images of 2025 used in the smoke test of the Archive sample workflow are left out on
purpose. The DECam CCD headers give `SATURATE` equal to the level of amplifier A
(`SATURATA`); amplifier B (`SATURATB`) saturates a little lower, so some saturated pixels of
that half of the CCD are below `SATURATE`.

| # | Position (RA, Dec) | Image (archive file id) | Date (UTC) |
| --- | --- | --- | --- |
| 6 | 150.1, 2.2 | c4d_240403_012523_ooi_g_v1 (a199823dad4e6f3ab470296dbcff4027) | 2024-04-03 01:25:53 |
| 7 | 150.1, 2.2 | c4d_240403_012656_ooi_r_v1 (32f1c1e070a719106cccf1ba3d62da8a) | 2024-04-03 01:27:40 |
| 8 | 53.1, -27.8 | c4d_240629_103115_ooi_g_v1 (bdf35248aea2c044afccc589988171b9) | 2024-06-29 10:31:55 |
| 9 | 53.1, -27.8 | c4d_240702_101521_ooi_g_v1 (0dd4db737d367c860a2f07eb7c9c8dc3) | 2024-07-02 10:16:01 |
| 10 | 330.0, -20.0 | c4d_240603_072226_ooi_r_v1 (b4de0a8b384e0a54a3c4a9e64f2aeb74) | 2024-06-03 07:23:11 |

The positions 180.0, -30.0 and 240.0, -10.0 had no image in that period.

| Source | Access date | Licence |
| --- | --- | --- |
| ZTF science images, IRSA | 2026-12-21 | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |
| DECam images, NOIRLab Astro Data Archive | 2026-12-24 | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |

## Results

All tables, per image, detector and brightness:
[2026-12-injection-recovery-v1.0-tables.md](2026-12-injection-recovery-v1.0-tables.md).
200 trials per image, detector and brightness; 11 images (noise, 5 ZTF, 5 DECam).
The per-trial CSVs (`rows/`, one file per image and brightness) are with the tables in the
`bench-results` artifact of the run (second attempt, artifact 18013565269), which
`.github/workflows/bench.yml` keeps 90 days.

| Claim | Threshold | Result | Pass |
| --- | --- | --- | --- |
| The matched filter finds faint trails near their prediction | completeness at 1 sigma ≥ 0.8 on noise | 0.83 (95% interval 0.78-0.88) | yes |
| It adds recoveries the blind detectors miss | completeness at 1 sigma above `hough` and `mrt`, intervals apart | on noise: 0.83 (0.78-0.88) against `hough` 0.00 (0.00-0.02) and `mrt` 0.48 (0.41-0.55). On the real images: above both, intervals apart, on 8 of 10. Not on the M31 field (ztf_20250508487778): `hough` 0.88 (0.82-0.91) is above the matched filter, 0.36 (0.30-0.43). Not on c4d_240603_072226: the intervals of the matched filter, 0.40 (0.33-0.47), and of `mrt`, 0.28 (0.23-0.35), overlap | yes on noise and on 8 of the 10 real images; **no on the M31 field and on c4d_240603_072226** |
| No detector floods the catalogue | false positives per trial ≤ 0.05 at every brightness, on every image | matched filter: at most 0.01; `mrt`: at most 9 in 200 trials (0.045, shown as 0.04 in the tables); `hough`: up to 0.34 (above 0.05 on one real image, c4d_240403_012656; 0.05 at most on the others, and exactly 0.05, 10 in 200 trials, on the M31 field at 4 sigma) | yes for the matched filter and `mrt`, **no for `hough`** |

The protocol does not say on which images the second claim is judged. This report gives
the result on each and does not choose.

What can be said from this report: along a predicted track, on noise, the matched filter
finds 0.83 of the trails of 1 sigma at peak, where `mrt` finds 0.48 and `hough` none, and
it adds almost no false streak. What cannot: that the matched filter finds more of them
than both blind detectors on every real image, nor that `hough` keeps the catalogue clean
on real images.

## Error analysis

- **`hough` false positives.** `hough` is randomised: injecting a trail changes what it
  samples, so it also reports features of the image it had not reported before. The false
  streaks looked at on two ZTF images were chains of stars or galaxies, spikes and bleed
  edges of saturated stars at a few degrees from the columns, streaks along the frame
  edge, and the side of an edge-on galaxy. Four fixes are in this commit: short chains
  must be continuous (#38; before it, run 51093523446 on bcd45d1, 2026-12-22, on noise and
  the five ZTF images, gave up to 13.9 per trial, on the M31 field at 0.5 sigma); the search
  runs three times and keeps what at least two runs find (#55); streaks shorter than
  300 px touching a saturated pixel at any angle, and streaks along an image edge, are
  dropped (#57); a streak must be narrow (#58). Against run 51616340286, the worst image
  went from 0.80 to 0.34 and completeness at 4 sigma moved by at most 3 trials in 200
  (0.015) on any image: 190 to 187 recovered on c4d_240403_012656. What remains above
  0.05 is on c4d_240403_012656 (0.27 to 0.34 from 1 sigma up). A
  separate run on that image (run 52210692964 on d097403, same detectors, with the ends of each
  false streak written out, #60) shows that 237 of its 242 false streaks are one object of
  the image: a 51 to 65 px streak near (1040, 625), signal-to-noise ratio 41 to 54, found
  in about a quarter of the trials from 1 sigma up and in 6 of 200 at 0.5 sigma (7
  streaks: twice in one trial), but not in the run before injection, so step 2 does not
  set it aside. It is a feature of the
  image that `hough` reports or not depending on what it samples, not a streak made by
  the injected trail. The count is made from the
  `false-positives-c4d_240403_012656_ooi_r_v1-*` artifacts of that run (one CSV per
  brightness, one row per false streak, with its ends): the 237 are the `hough` rows
  whose midpoint is within 40 px of (1040, 625); the midpoint of the 5 others is more
  than 260 px from it.
- **The bench itself, fixed before this run.** Step 2 sets aside what each detector finds
  before injection. The bench first recognised those streaks only by their ends; a real
  trail found again shorter, or a short artefact found again in another direction, was
  counted as a false positive. Now a streak on the line of one found before, or with both
  ends within 20 px of it, is set aside (#49, #50). On the M31 field, `hough` went from
  1.17 to 0.80 false positives per trial at worst.
- **`hough` on the M31 field.** Its completeness at 1 sigma is 0.88 there and near 0
  everywhere else. The brightness of injected trails is set from the noise of the whole
  image (sigma-clipped standard deviation), which the galaxy raises: a "1 sigma" trail is
  brighter than the local noise there. This is how the protocol defines brightness; it is
  noted, not corrected.
- **`mrt` stays near one half.** Even at 8 sigma its completeness is 0.42 to 0.60 (0.17 on
  the M31 field). It finds
  trails that cross most of the image and misses shorter ones (the median along a line
  through the whole image ignores a trail covering less than half of it): see
  [docs/detectors.md](../detectors.md).
- **The matched filter's "partial" recoveries.** At 0.5 and 1 sigma, many trials end as
  partial (the streak is found on the line but covers less than half of the trail): the
  ends are hard to place at that brightness.

## Limitations

Those of the protocol, plus: one CCD per DECam image, and the saturation level of amplifier A only for DECam.

The protocol does not say how a detection is recognised as already found in step 2. The
rule of the bench for it was widened (#49, #50) after the first runs, without a new
version of the protocol. No verdict changed between run 51580295986 (old rule) and run
51616340286 (new rule): the completeness of every detector and the false positives of
the matched filter and of `mrt` are the same in every cell; only the false positives of
`hough` change, never upwards, and `hough` is above 0.05 on the same 8 real images in both.
The old rule was not run on the commit of this report.

The `hough` fixes (#55, #57, #58) were worked out on two images of this bench (the M31
field and ztf_20250516238519), from the false streaks the bench gave there, and after full
runs on all 11 images with the same seed. The first fix (#38) was written after run
51093523446 of this bench, where `hough` gave 0.18 to 13.9 false positives per trial on
the five ZTF images; its pull request tried it on other ZTF images. So "0.05 at most on
the others" is not a measurement on images the fixes had not seen.

## Changes since the previous report

First report.
