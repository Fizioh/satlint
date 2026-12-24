# Install check

How satlint installs on a clean machine, checked by the Install check workflow
(`.github/workflows/install-check.yml`): a new virtual environment on each system, satlint
installed with every extra (`pip install "satlint[hough,mrt,parquet,plot,mcp]"`), the
installed commands run, then the test suite run against the installed package.

| System | Python 3.11 | Python 3.13 |
| --- | --- | --- |
| Linux (ubuntu-latest) | TBD | TBD |
| macOS (macos-latest) | TBD | TBD |
| Windows (windows-latest) | TBD | TBD |

- Installed from: TBD (the wheel of a commit, until satlint is on PyPI; then PyPI)
- Run: TBD

The table is filled from a run of the workflow, with its link; it is run again for each
release.
