# Development process

satlint is built by one maintainer working with AI coding agents. This document
describes how work is split between them, what is checked automatically, and
what is always reviewed by a human. It applies to every contribution, including
external ones.

## Principles

1. A human is accountable for every merged change.
2. A claim in the README or the docs is backed by a reproducible measurement
   on real data, published under docs/validation/.
3. Pull requests are small and address one concern.
4. Negative results are published.

## Workflow

1. Issue. States the problem, the acceptance criterion ("done when") and what
   is out of scope.
2. Implementation. An agent or a human opens a pull request that references
   the issue.
3. Automated checks. The pull request must pass every blocking check below.
4. Human review. The maintainer reads the diff and, when the change affects a
   published number, runs it on real data.
5. Merge. The issue is closed with a link to the evidence (pull request,
   validation report or demo).

## Who does what

| Area | Coding agents | Human maintainer |
| --- | --- | --- |
| Scoped implementation | Write code and tests | Review the diff |
| Architecture decisions | Propose options in an issue | Decide and write the ADR |
| Validation | Run the scripts | Write the protocol first, read the results, publish the report |
| Data sources and licences | List candidates | Verify the terms |
| Releases | Prepare the changelog | Tag and publish |
| Secrets and deployment credentials | No access | Sole owner |

## Automated checks

| Check | Tool | Blocks merge |
| --- | --- | --- |
| Lint and format | ruff | Yes |
| Type checking | TBD | TBD |
| Unit tests | pytest | Yes |
| Integration tests | TBD | TBD |
| Package build | uv build + twine check | Yes |

## Verification log

What human verification caught after agents reported a task as done.

| Date | What was checked | Finding | Issue or pull request |
| --- | --- | --- | --- |
| TBD | TBD | TBD | TBD |

## Metrics

Updated at each release. Numbers are measured, not estimated; TBD until measured.

| Release | Period | Merged PRs | PRs reworked or rejected in review | Defects found by verification | Human hours | Agent cost |
| --- | --- | --- | --- | --- | --- | --- |
| 0.1.0 | TBD | TBD | TBD | TBD | TBD | TBD |

## AI assistance policy for contributors

- AI assistance is welcome.
- Say so in the pull request description.
- You are responsible for what you submit. Do not submit code you cannot explain.
- Do not submit numbers that the repository cannot reproduce.

## Related documents

- AGENTS.md: instructions given to coding agents in this repository
- CONTRIBUTING.md: how to contribute
- docs/adr/: architecture decision records
- docs/validation/: validation reports
