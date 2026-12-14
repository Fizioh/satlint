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
