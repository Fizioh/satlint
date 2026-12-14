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

> **Status: pre-alpha, nothing to run yet.** The repository is being set up. No accuracy
> figure is published until a validation report backs it (see
> [Measuring accuracy](#measuring-accuracy)).

## Commands and MCP tools

Planned. The table below is the target of the first versions; see the [roadmap](#roadmap).

| Command / tool | Input | Output |
| --- | --- | --- |
| `predict` | a FITS image (WCS, exposure time, observatory) | the expected track of each satellite in the field, in pixels, with an uncertainty corridor and an illumination flag |
| `lint` | a FITS image | a streak mask, a catalogue of detected streaks matched to known objects, and the unmatched streaks |
| `query_catalog` | a sky position and radius, a constellation or an archive | catalogued streaks |

## Try it in one command

Planned for the first release on PyPI.

## Use with an MCP client

Planned (MCP server, after the catalogue).

## Python API

Planned.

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
`$SATLINT_DATA_DIR/elements/`: CelesTrak files for 6 hours, SatChecker files for good, since
elements at a past epoch do not change. Space-Track is not used yet.

## Outputs

Planned: a mask written as a separate FITS file by default (`--write-dq` to write it into the
image's data quality extension), a Parquet catalogue of streaks and a VOTable export.

## Measuring accuracy

Every figure satlint publishes comes from a report in `docs/validation/`, with a protocol
committed before the measurement and a single command to reproduce it. A disappointing
result is published as is. No report yet.

## What satlint does not do (yet)

- It does not run: the prediction engine is the first milestone.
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
| [Space-Track.org](https://www.space-track.org) | fallback source of orbital elements (account needed) | planned |
| [ZTF](https://irsa.ipac.caltech.edu/Missions/ztf.html) (IRSA) | main reference images | planned |
| [HST ACS](https://archive.stsci.edu) (MAST) | comparison with acstools | planned |
| [DECam](https://astroarchive.noirlab.edu) (NOIRLab) | deep ground-based images | planned |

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
| Unit | `tests/` | nothing: no network access, HTTP is mocked, fixtures in `tests/fixtures/` | `pytest` |

CI runs the linter and the tests on Python 3.11 and 3.13 for every push and pull request. A
`package` job also builds the sdist and wheel, checks their metadata with
`twine check --strict`, installs the wheel alone in a clean environment and runs the
installed command, so what would be published to PyPI is tested as such.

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
