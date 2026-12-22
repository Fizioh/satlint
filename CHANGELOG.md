# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Project scaffolding and community documentation.
- `satlint-bench --summarize` prints the table for per-trial CSVs from several runs, and a
  Bench workflow runs the injection-recovery protocol, one job per image and brightness.

### Fixed

- Saturated stars no longer give false streaks when the header gives the saturation level
  (`SATURATE`): streaks along the detector rows or columns that touch saturated or
  non-finite pixels are dropped.
- The Hough detector no longer joins separate pieces on one line (two stars, say) into one
  long streak: the joined streak must be continuous.

### Fixed

- Downloads of orbital elements are retried once after a 502, 503 or 504 answer, as after a
  timeout: SatChecker returns these during short outages.
- Saturated stars no longer give false streaks when the header gives the saturation level
  (`SATURATE`): streaks along the detector rows or columns that touch saturated or
  non-finite pixels are dropped.
- The Hough detector no longer joins separate pieces on one line (two stars, say) into one
  long streak: the joined streak must be continuous.

[Unreleased]: https://github.com/Fizioh/satlint/commits/main
