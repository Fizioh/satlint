# Releasing

satlint follows [Semantic Versioning](https://semver.org/) and keeps a
[changelog](../CHANGELOG.md) in the Keep a Changelog format. Releases are cut from `main`
and published to PyPI only.

## Before the release

1. CI is green on `main` (lint, tests on Python 3.11 and 3.13, package build and install
   check).
2. The live data check (`.github/workflows/live-data.yml`) has passed on `main` within the
   last week.
3. Everything the version promises is merged, and every figure in the README comes from a
   report in `docs/validation/`.

## One-time setup for PyPI

The `Release` workflow (`.github/workflows/release.yml`) publishes with
[trusted publishing](https://docs.pypi.org/trusted-publishers/): no API token is stored.
Once, before the first release:

1. On PyPI, *Your account > Publishing > Add a new pending publisher*: project name
   `satlint`, owner `Fizioh`, repository `satlint`, workflow `release.yml`, environment
   `pypi`.
2. On GitHub, *Settings > Environments > New environment* named `pypi` (optionally with
   a required reviewer, so that every upload is approved by hand).

## Cut the release

1. On a branch `chore/release-x.y.z`:
   - set `__version__` in `src/satlint/__init__.py`;
   - in `CHANGELOG.md`, rename `[Unreleased]` to `[x.y.z] - YYYY-MM-DD`, add an empty
     `[Unreleased]` section above it and the comparison links at the bottom.
2. Open a pull request titled `chore(release): x.y.z`, wait for CI, squash merge.
3. Tag the merge commit and push the tag:

   ```bash
   git switch main && git pull
   git tag -a vx.y.z -m "satlint x.y.z"
   git push origin vx.y.z
   ```

   The `Release` workflow checks that the tag matches `__version__`, builds, and uploads
   to PyPI. Then check `uvx satlint --version` from a clean machine.
4. Create the GitHub release from the tag, with the changelog section of the version as
   notes.

## After the release

- Check that the README installation commands work with the published package.
