"""Checks against the real services, run by the Live data check workflow only.

They are skipped unless SATLINT_LIVE=1, so the regular test suite never needs the network.
Run them by hand with:  SATLINT_LIVE=1 pytest -m live -s
"""

from __future__ import annotations

import os

import numpy as np
import pytest
from astropy.time import Time, TimeDelta
from astropy.wcs import WCS
from skyfield.api import EarthSatellite, load, wgs84

from satlint.fits import Exposure, Site
from satlint.predict import predict
from satlint.sources import elements_for

from ..conftest import make_header

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("SATLINT_LIVE") != "1", reason="set SATLINT_LIVE=1"),
]

ISS = 25544
TS = load.timescale(builtin=True)


@pytest.fixture(scope="module")
def cache(tmp_path_factory):
    """One cache for all live checks: CelesTrak refuses repeated downloads (HTTP 403)."""
    return tmp_path_factory.mktemp("satlint-cache")


def _summary(line: str) -> None:
    print(line)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"- {line}\n")


def test_current_elements_from_celestrak(cache):
    now = Time.now()
    sets = elements_for(now, cache_dir=cache)
    sources = {s.source for s in sets}
    ages = np.array([s.age_days(now) for s in sets])
    _summary(
        f"CelesTrak: {len(sets)} objects, sources {sorted(sources)}, "
        f"median element age {np.median(ages):.2f} d"
    )
    assert len(sets) > 5000
    if sources == {"satchecker"}:
        # CelesTrak refuses repeated downloads from the same address (HTTP 403) and satlint
        # fell back to SatChecker, as designed. Nothing to check on CelesTrak this time.
        pytest.skip("CelesTrak refused the download; the SatChecker fallback answered")
    assert ISS in {s.norad_id for s in sets}
    assert "celestrak-supplemental" in sources


def test_historical_elements_from_satchecker(cache):
    t = Time("2025-06-01T06:00:00", scale="utc")
    sets = elements_for(t, cache_dir=cache)
    ages = np.array([s.age_days(t) for s in sets])
    _summary(
        f"SatChecker at {t.isot}: {len(sets)} objects, element age from "
        f"{ages.min():+.2f} to {ages.max():+.2f} d"
    )
    assert len(sets) > 1000
    assert {s.source for s in sets} == {"satchecker"}
    assert np.all(np.abs(ages) <= 14.5)
    assert ISS in {s.norad_id for s in sets}


def test_predict_finds_the_iss_overhead(cache):
    """An observer right under the ISS, looking up: the ISS must cross the image."""
    start = Time.now() - TimeDelta(600, format="sec")
    mid = start + TimeDelta(5, format="sec")
    sets = elements_for(mid, cache_dir=cache)
    iss = next(s for s in sets if s.norad_id == ISS)
    sat = EarthSatellite(iss.line1, iss.line2, ts=TS)
    t_mid = TS.from_astropy(mid)
    below = wgs84.subpoint_of(sat.at(t_mid))
    site = Site("under the ISS", below.latitude.degrees, below.longitude.degrees, 0.0)
    observer = wgs84.latlon(site.lat_deg, site.lon_deg)
    ra, dec, _ = (sat - observer).at(t_mid).radec()

    shape = (2000, 2000)
    exposure = Exposure(
        path="live",
        hdu=0,
        wcs=WCS(make_header(ra=ra._degrees, dec=dec.degrees, scale_arcsec=5.0, shape=shape)),
        shape=shape,
        start=start,
        exptime_s=10.0,
        site=site,
    )
    tracks = predict(exposure, sets)
    ids = [t.norad_id for t in tracks]
    _summary(f"ISS overhead at {mid.isot}: {len(tracks)} tracks predicted, ISS found: {ISS in ids}")
    assert ISS in ids
