# Contributing to satlint

Thanks for your interest in satlint. This guide explains how to propose a change.

## Before you start

- For anything larger than a typo, open an issue first so we can agree on the approach.
- Keep each pull request focused on one change.
- Be kind and constructive in issues and reviews.

## Workflow

1. Fork the repository and create a branch from `main`, named after the change:
   `feat/hough-detector`, `fix/wcs-sip-distortion`, `docs/readme-install`.
2. Make your change, with tests when you change behaviour.
3. Run the checks locally (see below).
4. Open a pull request against `main`, reference the issue, and describe what changed and why.

`main` must always pass CI. Pull requests are merged with squash, so the pull request title
must itself follow the commit convention below.

## Commit messages

satlint follows [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/):

```
<type>(<optional scope>): <short summary>

<optional body: what and why, wrapped at 72 characters>

<optional footer: Refs #12, BREAKING CHANGE: ...>
```

Rules:

- Write in English, in the imperative mood: "add", not "added" or "adds".
- Summary in lower case, no final period, 72 characters at most.
- One logical change per commit.
- Reference the related issue in the footer when there is one: `Refs #12` or `Closes #12`.
- Mark breaking changes with `!` after the type (`feat(catalog)!: ...`) and a
  `BREAKING CHANGE:` footer.

Types:

| Type | Use for |
| --- | --- |
| `feat` | a new feature for users |
| `fix` | a bug fix |
| `docs` | documentation only |
| `test` | adding or fixing tests |
| `refactor` | code change that neither fixes a bug nor adds a feature |
| `perf` | performance improvement |
| `build` | packaging, dependencies |
| `ci` | continuous integration |
| `chore` | maintenance that fits none of the above |

Suggested scopes: `fits`, `ephemeris`, `predict`, `detect`, `match`, `catalog`, `cli`, `mcp`,
`docs`, `ci`.

Examples:

```
feat(predict): project satellite tracks onto the image with astropy.wcs
fix(fits): read the exposure start time from DATE-OBS when MJD-OBS is missing
docs: describe the reference datasets
test(match): cover streaks with no predicted counterpart
```

## Running the checks locally

Set up the environment as described in the README, then:

```bash
pre-commit install           # once: runs ruff and the commit message check
ruff check .
ruff format --check .
pytest
```

CI runs the same checks on every push and pull request. Tests must not use the network:
mock HTTP calls, build synthetic data in the tests, and keep any small real file in
`tests/fixtures/`.

## Data

- Never commit downloaded data (FITS images, orbital elements, catalogues).
- Any new data source must come with its licence, required attribution and
  redistribution terms in `DATA_LICENSES.md`.

## Secrets

Never commit credentials. Space-Track credentials are read only from environment variables;
document any new variable in the README.

## AI assistance

AI assistance is welcome. Say so in the pull request description, and make sure you can
explain every line you submit. See [docs/development-process.md](docs/development-process.md)
for how work is split between coding agents and human review.

## Licence

By contributing, you agree that your contributions are released under the
[MIT License](LICENSE).
