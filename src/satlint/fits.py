"""Read what satlint needs from a FITS image: sky footprint, exposure time and observatory.

The keywords follow the FITS standard (WCS, DATE-BEG/DATE-OBS, EXPTIME, OBSGEO-*). When an
image does not record where it was taken, the observatory is looked up from TELESCOP or
INSTRUME in a small table of supported instruments, or given explicitly by the caller.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from pathlib import Path

import astropy.units as u
from astropy.coordinates import EarthLocation
from astropy.io import fits
from astropy.time import Time, TimeDelta
from astropy.wcs import WCS, FITSFixedWarning


class FitsMetadataError(ValueError):
    """The image lacks a keyword satlint needs, or a keyword cannot be read."""


@dataclass(frozen=True)
class Site:
    """An observatory on the ground: geodetic latitude and longitude (degrees), height (m).

    An observatory in orbit has no latitude, longitude or height but its NORAD catalogue
    number: satlint follows it with its own orbital elements, from the same catalogue as
    the satellites it looks for.
    """

    name: str
    lat_deg: float | None
    lon_deg: float | None
    height_m: float | None
    norad_id: int | None = None

    @property
    def in_orbit(self) -> bool:
        return self.norad_id is not None

    def location(self) -> EarthLocation:
        if self.in_orbit:
            raise ValueError(f"{self.name} is in orbit: it has no fixed location")
        return EarthLocation.from_geodetic(
            lon=self.lon_deg * u.deg, lat=self.lat_deg * u.deg, height=self.height_m * u.m
        )


# Supported instruments whose images may not record the observatory position.
# Coordinates from the astropy observatory registry (sites "palomar" and "ctio").
PALOMAR = Site("Palomar Observatory", 33.356, -116.863, 1706.0)
CTIO = Site("Cerro Tololo Inter-American Observatory", -30.165278, -70.815, 2215.0)
HST = Site("Hubble Space Telescope", None, None, None, norad_id=20580)
KNOWN_SITES: dict[str, Site] = {
    "P48": PALOMAR,
    "PALOMAR 48-INCH": PALOMAR,  # ZTF science images: TELESCOP = 'Palomar 48-inch'
    "ZTF": PALOMAR,
    "ZTF/MOSAIC": PALOMAR,
    "DECAM": CTIO,  # DECam: INSTRUME = 'DECam'
    "CTIO 4.0-M TELESCOPE": CTIO,
    "HST": HST,  # HST images: TELESCOP = 'HST'
}


@dataclass(frozen=True)
class Exposure:
    """Everything satlint needs to predict where satellites cross an exposure."""

    path: str
    hdu: int
    wcs: WCS
    shape: tuple[int, int]  # (ny, nx)
    start: Time  # UTC
    exptime_s: float
    site: Site

    @property
    def end(self) -> Time:
        return self.start + TimeDelta(self.exptime_s, format="sec")

    @property
    def mid(self) -> Time:
        return self.start + TimeDelta(self.exptime_s / 2, format="sec")


def read_exposure(path: str | Path, hdu: int | None = None, site: Site | None = None) -> Exposure:
    """Read the exposure metadata of a FITS image.

    ``hdu`` selects the extension; by default the first image HDU with a celestial WCS is used.
    ``site`` overrides the observatory found in the header.
    """
    with fits.open(path) as hdul:
        index = hdu if hdu is not None else _first_image_with_wcs(hdul)
        if index >= len(hdul):
            raise FitsMetadataError(f"{path}: no HDU {index}")
        image = hdul[index]
        header = image.header
        if image.data is None or image.data.ndim != 2:
            raise FitsMetadataError(f"{path}[{index}]: not a 2D image")
        # Mosaics often keep the time and the telescope in the primary header only.
        merged = hdul[0].header.copy()
        merged.update(header)
        wcs = _celestial_wcs(header, hdul)
        if wcs is None:
            raise FitsMetadataError(f"{path}[{index}]: no celestial WCS")
        _check_equatorial(wcs, path, index)
        return Exposure(
            path=str(path),
            hdu=index,
            wcs=wcs,
            shape=(int(image.data.shape[0]), int(image.data.shape[1])),
            start=_start_time(merged, path),
            exptime_s=_exposure_time(merged, path),
            site=site or _site(merged, path),
        )


def _first_image_with_wcs(hdul: fits.HDUList) -> int:
    for i, h in enumerate(hdul):
        if (
            h.data is not None
            and getattr(h.data, "ndim", 0) == 2
            and _celestial_wcs(h.header, hdul)
        ):
            return i
    raise FitsMetadataError("no 2D image with a celestial WCS")


def _celestial_wcs(header: fits.Header, hdul: fits.HDUList | None = None) -> WCS | None:
    """The celestial WCS of ``header``; ``hdul`` holds the lookup-table distortions some
    files keep in extensions of their own (HST: D2IMARR, WCSDVARR)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FITSFixedWarning)
        try:
            wcs = WCS(header, hdul).celestial
        except Exception:
            return None
    return wcs if wcs.has_celestial and wcs.naxis == 2 else None


