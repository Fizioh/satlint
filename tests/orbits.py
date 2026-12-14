"""Synthetic satellites for the tests: valid two-line elements built with sgp4."""

from __future__ import annotations

import math

from astropy.time import Time
from sgp4 import exporter
from sgp4.api import WGS72, Satrec

from satlint.elements import ElementSet


def synthetic_elements(
    norad_id: int = 70001,
    epoch: str = "2026-03-01T00:00:00",
    inclination_deg: float = 53.0,
    raan_deg: float = 100.0,
    mean_anomaly_deg: float = 0.0,
    revs_per_day: float = 15.06,
    name: str | None = None,
    source: str = "test",
) -> ElementSet:
    """A near-circular orbit; 15.06 revolutions per day is about 550 km high."""
    t = Time(epoch, scale="utc")
    sat = Satrec()
    sat.sgp4init(
        WGS72,
        "i",
        norad_id,
        t.jd - 2433281.5,  # days since 1949 December 31 00:00 UT
        1e-4,  # bstar
        0.0,
        0.0,
        1e-4,  # eccentricity
        0.0,  # argument of perigee
        math.radians(inclination_deg),
        math.radians(mean_anomaly_deg),
        revs_per_day * 2 * math.pi / 1440,  # radians per minute
        math.radians(raan_deg),
    )
    line1, line2 = exporter.export_tle(sat)
    return ElementSet(norad_id, name or f"TEST-{norad_id}", line1, line2, source)
