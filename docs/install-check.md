# Install check

How satlint installs on a clean machine, checked by the Install check workflow
(`.github/workflows/install-check.yml`): a new virtual environment on each system, satlint
installed with every extra (`pip install "satlint[hough,mrt,parquet,plot,mcp]"`), the
installed commands run, then the test suite run against the installed package.

| System | Python 3.11 | Python 3.13 |
| --- | --- | --- |
| Linux (ubuntu-latest) | pass | pass |
| macOS (macos-latest) | pass | pass |
| Windows (windows-latest) | pass | pass |

- Installed from: the wheel built from commit 421a957 (satlint is not on PyPI yet)
- Run: <https://github.com/Fizioh/satlint/actions/runs/51831169253>, 2026-12-25. The
  macOS / Python 3.13 job waited for a GitHub runner and was started again twice in the
  same run; it never failed a step.
- "pass" means: installed with every extra, `satlint --version` and a one-trial
  `satlint-bench` ran, and the test suite passed against the installed package (the tests
  of the archive and prediction sampling scripts excluded, since those scripts are not
  shipped).

The table is filled from a run of the workflow, with its link; it is run again for each
release.
