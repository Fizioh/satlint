"""Predict where known satellites cross an exposure, in the pixels of the image.

All satellites are propagated at once with SGP4 over the exposure, converted from the TEME
frame to GCRS, seen from the observatory, and projected with the image WCS. The tangent
projection maps great circles to straight lines, so a track is a polyline clipped to the
image.

For an observatory in orbit (the Hubble Space Telescope), the observer is propagated with
its own orbital elements, from the same catalogue, at the same times.

Known simplifications, small compared with the error of public orbital elements:
geometric directions (no annual aberration correction), a cylindrical Earth shadow for the
illumination flag, and the exposure taken as a single continuous interval.
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
from astropy.coordinates import get_sun
from astropy.time import Time, TimeDelta
from sgp4.api import SatrecArray
from skyfield.api import load, wgs84
from skyfield.sgp4lib import TEME

from satlint.corridor import CorridorTable, pixel_scale_arcsec
from satlint.elements import ElementSet
from satlint.fits import Exposure

EARTH_RADIUS_KM = 6378.137


class ObservatoryElementsError(ValueError):
    """The observatory is in orbit and its orbital elements are not in the catalogue."""


_TS = load.timescale(builtin=True)


@dataclass(frozen=True)
class Segment:
    """A straight piece of track inside the image, in pixel coordinates (0-based)."""

    x0: float
    y0: float
    x1: float
    y1: float
    t0: Time
    t1: Time

    @property
    def length_px(self) -> float:
        return math.hypot(self.x1 - self.x0, self.y1 - self.y0)


@dataclass(frozen=True)
class Track:
    """The expected trail of one satellite in the image."""

    norad_id: int
    name: str
    source: str
    elements_epoch: Time
    elements_age_days: float  # at mid-exposure; positive when the elements are older
    sunlit: bool  # at mid-exposure, cylindrical shadow model
    segments: list[Segment] = field(default_factory=list)
    # Half-width of the uncertainty corridor across the track, for the age of the elements;
    # None without a table of widths, or when the table does not cover that age.
    corridor_half_width_arcsec: float | None = None
    corridor_half_width_px: float | None = None

    @property
    def length_px(self) -> float:
        return sum(s.length_px for s in self.segments)

    @property
    def enters(self) -> Time:
        return self.segments[0].t0

    @property
    def leaves(self) -> Time:
        return self.segments[-1].t1


def predict(
    exposure: Exposure,
    elements: Sequence[ElementSet],
    step_s: float = 1.0,
    corridor: CorridorTable | None = None,
) -> list[Track]:
    """Tracks of the satellites that cross the image during the exposure, by entry time.

    ``corridor`` gives each track the half-width of its uncertainty corridor, from the age
    of its elements.
    """
    if not elements:
        return []
    times = _sample_times(exposure, step_s)
    ra, dec, gcrs_km = _topocentric(exposure, elements, times)  # (nsat, nt)

    ny, nx = exposure.shape
    center_ra, center_dec, radius = _footprint(exposure)
    sep = _separation(ra, dec, center_ra, center_dec)
    with warnings.catch_warnings():  # objects SGP4 cannot propagate have no position at all
        warnings.simplefilter("ignore", RuntimeWarning)
        step_motion = np.nanmax(_separation(ra[:, 1:], dec[:, 1:], ra[:, :-1], dec[:, :-1]), axis=1)
        closest = np.nanmin(sep, axis=1)
    candidates = np.nonzero(closest <= radius + np.nan_to_num(step_motion))[0]

    mid = exposure.mid
    sun = _sun_unit_vector(mid)
    i_mid = int(np.argmin(np.abs((times - mid).sec)))
    scale_arcsec = pixel_scale_arcsec(exposure.wcs) if corridor else None
    tracks: list[Track] = []
    for i in candidates:
        segments = _clip_track(exposure, ra[i], dec[i], sep[i], times, nx, ny)
        if not segments:
            continue
        es = elements[i]
        age_days = es.age_days(mid)
        half_width = corridor.half_width_arcsec(age_days) if corridor else None
        tracks.append(
            Track(
                norad_id=es.norad_id,
                name=es.name,
                source=es.source,
                elements_epoch=es.epoch,
                elements_age_days=age_days,
                sunlit=_sunlit(gcrs_km[i, i_mid], sun),
                segments=segments,
                corridor_half_width_arcsec=half_width,
                corridor_half_width_px=None if half_width is None else half_width / scale_arcsec,
            )
        )
    tracks.sort(key=lambda tr: tr.enters.jd)
    return tracks


def _sample_times(exposure: Exposure, step_s: float) -> Time:
    if step_s <= 0:
        raise ValueError("step_s must be positive")
    n = max(2, math.ceil(exposure.exptime_s / step_s) + 1)
    offsets = np.linspace(0.0, exposure.exptime_s, n)
    return exposure.start + TimeDelta(offsets, format="sec")


def _topocentric(
    exposure: Exposure, elements: Sequence[ElementSet], times: Time
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Topocentric RA/Dec (degrees, GCRS axes) and geocentric GCRS positions (km)."""
    t = _TS.from_astropy(times)
    fraction = t.tai_fraction - t._leap_seconds() / 86400  # UTC, as skyfield does for SGP4
    err, r_teme, _ = SatrecArray([es.satrec for es in elements]).sgp4(t.whole, fraction)
    rot = TEME.rotation_at(t)  # (3, 3, nt), GCRS to TEME
    gcrs = np.einsum("ijn,sni->snj", rot, r_teme)  # (nsat, nt, 3), rotation transposed
    site = exposure.site
    if site.in_orbit:
        # The observatory is one of the objects: its own position, and it is not a target.
        mine = [i for i, es in enumerate(elements) if es.norad_id == site.norad_id]
        if not mine:
            raise ObservatoryElementsError(
                f"the orbital elements of {site.name} (NORAD {site.norad_id}) are not in "
                "the catalogue used: they are needed to follow it"
            )
        obs = gcrs[mine[0]]  # (nt, 3)
        err = err.copy()
        err[mine] = 1  # never a track of its own
    else:
        observer = wgs84.latlon(site.lat_deg, site.lon_deg, elevation_m=site.height_m)
        obs = observer.at(t).position.km.T  # (nt, 3)
    topo = gcrs - obs[np.newaxis]
    dist = np.linalg.norm(topo, axis=2)
    dist[dist == 0] = np.nan  # the observatory itself, when it is in orbit
    ra = np.degrees(np.arctan2(topo[..., 1], topo[..., 0])) % 360.0
    dec = np.degrees(np.arcsin(np.clip(topo[..., 2] / dist, -1.0, 1.0)))
    bad = err != 0
    ra[bad] = np.nan
    dec[bad] = np.nan
    return ra, dec, gcrs


