import numpy as np
import pytest
from astropy.io import fits

from satlint.fits import CTIO, PALOMAR, FitsMetadataError, Site, read_exposure

from .conftest import make_header


def test_reads_wcs_time_exposure_and_site_from_obsgeo(write_fits):
    path = write_fits(
        DATE_OBS="2026-03-01T03:00:00",
        EXPTIME=30.0,
        OBSGEO_B=33.356,
        OBSGEO_L=-116.863,
        OBSGEO_H=1706.0,
    )
    exp = read_exposure(path)
    assert exp.hdu == 0
    assert exp.shape == (512, 512)
    assert exp.exptime_s == 30.0
    assert exp.start.isot == "2026-03-01T03:00:00.000"
    assert exp.mid.isot == "2026-03-01T03:00:15.000"
    assert exp.end.isot == "2026-03-01T03:00:30.000"
    assert exp.site.lat_deg == pytest.approx(33.356)
    ra, dec = exp.wcs.pixel_to_world_values(255.5, 255.5)
    assert (float(ra), float(dec)) == pytest.approx((150.0, 2.0))


def test_geocentric_obsgeo_round_trips(write_fits):
    loc = PALOMAR.location()
    path = write_fits(
        DATE_OBS="2026-03-01T03:00:00",
        EXPTIME=30.0,
        OBSGEO_X=loc.x.value,
        OBSGEO_Y=loc.y.value,
        OBSGEO_Z=loc.z.value,
    )
    site = read_exposure(path).site
    assert site.lat_deg == pytest.approx(PALOMAR.lat_deg, abs=1e-6)
    assert site.lon_deg == pytest.approx(PALOMAR.lon_deg, abs=1e-6)
    assert site.height_m == pytest.approx(PALOMAR.height_m, abs=0.01)


@pytest.mark.parametrize(
    ("keywords", "site"),
    [({"TELESCOP": "P48"}, PALOMAR), ({"INSTRUME": "DECam"}, CTIO)],
)
def test_site_from_known_instrument(write_fits, keywords, site):
    path = write_fits(DATE_OBS="2026-03-01T03:00:00", EXPTIME=30.0, **keywords)
    assert read_exposure(path).site == site


def test_explicit_site_overrides_header(write_fits):
    path = write_fits(DATE_OBS="2026-03-01T03:00:00", EXPTIME=30.0, TELESCOP="P48")
    mine = Site("my backyard", 45.0, 5.0, 300.0)
    assert read_exposure(path, site=mine).site == mine


def test_unknown_site_is_an_error(write_fits):
    path = write_fits(DATE_OBS="2026-03-01T03:00:00", EXPTIME=30.0)
    with pytest.raises(FitsMetadataError, match="give the site explicitly"):
        read_exposure(path)


def test_old_style_date_and_time_and_mjd(write_fits):
    path = write_fits(DATE_OBS="2026-03-01", TIME_OBS="03:00:00", EXPTIME=10.0, TELESCOP="P48")
    assert read_exposure(path).start.isot == "2026-03-01T03:00:00.000"
    path = write_fits("mjd.fits", MJD_OBS=61100.125, EXPTIME=10.0, TELESCOP="P48")
    assert read_exposure(path).start.mjd == pytest.approx(61100.125)


def test_date_beg_takes_precedence(write_fits):
    path = write_fits(
        DATE_BEG="2026-03-01T03:00:05", DATE_OBS="2026-03-01T03:00:00", EXPTIME=10.0, TELESCOP="P48"
    )
    assert read_exposure(path).start.isot == "2026-03-01T03:00:05.000"


@pytest.mark.parametrize(
    ("keywords", "message"),
    [
        ({"EXPTIME": 30.0, "TELESCOP": "P48"}, "no DATE-BEG"),
        ({"DATE_OBS": "2026-03-01T03:00:00", "TELESCOP": "P48"}, "no EXPTIME"),
        ({"DATE_OBS": "2026-03-01T03:00:00", "EXPTIME": 0.0, "TELESCOP": "P48"}, "positive"),
        ({"DATE_OBS": "yesterday", "EXPTIME": 30.0, "TELESCOP": "P48"}, "exposure start"),
    ],
)
def test_missing_or_invalid_keywords(write_fits, keywords, message):
    path = write_fits(**keywords)
    with pytest.raises(FitsMetadataError, match=message):
        read_exposure(path)


def test_finds_the_image_extension_and_reads_time_from_primary(tmp_path):
    primary = fits.PrimaryHDU()
    primary.header["DATE-OBS"] = "2026-03-01T03:00:00"
    primary.header["EXPTIME"] = 30.0
    primary.header["INSTRUME"] = "DECam"
    ext = fits.ImageHDU(np.zeros((100, 200), np.float32), header=make_header(shape=(100, 200)))
    path = tmp_path / "mosaic.fits"
    fits.HDUList([primary, ext]).writeto(path)
    exp = read_exposure(path)
    assert exp.hdu == 1
    assert exp.shape == (100, 200)
    assert exp.site == CTIO


def test_image_without_wcs_is_an_error(tmp_path):
    path = tmp_path / "nowcs.fits"
    fits.PrimaryHDU(np.zeros((10, 10), np.float32)).writeto(path)
    with pytest.raises(FitsMetadataError, match="celestial WCS"):
        read_exposure(path)


@pytest.mark.parametrize(
    "change, message",
    [
        (
            {"CTYPE1": "DEC--TAN", "CTYPE2": "RA---TAN", "CRVAL1": 2.0, "CRVAL2": 150.0},
            "right ascension then declination",
        ),
        ({"CTYPE1": "GLON-TAN", "CTYPE2": "GLAT-TAN"}, "right ascension then declination"),
        ({"RADESYS": "FK4"}, "unsupported RADESYS"),
    ],
)
def test_only_equatorial_icrs_or_fk5_wcs_is_accepted(tmp_path, change, message):
    header = make_header()
    header.update({"DATE-OBS": "2026-03-01T03:00:00", "EXPTIME": 30.0, "TELESCOP": "P48"})
    header.update(change)
    path = tmp_path / "image.fits"
    fits.PrimaryHDU(np.zeros((512, 512), dtype=np.float32), header=header).writeto(path)
    with pytest.raises(FitsMetadataError, match=message):
        read_exposure(path)


def test_fk5_wcs_is_accepted(write_fits):
    path = write_fits(DATE_OBS="2026-03-01T03:00:00", EXPTIME=30.0, TELESCOP="P48", RADESYS="FK5")
    assert read_exposure(path).wcs.wcs.radesys == "FK5"


def test_ztf_science_image_header(write_fits):
    # Keywords as written by IRSA in ZTF science images: no DATE-OBS, a shutter open time,
    # and the observatory in OBSLAT / OBSLON / OBSALT.
    path = write_fits(
        SHUTOPEN="2025-01-02T02:39:38.479",
        OBSJD=2460677.6108449,
        EXPTIME=30.0,
        TELESCOP="Palomar 48-inch",
        INSTRUME="ZTF/MOSAIC",
        OBSLAT=33.3573,
        OBSLON=-116.8598,
        OBSALT=1668.0,
        RADESYS="ICRS",
    )
    exposure = read_exposure(path)
    assert exposure.start.isot == "2025-01-02T02:39:38.479"
    assert exposure.site == Site("OBSLAT/OBSLON", 33.3573, -116.8598, 1668.0)


def test_ztf_telescope_name_is_known(write_fits):
    path = write_fits(DATE_OBS="2025-01-02T02:39:38", EXPTIME=30.0, TELESCOP="Palomar 48-inch")
    assert read_exposure(path).site == PALOMAR