def _check_equatorial(wcs: WCS, path: str | Path, index: int) -> None:
    """satlint compares the WCS with ICRS right ascension and declination, in that order."""
    ctypes = [c.upper() for c in wcs.wcs.ctype]
    if not (ctypes[0].startswith("RA") and ctypes[1].startswith("DEC")):
        raise FitsMetadataError(
            f"{path}[{index}]: the WCS must have right ascension then declination as its "
            f"axes (CTYPE {ctypes[0]!r}, {ctypes[1]!r})"
        )
    frame = (wcs.wcs.radesys or "ICRS").strip().upper()
    # FK5 (J2000) differs from ICRS by less than 0.1 arcsecond.
    if frame not in ("ICRS", "FK5"):
        raise FitsMetadataError(f"{path}[{index}]: unsupported RADESYS {frame!r}")


def _start_time(header: fits.Header, path: str | Path) -> Time:
    scale = str(header.get("TIMESYS", "UTC")).strip().lower() or "utc"
    if scale not in ("utc", "tai", "tt"):
        raise FitsMetadataError(f"{path}: unsupported TIMESYS {header['TIMESYS']!r}")
    try:
        if "DATE-BEG" in header:
            t = Time(header["DATE-BEG"], format="isot", scale=scale)
        elif "EXPSTART" in header and str(header.get("TELESCOP", "")).strip().upper() == "HST":
            # HST drops the fraction of a second in TIME-OBS and keeps it in EXPSTART (MJD, UTC).
            # str(): a keyword without a value must be a ValueError here, not a TypeError.
            t = Time(float(str(header["EXPSTART"])), format="mjd", scale=scale)
        elif "DATE-OBS" in header:
            value = str(header["DATE-OBS"])
            if "T" not in value and "TIME-OBS" in header:  # old style: date and time apart
                value = f"{value}T{header['TIME-OBS']}"
            t = Time(value, format="isot", scale=scale)
        elif "SHUTOPEN" in header:  # ZTF: shutter open time, UTC
            t = Time(str(header["SHUTOPEN"]), format="isot", scale=scale)
        elif "MJD-OBS" in header:
            t = Time(float(header["MJD-OBS"]), format="mjd", scale=scale)
        else:
            raise FitsMetadataError(f"{path}: no DATE-BEG, DATE-OBS, SHUTOPEN or MJD-OBS")
    except ValueError as exc:
        raise FitsMetadataError(f"{path}: cannot read the exposure start: {exc}") from exc
    return t.utc


def _exposure_time(header: fits.Header, path: str | Path) -> float:
    for key in ("EXPTIME", "EXPOSURE", "XPOSURE"):
        if key in header:
            value = float(header[key])
            if value <= 0:
                raise FitsMetadataError(f"{path}: {key} must be positive, got {value}")
            return value
    raise FitsMetadataError(f"{path}: no EXPTIME")


def _site(header: fits.Header, path: str | Path) -> Site:
    if all(k in header for k in ("OBSGEO-X", "OBSGEO-Y", "OBSGEO-Z")):
        loc = EarthLocation.from_geocentric(
            float(header["OBSGEO-X"]),
            float(header["OBSGEO-Y"]),
            float(header["OBSGEO-Z"]),
            unit=u.m,
        )
        g = loc.to_geodetic()
        return Site("OBSGEO", float(g.lat.deg), float(g.lon.deg), float(g.height.to_value(u.m)))
    if all(k in header for k in ("OBSGEO-B", "OBSGEO-L")):
        return Site(
            "OBSGEO",
            float(header["OBSGEO-B"]),
            float(header["OBSGEO-L"]),
            float(header.get("OBSGEO-H", 0.0)),
        )
    # ZTF and others: OBSLAT / OBSLON (degrees, east positive) / OBSALT (metres).
    if all(k in header for k in ("OBSLAT", "OBSLON")):
        return Site(
            "OBSLAT/OBSLON",
            float(header["OBSLAT"]),
            float(header["OBSLON"]),
            float(header.get("OBSALT", 0.0)),
        )
    for key in ("TELESCOP", "INSTRUME", "OBSERVAT"):
        name = str(header.get(key, "")).strip().upper()
        if name in KNOWN_SITES:
            return KNOWN_SITES[name]
    raise FitsMetadataError(
        f"{path}: the observatory position is not in the header (OBSGEO-*) and the "
        "instrument is not known; give the site explicitly"
    )
