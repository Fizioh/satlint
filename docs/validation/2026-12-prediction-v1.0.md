# Validation report: prediction of satellite trails, protocol v1.0 and v1.1

- Date run: 2026-12-24 (DECam); ZTF: TBD
- Commits: DECam on 2cfbe4dc93f7837c3004ad9a9770c2bc22d6b564 (`main`), in
  <https://github.com/Fizioh/satlint/actions/runs/51606395397>; ZTF: TBD, no run with a
  kept output yet
- Author: Yassine Benosmane
- Status: Draft
- Reproduce with: the Prediction sample workflow (`.github/workflows/prediction.yml`), run
  by hand on that commit with step `run`, images
  `docs/validation/prediction-images-decam.tsv` and protocol `1.1`. Each of its ten jobs
  ran, in `scripts/`, with k from 1 to 10:

  ```bash
  ../.venv/bin/python prediction_sample.py run \
    "../docs/validation/prediction-images-decam.tsv" \
    --out ../results --part "k/10" --protocol "1.1"
  ```

  ZTF: the same workflow with images `docs/validation/prediction-images-ztf.tsv`, to be
  run.

## Question

How far is the real trail from the track `satlint predict` gives, across it and along it,
and how does that distance grow with the age of the orbital elements? The claims and
their thresholds are those of [the protocol](prediction-protocol.md): version 1.0, fixed
on 2026-12-14, and version 1.1, accepted on 2026-12-24 (#46), after the first DECam run
and before the one this report rests on.

## Protocol

[prediction-protocol.md](prediction-protocol.md). Version 1.1 differs from 1.0 only by the
gate of the reference trails (200″ across the track instead of 200 px), because the DECam
run showed that 200 px is only about 52.5″ there: 0.2623″ per pixel, column `scale_arcsec`
of the kept `candidates.tsv` (the protocol says 53″). Results are given for both versions;
on ZTF they are TBD.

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

Both listings are kept. The grid:
<https://github.com/Fizioh/satlint/actions/runs/51579126624> (`main` at
5cd60100ad16690515eeb17fe46d753dda24992d), whose listing step ends with
`0 images listed on 2026-12-24` and whose artifact `prediction-images-decam` has no row.
The 36 images: <https://github.com/Fizioh/satlint/actions/runs/51593156345> (`main` at
57fdc26928218811fa42597a40a0188204dd1825), whose artifact `prediction-images-decam` is the
committed list, byte for byte.

The protocol asked for 200 ZTF and 50 DECam images; the counts above are what the rule
gives, and the report keeps them.

| Source | Access date | Licence |
| --- | --- | --- |
| ZTF science images, IRSA | 2026-12-24 | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |
| DECam images, NOIRLab Astro Data Archive | 2026-12-24 | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |
| Orbital elements, SatChecker | at the run | see [DATA_LICENSES.md](../../DATA_LICENSES.md) |

## Reference trails

Candidates come from the gate of the protocol (exactly one sunlit prediction within 200 px
across a detected streak in version 1.0, within 200″ in version 1.1, same direction to
2 degrees). Each candidate is then checked by eye on its cutout, and kept or rejected.

| | ZTF | DECam |
| --- | --- | --- |
| Images run | TBD | 36 |
| Candidates, protocol 1.0 gate (200 px) | TBD | 0 |
| Candidates, protocol 1.1 gate (200″) | TBD | 3 (three streaks of one image, each with the prediction of STARLINK-34189) |
| Kept by eye | TBD | TBD |
| Rejected by eye | TBD | TBD |

ZTF: TBD, to be run in Actions with its output kept. The run of 2026-12-24 was made
outside Actions and none of its output was kept, so its counts are not given.

DECam: the figures are in the artifacts `prediction-1-10` to `prediction-10-10` of the run
above (kept until 2027-03-24), downloaded with
`gh run download 51606395397 --repo Fizioh/satlint --dir artifacts`:

- Images run: the ten `summary.json` files hold 36 entries, none with an error.
- Protocol 1.1 gate: the three rows of `prediction-8-10/candidates.tsv`, all on image
  `c4d_250922_235228_ooi_M464_v1_ibis`; the nine other `candidates.tsv` files have no row.
- Protocol 1.0 gate: the 36 kept reports, counted again at 200 px with the function of
  `scripts/prediction_sample.py` at the same commit:

  ```bash
  cd scripts && python -c "
  import json, sys, pathlib, prediction_sample as ps
  files = [p for d in sys.argv[1:] for p in pathlib.Path(d).glob('c4d_*.json')]
  count = sum(len(ps.candidates(json.loads(p.read_text()))) for p in files)
  print(len(files), 'reports,', count, 'candidates at 200 px')
  " ../artifacts/prediction-*-10
  ```

  It prints `36 reports, 0 candidates at 200 px`. The run made under that gate before
  version 1.1 existed (<https://github.com/Fizioh/satlint/actions/runs/51595155673>,
  commit 231f08c61dabb182aab3b8d3344da4eacdbc7152, the same command without `--protocol`)
  also gave 0 candidates, on 35 images: the 36th, `c4d_251216_004414_ooi_M517_v1_ibis`,
  failed on a server error of SatChecker.

## Results

TBD.

| Claim | Threshold | Result | Pass |
| --- | --- | --- | --- |
| Predictions follow the real trail across the track | median cross-track offset ≤ 10 arcsec, elements < 2 days old | TBD | TBD |
| The corridor means what it says | coverage ≥ 90% on the held-out half | TBD | TBD |
| Check: objects predicted by both satlint and SatChecker | expected ≥ 98% | TBD (three shares: both, satlint only, SatChecker only) | — |

## Error analysis

**The check against SatChecker.** `prediction_sample.py compare` asks SatChecker's
field-of-view service for the same site, start time and duration, and counts an object
when one of its positions, or the segment between two consecutive ones, falls inside the
image. It prints the three counts the protocol asks for: objects predicted by both, by
satlint only and by SatChecker only.

TBD: no output of this check has been kept (the Prediction sample workflow has no
`compare` step), so no figure and no explanation of a difference is given here. An
earlier draft of this report (commit 4fb28c165430540f8a837ab3a6017d08e4ec2742) gave
figures from runs of this check whose output was not kept; on DECam they were below the
expected share. The comparison also changed after the DECam run above: #51 joins
SatChecker's samples, a second apart, so that a satellite that crosses a small image
between two of them is counted, and #52 asks SatChecker in windows below its cap on
positions. To be run on a commit that has both, on the reports and headers of a kept run,
with its own output kept:

```bash
python scripts/prediction_sample.py compare artifacts/prediction-*-10
```

TBD: the offsets, once the candidates are checked by eye.

## Limitations

Those of the protocol, plus: fewer images than the protocol asked for (seasons), one CCD
per DECam image.

The DECam figures were measured on commit 2cfbe4dc93f7837c3004ad9a9770c2bc22d6b564 and
describe that commit only. Since then the detection has changed on `main` (#55, #57, #58),
so the streaks, and the candidates with them, can differ; #64, still open on 2026-12-29,
changes the illumination flag (`sunlit`) that the gate uses. The artifacts are kept
90 days: after 2027-03-24 these figures need a new run.

## Changes since the previous report

First report.
