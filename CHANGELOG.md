# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Project scaffolding and community documentation.
- `satlint-bench --summarize` prints the table for per-trial CSVs from several runs, and a
  Bench workflow runs the injection-recovery protocol, one job per image and brightness.
- HST images: the observer is HST itself, followed with its own orbital elements.

### Changed

- `satlint lint` matches a streak with a track within 20 arcseconds across it by default
  (`--match-arcsec`), converted with the image scale, instead of 20 pixels: the same
  tolerance on the sky for ZTF, DECam and HST. `--match-px` still gives pixels.

### Fixed

- Images whose WCS keeps lookup-table distortions in other extensions (HST `_flc` files)
  are read with them, instead of failing with "no celestial WCS".
- Downloads of orbital elements are retried once after a 502, 503 or 504 answer, as after a
  timeout: SatChecker returns these during short outages.
- Saturated stars no longer give false streaks when the header gives the saturation level
  (`SATURATE`): streaks along the detector rows or columns that touch saturated or
  non-finite pixels are dropped.
- The Hough detector no longer reports short chains of stars or galaxies: a streak shorter
  than 150 px must stand above the noise on nearly all its length.
- The Hough detector no longer joins separate pieces on one line (two stars, say) into one
  long streak: the joined streak must be continuous.

[Unreleased]: https://github.com/Fizioh/satlint/commits/main
