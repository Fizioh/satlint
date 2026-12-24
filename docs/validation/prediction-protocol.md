# Protocol: prediction of satellite trails in archive images

- **Version:** 1.1 (proposed on 2026-12-24, not yet accepted by the maintainer)
- **Status:** Version 1.0 was fixed on 2026-12-14 by the maintainer, before any
  measurement. The measurement script is written after this date; until its report is
  published, no prediction accuracy is claimed.
- **Changes in 1.1:** the gate of the reference trails is 200 arcseconds across the
  predicted track instead of 200 pixels; nothing else changes. Reason: in pixels, the gate
  depends on the camera (200 px is 200″ on ZTF but 53″ on DECam). In the run of
  2026-12-24, a DECam exposure showed a trail in the direction of its prediction
  (STARLINK-34189) about 88″ across it: version 1.0 cannot take it as a reference trail.
  On ZTF (about 1″ per pixel) the two versions give the same gate. Results are published
  for both versions (`prediction_sample.py --protocol 1.0` or `1.1`).
- **Rule:** once dated, this protocol is fixed. A change after a run is a new version of
  this file, with its date and the reason, and results are published for every version,
  including disappointing ones.

## Question

When `satlint predict` says a satellite crosses an archive image along a given track, how
far is the real trail from that track, across it and along it, and how does that distance
grow with the age of the orbital elements?

The answer sets the width of the uncertainty corridor drawn around each predicted track
(the corridor itself is then checked on separate images, see Corridor coverage).

## References

1. **Real trails in archive images**, the primary reference. A trail's position in the
   image comes from the pixels, not from orbital elements. Its identity, though, comes
   from the prediction: a detected streak, checked by eye on the image, is kept only when
   one predicted satellite lies within 200″ (version 1.0: 200 px) across it with the same direction
   (2 degrees) and no other prediction does. This gate removes the largest errors, so
   the offsets and the corridor coverage measured on these trails are **optimistic**.
   The report states the number of checked streaks rejected by the gate, next to the
   number kept, so that the size of this bias is visible.
2. **SatChecker's own predictions** (IAU CPS, `/fov/` services) for the same images, a
   secondary check of the propagation and projection code. It uses the same kind of
   elements, so it can only find implementation errors, not the error of the elements.

## Scope

| Item | Value |
| --- | --- |
| Archives | ZTF science images (IRSA), DECam images (NOIRLab) |
| Selection | images chosen by a query on date and pointing only, listed with their identifiers in the report before the run (200 ZTF and 50 DECam images taken in 2025, spread over the year and the sky) |
| Satellites | every object predicted to cross a selected image and sunlit |
| Elements | SatChecker, at the exposure time (`satlint.sources`), stored with the results |
| satlint version | the commit the measurement runs on, recorded with the results |

## Metrics

For each reference trail, along the predicted track:

- **Cross-track offset**: distance in pixels from the trail's line to the predicted line,
  signed, and converted to arcseconds with the image scale.
- **Along-track offset**: shift in pixels between the predicted and the real ends, where
  both ends lie inside the image; converted to seconds of time with the apparent speed.
- **Element age**: exposure time minus the element epoch, in days.

Report count, median, 95th percentile and maximum of the absolute offsets, overall and by
age bin (0-1, 1-2, 2-4, 4-7, 7-14 days), separately for ZTF and DECam.

For the object lists, against SatChecker:

- share of objects predicted by both, by satlint only, and by SatChecker only.

## Corridor coverage

The corridor width is derived from the 95th percentile of the cross-track offset, by age
bin, on half of the images (chosen at random with seed 0). Its **coverage** is then
measured on the other half: the share of reference trails lying entirely inside the
corridor of their predicted track.

## Acceptance thresholds

Fixed before the run; a claim is made only if its threshold is met.

| Claim | Threshold |
| --- | --- |
| Predictions follow the real trail across the track | median cross-track offset ≤ 10 arcsec for elements younger than 2 days |
| The corridor means what it says | coverage ≥ 90% on the held-out half |

**Check, not a claim:** the share of objects predicted by both satlint and SatChecker is
reported, and expected to be at least 98%. Both use the same kind of orbital elements, so
this checks the code, not the accuracy of the predictions; a lower value is investigated
as a possible bug before any other result is published.
## Output

`docs/validation/YYYY-MM-prediction.md` from `docs/validation/TEMPLATE.md`, with the image list, the
per-trail CSV, the tables above, and the single command that reproduces them.

## Limitations

- Trails are identified with the prediction itself (see References): errors beyond
  200″ (version 1.0: 200 px) across the track are not measured.
- Only trails bright enough to be detected and checked by eye enter the reference, which
  favours bright, low satellites.
- The along-track offset is measured only when both ends of the trail are in the image.
- Results hold for these archives, instruments and dates.
