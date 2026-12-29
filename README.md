# satlint

[![CI](https://github.com/Fizioh/satlint/actions/workflows/ci.yml/badge.svg)](https://github.com/Fizioh/satlint/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Which satellites crossed this exposure, and where they left a trail.**

satlint is an open source toolkit that predicts, detects and catalogs satellite
contamination in astronomical images. Given a FITS image, it computes where known
satellites should have crossed the exposure, looks for their trails there, and returns a
mask, a catalogue of trails and the list of trails that no known object explains.

It is built for observatories, survey teams, amateur astronomers and researchers who study
the impact of satellite constellations on the night sky. It uses only public orbital
elements and public archive images.

> **Status: pre-alpha, validation under way.** `satlint predict` lists the satellites
> expected to cross an image and their tracks in pixels; `satlint lint` detects the streaks
> and matches them with those predictions. Both are tested on synthetic images and orbits,
> and run on samples of real ZTF, DECam and HST images; the two validation reports are in
> draft. No accuracy figure is published until a report backs it (see
> [Measuring accuracy](#measuring-accuracy)).

## Commands and MCP tools

| Command / tool | Input | Output | Status |
| --- | --- | --- | --- |
| `predict` / `predict_trails` | a FITS image (WCS, exposure start and duration, observatory) | each satellite expected to cross the image: track in pixels with entry and exit times, source and age of the orbital elements, illumination flag | available |
| `lint` / `lint_image` | a FITS image | the detected streaks, each matched to a known object or flagged as unmatched, the predicted tracks not detected, and a mask of the streaks | available (Hough and findsat_mrt detectors) |
| `query_catalog` | a sky position and radius, a constellation or an archive | catalogued streaks | planned (v0.4) |

`predict --corridor FILE` adds the uncertainty corridor of each track, from the age of the
elements and a table of widths that you give. satlint ships no widths yet: they wait for
the prediction report (see [Measuring accuracy](#measuring-accuracy)).

## Try it in one command

Until the first release on PyPI, [uv](https://docs.astral.sh/uv/) can fetch and run satlint
from GitHub, from any directory:

```bash
uvx --from git+https://github.com/Fizioh/satlint satlint predict image.fits
```

On a synthetic test image, with synthetic orbits in `demo.tle`
(`satlint predict demo.fits --elements demo.tle`):

```text
demo.fits: 2026-03-01T13:19:30.000 UTC, 30 s, Palomar Observatory; 6 objects checked, 1 expected to cross
 NORAD  name                     lit  enters (UTC)                px  elements
 70001  TEST-70001               yes  2026-03-01T13:19:44.290   1073  file:demo.tle, +0.6 d
```

- The image needs a celestial WCS, an exposure start (`DATE-BEG`, `DATE-OBS`, `SHUTOPEN` or
  `MJD-OBS`) and an exposure time (`EXPTIME`). The observatory is read from `OBSGEO-*` or
  `OBSLAT`/`OBSLON`/`OBSALT`, or recognised from
  `TELESCOP`/`INSTRUME` for ZTF (Palomar), DECam (Cerro Tololo) and HST; otherwise give it
  with `--site LAT,LON,HEIGHT`.
- `--elements FILE` uses a two- or three-line element file instead of downloading elements
  (see [Configuration](#configuration)), which also lets satlint run offline.
- `--png FILE` also draws the image with the predicted tracks, to check them by eye
  (orange: sunlit, blue: in the Earth's shadow); it needs the `plot` extra
  (`pip install "satlint[plot]"`).
- `--corridor FILE` gives each track its uncertainty corridor: the half-width across the
  track, in arcseconds and in pixels, for the age of its elements. `FILE` is a CSV table
  with the columns `age_min_days`, `age_max_days` and `half_width_arcsec`; a track takes
  the row whose bin holds the absolute age of its elements
  (`age_min_days <= |age| < age_max_days`), and has no corridor when no row does. satlint
  ships no widths: until the prediction report publishes measured ones, the table is yours.
- `--json` prints the full result, `--hdu N` picks an extension, `--step S` sets the sampling
  step in seconds (default 1). Input errors exit with status 2 and a message.
- HST images are seen from HST: satlint follows the telescope with its own orbital elements
  (NORAD 20580), from the same catalogue as the satellites, over the exposure. The two ACS
  chips are separate extensions (`--hdu 1` and `--hdu 4` in `_flc` files). Other telescopes
  in orbit are not known yet.

`satlint lint` adds detection to the prediction. On a synthetic image with one predicted
satellite trail and one streak that no known object explains
(`satlint lint demo.fits --elements demo.tle --mask mask.fits`):

```text
demo.fits: 2 streaks detected, 1 matched with a known object; 1 predicted (6 objects checked), 0 not detected
  (   307,     9) -> (   688,   989)   1051 px  SNR    166  70001 TEST-70001
  (   698,   651) -> (   102,   899)    646 px  SNR    129  UNMATCHED
```

- A streak matches a prediction when it runs in the same direction and lies within
  `--match-px` pixels (default 20) across the predicted track; it may start and end earlier
  or later along it, because that is where the error of public orbital elements goes.
- Predicted tracks with no detected streak are listed as "not detected", with their
  illumination flag: a satellite in the Earth's shadow leaves no trail.
- `--mask FILE` writes a FITS file with the image WCS, 1 on the detected streaks.
  `--write-dq` also sets a bit on those pixels in the image's own `DQ` extension, leaving
  the other bits as they are, or adds a `DQ` extension if there is none; it changes the
  file. The bit is 16384 by default, the satellite bit of acstools (`--dq-bit`).
- `--catalog FILE` writes the streak catalogue, as Parquet (`.parquet`, needs
  `pip install "satlint[parquet]"`) or VOTable (`.vot`, for TOPCAT and Aladin).
- `--detector NAME` picks the detector: `hough` (default, needs
  `pip install "satlint[hough]"`) or `mrt` (slower; how the two compare is what `satlint-bench` measures; needs
  `pip install "satlint[mrt]"`).
- Along each predicted track, a matched filter also looks for trails too faint for the
  detector: the image is averaged (median) along lines parallel to the track, for every
  offset within `--match-px`, and the profile is filtered with the expected cross-section
  of a trail. A trail found this way is reported with the detector `matched-filter`.
  `--no-guided` turns it off.

## Use with an MCP client

`pip install "satlint[mcp]"` adds `satlint-mcp`, an MCP server over stdio with two tools:
`predict_trails` and `lint_image`, which take the same inputs as `satlint predict` and
`satlint lint` and return the same JSON. For a desktop client that reads a JSON
configuration (for example `claude_desktop_config.json`), point it at the command and at
the folder that holds your images:

```json
{
  "mcpServers": {
    "satlint": {
      "command": "/path/to/satlint/.venv/bin/satlint-mcp",
      "args": ["--root", "/path/to/your/images"]
    }
  }
}
```

The tools read images and element files only under `--root` (default: the folder the
server starts in) and never change them: no mask, catalogue or DQ bit, which stay with the
command line. Paths are given relative to that folder. Without an element file, the tools
download orbital elements and keep them in the cache of
[Configuration](#configuration), like the command line.

## Python API

```python
from satlint.fits import read_exposure
from satlint.predict import predict
from satlint.sources import elements_for

exposure = read_exposure("image.fits")
for track in predict(exposure, elements_for(exposure.mid)):
    print(track.norad_id, track.name, track.enters.isot, round(track.length_px))
    for s in track.segments:  # pixel coordinates, 0-based, with entry and exit times
        print(s.x0, s.y0, s.x1, s.y1, s.t0.isot, s.t1.isot)
```

All satellites are propagated at once with SGP4 over the exposure, seen from the observatory
and projected with the image WCS. Simplifications, small compared with the error of public
orbital elements: geometric directions (no annual aberration correction, up to about 20
arcseconds), a cylindrical Earth shadow for the illumination flag, and the exposure taken as
one continuous interval.

How the detectors compare with acstools, Rubin's `MaskStreaksTask` and ASTA, and why
satlint uses only the first: [docs/detectors.md](docs/detectors.md). What satlint takes
from SatChecker: [docs/satchecker.md](docs/satchecker.md).

Streak detectors share one interface: a function that takes the image as an array and
returns the streaks found, as segments in pixels with a signal-to-noise ratio. satlint ships
two: `hough` (`pip install "satlint[hough]"`) and `mrt`, the modified Radon transform of
acstools' findsat_mrt (`pip install "satlint[mrt]"`). Other packages can add theirs through
the `satlint.detectors` entry point group.

```python
from astropy.io import fits
from satlint.detect import detector

data = fits.getdata("image.fits")
for s in detector("hough")(data):
    print(round(s.x0), round(s.y0), round(s.x1), round(s.y1), round(s.snr))
```

The Hough detector removes a smooth background (medians of 32-pixel blocks), keeps pixels
2 sigma above it, measures each candidate against the level just beside it (so that
nebulae and galaxies are not taken for streaks), joins the collinear pieces it
finds, follows each line to where its signal starts and stops, and rejects rows of stars by
asking for a continuous signal along the streak, also once pieces are joined, and, for a
streak shorter than 150 px, along nearly all its length. Its search samples pixels at
random, so it runs three times and keeps what at least two runs find. A streak must also be
narrow: 6 to 8 pixels away on each side, the level is below half the level on it. It misses
faint streaks: finding them along the predicted tracks is the job of the matched filter of
`satlint lint`.

`satlint lint` and `satlint-bench` then drop, for every detector and for the matched
filter, the streaks that run along the detector rows or columns (within 2°) and pass within
5 pixels of a pixel that is not sky: a non-finite one or, when the header gives the
saturation level (`SATURATE`), a saturated one. Bleed trails, diffraction spikes aligned
with the detector, the row and column artifacts of saturated stars and bad columns look like
that. A satellite trail is lost this way only if it is that close to a row or a column and
also crosses a saturated star or a bad column. For the blind detectors (not the matched
filter), two more kinds of streak are dropped: those shorter than 300 pixels that pass that
close to a pixel that is not sky, at any angle (spikes and halos of saturated stars), and
those whose two ends lie within 15 pixels of the same side of the image (they run along the
edge, where the background is estimated worst). From Python,
`satlint.detect.find("hough", data, saturation)` does the same.

The `mrt` detector runs findsat_mrt with its own checks (signal-to-noise ratio, width,
persistence along the trail). The transform grows fast with the image size, so an image
larger than 512 pixels on a side is first averaged by blocks. The lines it returns cross
the whole image and can be a fraction of a degree off: satlint adjusts each line to the
signal, then places the ends where the signal is, to within a few reduced pixels. On a
3080 × 3072 image it takes about 10 seconds on one core.

## Configuration

satlint is meant to work without any account. Settings are read from environment variables
(see [.env.example](.env.example)):

| Variable | Default | Use |
| --- | --- | --- |
| `SATLINT_DATA_DIR` | `~/.cache/satlint` | cache of orbital elements |
| `SPACETRACK_USER`, `SPACETRACK_PASSWORD` | unset | optional fallback source of orbital elements |

Orbital elements come from CelesTrak when the exposure is within 3 days of now (the active
catalogue, with the operator-based supplemental elements replacing the general ones for
Starlink), and otherwise from SatChecker, which returns for each object the element set
nearest to the exposure within 14 days. Downloads are cached under
`$SATLINT_DATA_DIR/elements/`: CelesTrak files for 6 hours, SatChecker files for good once
the exposure is more than 14 days old (until then a newer element set can still be
published, so the copy is kept 6 hours). CelesTrak refuses repeated downloads of the same
data (HTTP 403): satlint then uses its cached copy if it is less than 3 days old, and
otherwise falls back to SatChecker. If SatChecker fails too and a Space-Track.org account
is configured, current elements come from Space-Track (one login and one query, cached
6 hours, well within its usage limits).

The CelesTrak active catalogue holds working satellites only, while SatChecker and
Space-Track also return rocket bodies and debris. On an exposure within 3 days of now, a
trail left by a rocket body is therefore reported as unmatched.

## Outputs

`satlint predict --json` returns the image, exposure and site it used, the number of objects
checked, and for each track: NORAD id, name, illumination flag, entry and exit times, length
in pixels, the source, epoch and age (days, positive when older than the exposure) of the
elements, the segments in pixels, and `corridor`: the half-width of the uncertainty corridor
in arcseconds and in pixels, or null without `--corridor` or when the table does not cover
the age of the elements.

`satlint lint --json` returns the same fields, the detector used, each detected streak (ends
in pixels, length, signal-to-noise ratio, status `matched` or `unmatched`, and for a match the
NORAD id, name, distance across the track and angle difference), and the NORAD ids of the
predicted tracks that were not detected. `--mask FILE` writes the streak mask as a separate
FITS file.

The streak catalogue (`--catalog`) has one row per detected streak: image, HDU, exposure
start and duration, detector, both ends in pixels and in sky coordinates (ICRS, from the
image WCS), length, signal-to-noise ratio, status, and for a matched streak the NORAD id,
name, distance across the track, angle difference, source and age of the elements and the
illumination flag. Values that do not apply are null. Each column carries a description,
and the satlint version and observatory are in the file metadata.

## Measuring accuracy

**Publication rule.** Every figure satlint publishes, here or anywhere else, follows four
steps:

1. A protocol in `docs/validation/` states the question, the data, the metrics and the
   thresholds a claim must meet. It is fixed and dated **before** the measurement.
2. The measurement is made under that protocol, by a single command that anyone can rerun.
3. The report is published in `docs/validation/` **whatever the result**: a disappointing
   result is published as is, and a claim whose threshold is not met is not made.
4. A protocol is never changed after a run to fit its results: a change is a new version,
   dated, with its reason, and the results of every version stay published.

No report yet.

Detection is measured by injection and recovery: `satlint-bench` adds synthetic trails of
known brightness to an image (a real archive image, or noise), runs the detectors, and
reports for each brightness the share of trails recovered, with a 95% interval, and the
false positives per trial. The protocol is
[docs/validation/injection-recovery-protocol.md](docs/validation/injection-recovery-protocol.md),
fixed on 2026-12-14.

The accuracy of the predicted tracks, and the width of the uncertainty corridor, will be
measured on real trails in ZTF and DECam images under
[docs/validation/prediction-protocol.md](docs/validation/prediction-protocol.md), fixed on
2026-12-14.

```bash
satlint-bench --detectors hough,mrt --peaks 0.5,1,2,4,8 --trials 200 --output rows.csv
```

`--false-positives fp.csv` also writes where each false streak is (detector, brightness,
trial, ends, signal-to-noise ratio), to look at them on the image.

The uncertainty corridor will rest on how fast orbital elements lose accuracy with age. The
`satlint-consistency` command measures it with the usual method: propagate older elements to
the epoch of newer ones and compare, split into in-track, cross-track and radial errors.

```bash
satlint-consistency old.tle new.tle --output differences.csv
```

It prints the median and 95th percentile of each component by age bin. The newer elements
stand in for the truth, so these figures are a lower bound. The live data workflow runs it
on SatChecker snapshots 1 to 14 days apart; its numbers stay in the run summary until a
validation report uses them.

## What satlint does not do (yet)

- Faint streaks with no prediction are missed: the Hough detector needs a streak a few sigma
  above the noise, and the matched filter only searches along predicted tracks.
- Crowded fields and bright nebulae still give false streaks: short chains of stars or
  galaxies, filaments, the halos of the brightest stars. They are reported as unmatched.
- No corridor widths yet: `predict --corridor` needs a table of widths, and satlint ships
  none until the prediction report backs them. Without it, a track is the nominal position
  from the elements.
- HST is the only telescope in orbit satlint knows.
- No detection of unknown objects beyond flagging trails that no known satellite explains.
- No radio frequency interference analysis (planned for a later phase).
- No hosted service: everything runs locally.

## Roadmap

Work is split into phases. Each phase ends with a release.

**P0: set-up.** Repository, CI, documentation, state of the art.

**P1: prediction engine (target v0.1).**
- Read the FITS header: WCS, exposure start and duration, observatory
- Orbital elements valid at the exposure date (SatChecker, CelesTrak, Space-Track fallback), cached locally
- SGP4 propagation during the exposure, projection to pixels, illumination
- Uncertainty corridor from the age of the elements
- `satlint predict`, validated against SatChecker

**P2: detection and matching (target v0.2).** Existing detectors as plugins, matching of
predicted and detected trails, mask and Parquet catalogue.

**P3: prediction-guided detection (target v0.3).** A matched filter along the predicted
corridor to recover faint trails, measured by injection and recovery.

**P4: scale (target v0.4).** Batch processing of public archives, catalogue published on
Hugging Face, MCP server.

**P5–P6 (target v1.0).** Radio module prototype, documentation, PyPI release.

## Data sources

| Source | Used for | Status |
| --- | --- | --- |
| [IAU CPS SatChecker](https://satchecker.readthedocs.io) | historical orbital elements, independent check of predictions | used by `satlint.sources`, cached locally |
| [CelesTrak](https://celestrak.org) GP and supplemental GP | current orbital elements, operator-based elements for Starlink | used by `satlint.sources`, cached locally |
| [Space-Track.org](https://www.space-track.org) | last fallback for current orbital elements (free account, credentials from the environment only) | used by `satlint.sources`, cached locally |
| [ZTF](https://irsa.ipac.caltech.edu/Missions/ztf.html) (IRSA) | main reference images | `scripts/ztf_sample.py` runs satlint on a small sample (`night` or `twilight`, chosen by position and time only) in the Archive sample workflow; reference trails from `scripts/prediction_sample.py` |
| [HST ACS](https://archive.stsci.edu) (MAST) | comparison with acstools | `_flc` files read, seen from HST; tried on one image |
| [DECam](https://astroarchive.noirlab.edu) (NOIRLab) | deep ground-based images | `scripts/decam_sample.py` (first CCD of public `instcal` images) in the Archive sample workflow; in the injection-recovery and prediction samples |

Downloaded data is never committed to this repository. Each source's licence, required
attribution and usage limits are listed in [DATA_LICENSES.md](DATA_LICENSES.md).

## Development setup

Requirements: Python 3.11 or later, Git. [uv](https://docs.astral.sh/uv/) is recommended.

```bash
git clone https://github.com/Fizioh/satlint.git
cd satlint

uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"     # or: pip install -e ".[dev]"
pre-commit install

ruff check .
ruff format --check .
pytest
```

### Tests

| Level | Where | Needs | Run with |
| --- | --- | --- | --- |
| Unit | `tests/` | nothing: no network access, HTTP is mocked, synthetic images and orbits built by the tests | `pytest` |
| Live | `tests/live/` | network access to CelesTrak and SatChecker | `SATLINT_LIVE=1 pytest -m live -s` |

CI runs the linter and the tests on Python 3.11 and 3.13 for every push and pull request. A
`package` job also builds the sdist and wheel, checks their metadata with
`twine check --strict`, installs the wheel alone in a clean environment and runs the
installed command, so what would be published to PyPI is tested as such.

A separate workflow, **Live data check** (`.github/workflows/live-data.yml`), calls the real
services: it downloads the current CelesTrak elements (with the Starlink supplemental set)
and SatChecker elements at a past date, checks their counts, sources and ages, and predicts
the track of the ISS for an observer right under it. It runs by hand (Actions tab, "Run
workflow"), every Monday, and on pull requests that change the download code; its results
are in the run summary.

Releases are published to PyPI by the `Release` workflow when a version tag is pushed; the
steps are in [docs/releasing.md](docs/releasing.md).

## Technical note

Planned at the end of P3.

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first: it explains
the branch workflow, the commit message convention
([Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/)) and how to run the
checks locally. How work is split between the maintainer and AI coding agents is described in
[docs/development-process.md](docs/development-process.md) and [AGENTS.md](AGENTS.md).

## Citation

If you use satlint in your work, please cite it with the metadata in
[CITATION.cff](CITATION.cff).

## Licence

Code is released under the [MIT License](LICENSE). Data sources keep their own licences.