def _footprint(exposure: Exposure) -> tuple[float, float, float]:
    """Centre of the image and the angular radius (degrees) that encloses it."""
    ny, nx = exposure.shape
    wcs = exposure.wcs
    cra, cdec = (float(v) for v in wcs.pixel_to_world_values((nx - 1) / 2, (ny - 1) / 2))
    xs = np.array([-0.5, nx - 0.5, nx - 0.5, -0.5])
    ys = np.array([-0.5, -0.5, ny - 0.5, ny - 0.5])
    ra, dec = wcs.pixel_to_world_values(xs, ys)
    return cra, cdec, float(np.max(_separation(ra, dec, cra, cdec)))


def _separation(ra1, dec1, ra2, dec2):
    """Angular separation in degrees (haversine, stable for small angles)."""
    ra1, dec1, ra2, dec2 = (np.radians(np.asarray(a, dtype=float)) for a in (ra1, dec1, ra2, dec2))
    h = np.sin((dec2 - dec1) / 2) ** 2 + np.cos(dec1) * np.cos(dec2) * np.sin((ra2 - ra1) / 2) ** 2
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(h, 0.0, 1.0))))


def _clip_track(exposure, ra, dec, sep, times, nx, ny) -> list[Segment]:
    # The tangent projection is only meaningful well within a hemisphere of the centre.
    usable = np.isfinite(ra) & (sep < 60.0)
    x = np.full(ra.shape, np.nan)
    y = np.full(ra.shape, np.nan)
    if usable.any():
        x[usable], y[usable] = exposure.wcs.world_to_pixel_values(ra[usable], dec[usable])
        # A distortion model (TPV, SIP) can fail to invert far outside the image.
        usable &= np.isfinite(x) & np.isfinite(y)
    xmin, xmax, ymin, ymax = -0.5, nx - 0.5, -0.5, ny - 0.5
    segments: list[Segment] = []
    for k in range(len(ra) - 1):
        if not (usable[k] and usable[k + 1]):
            continue
        clipped = _clip(x[k], y[k], x[k + 1], y[k + 1], xmin, xmax, ymin, ymax)
        if clipped is None:
            continue
        u0, u1 = clipped
        dx, dy = x[k + 1] - x[k], y[k + 1] - y[k]
        dt = times[k + 1] - times[k]
        seg = Segment(
            x0=float(x[k] + u0 * dx),
            y0=float(y[k] + u0 * dy),
            x1=float(x[k] + u1 * dx),
            y1=float(y[k] + u1 * dy),
            t0=times[k] + u0 * dt,
            t1=times[k] + u1 * dt,
        )
        if segments and _joins(segments[-1], seg):
            prev = segments[-1]
            segments[-1] = Segment(prev.x0, prev.y0, seg.x1, seg.y1, prev.t0, seg.t1)
        else:
            segments.append(seg)
    return segments


def _joins(a: Segment, b: Segment) -> bool:
    return abs(a.x1 - b.x0) < 1e-6 and abs(a.y1 - b.y0) < 1e-6


def _clip(x0, y0, x1, y1, xmin, xmax, ymin, ymax):
    """Liang-Barsky: the parameter range [u0, u1] of the segment inside the rectangle."""
    dx, dy = x1 - x0, y1 - y0
    u0, u1 = 0.0, 1.0
    for p, q in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if p == 0:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            u0 = max(u0, r)
        else:
            u1 = min(u1, r)
        if u0 > u1:
            return None
    return u0, u1


def _sun_unit_vector(t: Time) -> np.ndarray:
    sun = get_sun(t).cartesian.xyz.value
    return sun / np.linalg.norm(sun)


def _sunlit(r_km: np.ndarray, sun: np.ndarray) -> bool:
    """Cylindrical shadow: lit unless behind the Earth and inside its shadow cylinder."""
    along = float(np.dot(r_km, sun))
    if along >= 0:
        return True
    return float(np.linalg.norm(r_km - along * sun)) > EARTH_RADIUS_KM
