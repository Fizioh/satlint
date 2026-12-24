# SatChecker: what satlint uses and what to watch

[SatChecker](https://satchecker.readthedocs.io/) is the IAU CPS service that predicts
satellite positions for astronomers. satlint uses it as a data source and does not copy it
(ADR-0001, proposed). This note records what was checked on 2026-12-24, against the
documentation of SatChecker 1.9.0 and by calling the service.

## What satlint uses

- `GET /tools/tles-at-epoch/` (`format=txt`): the orbital elements of every object at a
  past epoch. satlint calls it for exposures more than 3 days old (`satlint.sources`).
- Nothing else for now. The field-of-view endpoints below are useful to compare
  predictions, not to make them.

## Data

- Sources: Space-Track and CelesTrak, the CelesTrak supplemental elements included
  (operator data, such as SpaceX's). Space-Track is the default unless `data_source` is set.
- History: the documentation says July 2019, but `tles-at-epoch` also answers for older
  dates: on 2026-12-24 it returned elements for 2005-02-01 (an HST exposure). How complete
  the old catalogues are is not documented.
- Selection: the element set closest to the requested date, within 14 days, before or after
  unless `before_only` is set. SatChecker's own notes say elements are good for two weeks
  at most.
- Accuracy, as SatChecker states it: public LEO elements are often off by several
  arcminutes, sometimes up to a degree, worse with age, after launches and during space
  weather. satlint's uncertainty corridor has to take this into account; it is
  measured under [the prediction protocol](validation/prediction-protocol.md), not here.
- Frame: RA/Dec in ICRF.
- Limits: 1000 positions per request. No rate limit or quota is documented. satlint asks
  for one catalogue per epoch and caches it.

## Field-of-view endpoints

`GET /fov/satellite-passes/` takes an observer (latitude, longitude, elevation, or an
astropy site name), a start or mid time (Julian date), a duration (s), a field centre and
radius (degrees). It returns, per satellite, positions at regular times with RA/Dec, the
epoch and source of the elements, and the range. It runs asynchronously by default
(`async=False` for small requests; the documentation says that option may go away).
`/fov/satellites-above-horizon/` lists what is above the horizon at one time.

Tried on one ZTF image (ztf_20250104097234_000598_zg_c11_o_q2, the twilight sample): it
returns the same single object as `satlint predict` (COSMOS 1711, a GLONASS satellite), on
the same line across the image. The two tracks are shifted along the trail because they
start at different times: the image header gives `OBSJD` (2025-01-04 02:20:01.0) and
`SHUTOPEN` (02:20:02.3), and satlint uses `SHUTOPEN`. Whoever compares the two must use
the same start time.

## Availability

SatChecker answered 502 or timed out several times on 2026-12-21 and 2026-12-22. satlint
retries once after a timeout, a dropped connection or a 502, 503 or 504 answer; the live
data workflow checks the service every week.

## To do

- Compare predictions with `fov/satellite-passes` on a sample, with the same start time,
  under the prediction protocol.
- Ask nothing of SatChecker that it does not document; if a quota appears, the cache is
  where to adapt.
