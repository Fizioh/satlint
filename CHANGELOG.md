# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Project scaffolding and community documentation.
- `satlint-bench --summarize` prints the table for per-trial CSVs from several runs, and a
  Bench workflow runs the injection-recovery protocol, one job per image and brightness.
- `satlint-bench --false-positives CSV` writes the ends of each false streak; the Bench
  workflow keeps them as an artifact.
- HST images: the observer is HST itself, followed with its own orbital elements.
- `satlint predict --corridor FILE` (and `predict(..., corridor=...)`) gives each track the
  half-width of its uncertainty corridor across the track, in arcseconds and pixels, from
  the age of its elements and a table of widths by age that the caller gives. No widths
  ship with satlint.

### Changed

- The Hough detector runs its random search three times and keeps the streaks that at
  least two runs find: chance alignments that one run reports are dropped. About three
  times slower.
- The blind detectors also drop streaks shorter than 300 px that touch a saturated or
  non-finite pixel at any angle, and streaks running along an image edge.
- The Hough detector keeps a streak only if it is narrow: 6 to 8 px away on each side,
  the level must be below half the level on it (edge-on galaxies and the edges of glows
  are not).

### Fixed

- `satlint-bench` no longer counts as a false positive a trail already in the image that a
  detector finds again with other ends once a trail is injected: a streak within 20 px of
  the line of one found before injection, or with both ends within 20 px of it, is set
  aside, as the protocol says.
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
