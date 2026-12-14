"""Shared fixtures: synthetic FITS images, built on the fly (no file is downloaded)."""

from __future__ import annotations

import numpy as np
import pytest
from astropy.io import fits
from astropy.wcs import WCS


def make_header(
    ra: float = 150.0,
    dec: float = 2.0,
    scale_arcsec: float = 1.0,
    shape: tuple[int, int] = (512, 512),
) -> fits.Header:
    """A tangent-plane WCS centred on (ra, dec), north up, east left."""
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [ra, dec]
    w.wcs.crpix = [shape[1] / 2 + 0.5, shape[0] / 2 + 0.5]
    w.wcs.cdelt = [-scale_arcsec / 3600, scale_arcsec / 3600]
    return w.to_header()


@pytest.fixture
def write_fits(tmp_path):
    """Write a synthetic image; keyword arguments are added to the header."""

    def _write(name: str = "image.fits", shape=(512, 512), wcs_kwargs=None, **keywords):
        header = make_header(shape=shape, **(wcs_kwargs or {}))
        for key, value in keywords.items():
            header[key.replace("_", "-")] = value
        path = tmp_path / name
        fits.PrimaryHDU(np.zeros(shape, dtype=np.float32), header=header).writeto(path)
        return path

    return _write


# A synthetic satellite pass and a ZTF-like image centred on it, shared by the command line
# and MCP server tests.


@pytest.fixture(scope="module")
def pass_start():
    from .test_predict import SAT, _first_high_pass

    return _first_high_pass(SAT)


@pytest.fixture
def image_on_satellite(write_fits, pass_start):
    """A 30 s ZTF-like exposure centred where the synthetic satellite is at mid-exposure."""
    from astropy.time import TimeDelta

    from .test_predict import SAT, _radec_at

    ra, dec = _radec_at(SAT, pass_start + TimeDelta(15, format="sec"))
    return write_fits(
        shape=(1000, 1000),
        wcs_kwargs={"ra": ra, "dec": dec, "scale_arcsec": 3.0},
        DATE_OBS=pass_start.isot,
        EXPTIME=30.0,
        TELESCOP="P48",
    )


@pytest.fixture
def elements_file(tmp_path):
    from satlint.elements import to_tle

    from .orbits import synthetic_elements
    from .test_predict import SAT

    path = tmp_path / "elements.tle"
    path.write_text(to_tle([SAT, synthetic_elements(70002, raan_deg=280.0)]))
    return path
