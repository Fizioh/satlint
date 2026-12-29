import numpy as np
import pytest
from astropy.time import Time, TimeDelta
from astropy.wcs import WCS
from skyfield.api import EarthSatellite, load, wgs84

from satlint.fits import PALOMAR, Exposure
from satlint.predict import _sun_unit_vector, _sunlit, _topocentric, predict

from .conftest import make_header
from .orbits import synthetic_elements

TS = load.timescale(builtin=True)
SAT = synthetic_elements(70001, epoch="2026-03-01T00:00:00")


def _first_high_pass(elements, site=PALOMAR, min_alt=45.0):
    """A time on 2026-03-01 when the satellite is high above the site."""
    sat = EarthSatellite(elements.line1, elements.line2, ts=TS)
    observer = wgs84.latlon(site.lat_deg, site.lon_deg, elevation_m=site.height_m)
    t = TS.utc(2026, 3, 1, 0, np.arange(0, 24 * 60, 0.5))
    alt = (sat - observer).at(t).altaz()[0].degrees
    i = int(np.argmax(alt > min_alt))
    assert alt[i] > min_alt, "the synthetic orbit never passes high enough"
    return Time(t[i].utc_iso(), scale="utc")


def _exposure(center_ra, center_dec, start, exptime=30.0, shape=(1000, 1000), scale=3.0):
    header = make_header(ra=center_ra, dec=center_dec, scale_arcsec=scale, shape=shape)
    return Exposure(
        path="synthetic",
        hdu=0,
        wcs=WCS(header),
        shape=shape,
        start=start,
        exptime_s=exptime,
        site=PALOMAR,
    )


def _radec_at(elements, t, site=PALOMAR):
    exp = _exposure(0.0, 0.0, t, exptime=1.0)
    ra, dec, _ = _topocentric(exp, [elements], t + TimeDelta([0.0], format="sec"))
    return float(ra[0, 0]), float(dec[0, 0])


@pytest.fixture(scope="module")
def pass_start():
    return _first_high_pass(SAT)


def test_topocentric_direction_matches_skyfield(pass_start):
    sat = EarthSatellite(SAT.line1, SAT.line2, ts=TS)
    observer = wgs84.latlon(PALOMAR.lat_deg, PALOMAR.lon_deg, elevation_m=PALOMAR.height_m)
    ra_ref, dec_ref, _ = (sat - observer).at(TS.from_astropy(pass_start)).radec()
    ra, dec = _radec_at(SAT, pass_start)
    sep_arcsec = (
        np.hypot((ra - ra_ref._degrees) * np.cos(np.radians(dec)), dec - dec_ref.degrees) * 3600
    )
    assert sep_arcsec < 1.0


def test_track_crosses_an_image_centred_on_the_satellite(pass_start):
    mid = pass_start + TimeDelta(15, format="sec")
    ra, dec = _radec_at(SAT, mid)
    exp = _exposure(ra, dec, pass_start)
    (track,) = predict(exp, [SAT])
    assert track.norad_id == 70001
    assert track.source == "test"
    # The track goes through the image centre (where the satellite is at mid-exposure).
    centre = np.array([499.5, 499.5])
    seg = track.segments[0]
    p0, p1 = np.array([seg.x0, seg.y0]), np.array([seg.x1, seg.y1])
    (ux, uy), (vx, vy) = p1 - p0, centre - p0
    d = abs(ux * vy - uy * vx) / np.linalg.norm(p1 - p0)
    assert d < 1.0
    # A low Earth orbit crosses a 0.8 degree field in a few seconds, inside the exposure.
    assert exp.start <= track.enters < track.leaves <= exp.end
    assert 0 < (track.leaves - track.enters).sec < 10
    assert track.length_px > 900
    assert track.elements_age_days == pytest.approx((mid - SAT.epoch).to_value("day"))


def test_no_track_when_looking_elsewhere(pass_start):
    mid = pass_start + TimeDelta(15, format="sec")
    ra, dec = _radec_at(SAT, mid)
    exp = _exposure((ra + 180) % 360, -dec, pass_start)
    assert predict(exp, [SAT]) == []


def test_only_satellites_in_the_field_are_returned(pass_start):
    others = [
        synthetic_elements(70002 + k, raan_deg=100 + 40 * (k + 1), mean_anomaly_deg=90.0 * k)
        for k in range(5)
    ]
    mid = pass_start + TimeDelta(15, format="sec")
    ra, dec = _radec_at(SAT, mid)
    tracks = predict(_exposure(ra, dec, pass_start), [*others, SAT])
    assert [t.norad_id for t in tracks] == [70001]


def test_small_image_is_crossed_between_two_samples(pass_start):
    # A 0.1 degree detector and a 10 s step: no sample falls inside the image, but the
    # segment between two samples crosses it.
    mid = pass_start + TimeDelta(15, format="sec")
    ra, dec = _radec_at(SAT, mid)
    exp = _exposure(ra, dec, pass_start, shape=(120, 120), scale=3.0)
    (track,) = predict(exp, [SAT], step_s=10.0)
    assert track.length_px > 100
    for s in track.segments:
        for x, y in ((s.x0, s.y0), (s.x1, s.y1)):
            assert -0.5 - 1e-6 <= x <= 119.5 + 1e-6
            assert -0.5 - 1e-6 <= y <= 119.5 + 1e-6


