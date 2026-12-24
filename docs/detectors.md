# Streak detectors: what exists and what satlint takes

satlint links prediction and detection; it does not try to be the best blind detector.
This note compares the three detectors satlint was scoped against, as checked on
2026-12-24. The figures quoted are the authors', from their papers; satlint's own are
measured only under [the injection-recovery protocol](validation/injection-recovery-protocol.md).

| | acstools `findsat_mrt` | Rubin `MaskStreaksTask` | ASTA |
| --- | --- | --- | --- |
| Authors | STScI (Stark et al. 2022, ACS ISR 2022-08) | Rubin DM (Saunders, DMTN-197, 2021) | Stoppa et al. 2024, A&A 692, A199 |
| Method | Median Radon Transform: the median along every line through the image, then sources found in that transform | Canny edges, then the Kernel-Based Hough Transform (Fernandes & Oliveira 2008), then a fit of the streak profile | U-Net segmentation, then a probabilistic Hough transform |
| Made for | HST ACS/WFC | HSC and Rubin coadds; works best on difference images | MeerLICHT (ground, wide field) |
| Needs | numpy, scipy, astropy, photutils | the LSST Science Pipelines (`lsst.afw` images) | a trained model (TensorFlow) |
| Licence | BSD-3-Clause | GPL-3.0 | Apache-2.0 |
| In satlint | plugin `mrt` (extra `mrt`), called as a library | not used: GPL-3.0 code cannot go into MIT satlint, and the pipeline dependency is too heavy | not used: the model is trained on one telescope; satlint stays model-free for v0.x |

## What each one is good at, as its authors describe it

- **MRT**: a median ignores isolated bright sources, so stars and galaxies do not make
  lines. Its authors estimate about 10% false detections outside the cases they mark as
  unreliable, and use it to show that the fraction of ACS images with trails roughly
  doubled between 2002 and 2022.
- **KHT (Rubin)**: fast and keeps only clusters that are long and straight enough, which
  avoids lines made of three aligned galaxies. Its note says some streaks survive when they
  overlap bright stars.
- **ASTA**: about 0.94 precision and recall on its test set of image patches; on about
  200,000 MeerLICHT images, about a fifth of the trails it found matched no catalogued object.
  That last point is satlint's own question: a streak with no predicted counterpart.

## Tried on a real HST image

`j97006j5q_flc.fits` (the acstools example, CCD `SCI,2`, DQ-flagged pixels masked):

- acstools `TrailFinder`, on the image binned 4 × 4 as in its documentation, confirms one trail.
- satlint's `mrt` plugin finds one streak, along the same line.
- satlint's `hough` finds that trail too, but with many more streaks besides, from the
  sources of this deep field. That matches what the injection-recovery bench shows on ZTF.

The command is `python` with `satlint.detect.find("mrt", data)` and
`acstools.findsat_mrt.TrailFinder(...).run_all()`; no figure from it is published.

## What it means for satlint

- Keep `mrt` as the blind detector for HST and for deep fields, for trails that cross most
  of the image. On the injection-recovery bench its completeness stays near one half even
  for bright trails; the per-trial rows show why: it finds the long trails and misses the
  short ones (trails covering less than about half of the image). That is the method, not
  the adapter: a median along a line through the whole image ignores a trail that covers
  less than half of it. Running it on tiles of the image would recover shorter trails, at
  several times the cost; not done.
- Keep `hough` as the fast, dependency-light detector, and reduce its false detections.
- satlint's own contribution is the matched filter along predicted tracks, and the list of
  streaks with no prediction.

## Sources

- Stark, Grogin, Ryon & Lucas 2022, ACS ISR 2022-08, and the
  [findsat_mrt documentation](https://acstools.readthedocs.io/en/latest/findsat_mrt.html).
- Saunders 2021, [DMTN-197: Streak Masking in DM Image Processing](https://dmtn-197.lsst.io/).
- Stoppa et al. 2024, [A&A 692, A199](https://doi.org/10.1051/0004-6361/202451663), code at
  <https://github.com/FiorenSt/ASTA>.
