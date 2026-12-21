# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Project scaffolding and community documentation.

### Fixed

- Downloads of orbital elements are retried once after a 502, 503 or 504 answer, as after a
  timeout: SatChecker returns these during short outages.

[Unreleased]: https://github.com/Fizioh/satlint/commits/main
