# Protocol: injection-recovery bench

- **Version:** 0.1, draft proposed for review
- **Status:** Draft. The maintainer reviews it, fixes the thresholds below, and dates it
  before any measurement. Until then no figure from `satlint-bench` is published.
- **Rule:** once dated, this protocol is fixed. A change after a run is a new version of
  this file, with its date and the reason, and results are published for every version,
  including disappointing ones.

## Question

For a trail of a given brightness, how often does each satlint detector find it, and how
often does it report a streak that is not there?

This measures detection only. It does not say whether a real trail is matched to the right
satellite (that depends on the orbital elements and is measured separately).

## Method

`satlint-bench` (module `satlint.bench`) runs the trials:

1. Start from an image: a real archive image (see Images) or Gaussian noise.
2. Run each detector on the image as it is; what it finds there is set aside, so that real
   trails, bleed columns or artefacts already in the image are not counted.
3. For each trial, inject one straight trail with a Gaussian cross-section of width
   sigma 1.2 px, a uniformly random direction, both ends drawn uniformly in the image, and a
   length of at least 100 px. Its brightness is the peak of the cross-section, in units of
   the background noise of the image (sigma-clipped standard deviation).
4. Run each detector on the image with the trail. The matched filter is given a prediction
   8 px across the trail, on a random side, as a stand-in for the error of the orbital
   elements.
5. Classify each detection:
   - **recovered**: same direction within 2 degrees, both ends within 4 px of the trail's
     line, and covering at least half of the trail's length. For `mrt`, which works on an
     image reduced by blocks of k pixels, the 4 px become max(4, 2k) px, since its ends are
     only known to one reduced pixel;
   - **partial**: on the line but covering less than half;
   - **false positive**: neither, and not already found in step 2.

One trial holds one trail, so that every detection can be attributed. All draws come from
a seeded generator: one command reproduces every row.

## Scope

| Item | Value |
| --- | --- |
| Detectors | `hough`, `mrt`, and the matched filter along predictions (`matched-filter`) |
| Brightness (peak, sigma) | 0.5, 1, 2, 4, 8 |
| Trials | 200 per brightness, per image |
| Images | Gaussian noise 2048 × 2048; then real images, listed with their archive identifiers in the report before the run (proposed: 5 ZTF science images from IRSA and 5 DECam images from NOIRLab, chosen without looking at their content beyond the header) |
| Seed | 0 |
| satlint version | the commit the measurement runs on, recorded with the results |

## Metrics

- **Completeness** per detector and brightness: recovered trials / trials, with a 95%
  Wilson interval.
- **Partial**: number of partial trials, per detector and brightness.
- **False positives per trial**: false positives / trials.

The report gives the full table and the per-trial CSV (`--output`), not only a summary.

## Acceptance thresholds (to be fixed by the maintainer before the run)

Proposed, for discussion:

| Claim | Threshold |
| --- | --- |
| The matched filter finds faint trails near their prediction | completeness at 1 sigma ≥ 0.8 on noise images |
| It adds recoveries the blind detectors miss | completeness at 1 sigma higher than `hough` and `mrt`, with non-overlapping intervals |
| No detector floods the catalogue | false positives per trial ≤ 0.05 at every brightness, on every image |

## Command

```bash
satlint-bench --detectors hough,mrt --peaks 0.5,1,2,4,8 --trials 200 \
  --size 2048,2048 --seed 0 --output rows.csv
satlint-bench IMAGE.fits --detectors hough,mrt --peaks 0.5,1,2,4,8 --trials 200 \
  --seed 0 --output rows-IMAGE.csv
```

## Limitations

- Injected trails are straight, of constant brightness and width. Real trails can flare,
  fade, or be wider when the satellite is out of focus.
- A prediction 8 px off is one value of the error across the track; the bench does not
  sample the distribution of that error.
- Injection into real images assumes the noise is uniform across the image.