def test_no_elements_no_tracks(pass_start):
    assert predict(_exposure(10.0, 10.0, pass_start), []) == []


def test_invalid_step(pass_start):
    with pytest.raises(ValueError, match="step_s"):
        predict(_exposure(10.0, 10.0, pass_start), [SAT], step_s=0)


@pytest.mark.parametrize(
    ("position_km", "lit"),
    [
        ((7000.0, 0.0, 0.0), True),  # on the day side
        ((-7000.0, 0.0, 0.0), False),  # behind the Earth, in the shadow
        ((-7000.0, 7000.0, 0.0), True),  # behind the Earth but outside the shadow cylinder
    ],
)
def test_cylindrical_shadow(position_km, lit):
    assert _sunlit(np.array(position_km), np.array([1.0, 0.0, 0.0])) is lit


def _shadow_change(elements, into_shadow):
    """A time on 2026-03-01 when the satellite enters the Earth's shadow, or leaves it."""
    times = Time("2026-03-01T00:00:00", scale="utc") + TimeDelta(
        np.arange(0.0, 4 * 3600, 10.0), format="sec"
    )
    _, _, gcrs_km = _topocentric(_exposure(0.0, 0.0, times[0]), [elements], times)
    sun = _sun_unit_vector(times[len(times) // 2])  # it moves by 0.2 degree in four hours
    lit = np.array([_sunlit(r, sun) for r in gcrs_km[0]])
    change = lit[:-1] & ~lit[1:] if into_shadow else ~lit[:-1] & lit[1:]
    assert change.any(), "the synthetic orbit does not cross the shadow boundary"
    return times[int(np.argmax(change))]


@pytest.mark.parametrize("into_shadow", [True, False])
def test_illumination_is_the_one_when_the_satellite_crosses_the_image(into_shadow):
    # A 15 minute exposure. The satellite crosses the image in its first half minute, two
    # minutes before it enters the shadow (or leaves it): at mid-exposure it is on the
    # other side of the shadow boundary, and that is not what the trail saw.
    change = _shadow_change(SAT, into_shadow)
    start = change - TimeDelta(120, format="sec")
    ra, dec = _radec_at(SAT, start + TimeDelta(15, format="sec"))
    exp = _exposure(ra, dec, start, exptime=900.0)
    (track,) = predict(exp, [SAT])
    assert (change - track.leaves).sec > 60
    _, _, gcrs_km = _topocentric(exp, [SAT], exp.mid + TimeDelta([0.0], format="sec"))
    assert _sunlit(gcrs_km[0, 0], _sun_unit_vector(exp.mid)) is not into_shadow
    assert track.sunlit is into_shadow


def test_from_an_observatory_in_orbit_the_direction_matches_skyfield(pass_start):
    from dataclasses import replace

    from satlint.fits import Site

    telescope = synthetic_elements(70100, raan_deg=100.0, mean_anomaly_deg=358.0, revs_per_day=15.2)
    high = synthetic_elements(70101, raan_deg=100.0, revs_per_day=13.0)  # higher, ahead of it
    site = Site("test telescope", None, None, None, norad_id=70100)
    exp = replace(_exposure(0.0, 0.0, pass_start, exptime=1.0), site=site)
    ra, dec, _ = _topocentric(exp, [telescope, high], pass_start + TimeDelta([0.0], format="sec"))
    a = EarthSatellite(telescope.line1, telescope.line2, ts=TS)
    b = EarthSatellite(high.line1, high.line2, ts=TS)
    t = TS.from_astropy(pass_start)
    ra_ref, dec_ref, _ = (b.at(t) - a.at(t)).radec()
    sep_arcsec = (
        np.hypot(
            (ra[1, 0] - ra_ref._degrees) * np.cos(np.radians(dec[1, 0])),
            dec[1, 0] - dec_ref.degrees,
        )
        * 3600
    )
    assert sep_arcsec < 1.0
    assert np.isnan(ra[0, 0])  # the telescope is never a target of its own


def test_an_observatory_in_orbit_needs_its_own_elements(pass_start):
    from dataclasses import replace

    from satlint.fits import Site
    from satlint.predict import ObservatoryElementsError

    site = Site("test telescope", None, None, None, norad_id=70100)
    exp = replace(_exposure(0.0, 0.0, pass_start), site=site)
    with pytest.raises(ObservatoryElementsError, match="70100"):
        predict(exp, [SAT])


def test_hst_images_are_seen_from_hst(write_fits, pass_start):
    from satlint.fits import HST, read_exposure

    path = write_fits(
        shape=(100, 100),
        wcs_kwargs={"ra": 10.0, "dec": 20.0, "scale_arcsec": 0.05},
        DATE_OBS=pass_start.isot[:10],
        TIME_OBS=pass_start.isot[11:19],
        EXPTIME=600.0,
        TELESCOP="HST",
    )
    exposure = read_exposure(path)
    assert exposure.site == HST and exposure.site.norad_id == 20580 and exposure.site.in_orbit
