"""Run a prediction or a lint on one image and build the report: shared by the command line
and the MCP server."""

from __future__ import annotations

from pathlib import Path

from satlint import __version__

BASIC_ERRORS: tuple[type[Exception], ...] = (OSError, ValueError, ImportError)


def input_errors() -> tuple[type[Exception], ...]:
    from satlint.detect import DetectorError
    from satlint.elements import ElementsError
    from satlint.fits import FitsMetadataError
    from satlint.sources import SourceError

    return (FitsMetadataError, ElementsError, SourceError, DetectorError, *BASIC_ERRORS)


def predict_image(
    image: str | Path,
    *,
    hdu: int | None = None,
    site: str | None = None,
    elements_file: str | Path | None = None,
    step_s: float = 1.0,
):
    """The exposure, the orbital elements used and the predicted tracks."""
    from satlint import sources
    from satlint.elements import parse_tle
    from satlint.fits import read_exposure
    from satlint.predict import predict

    exposure = read_exposure(image, hdu=hdu, site=parse_site(site) if site else None)
    if elements_file:
        path = Path(elements_file)
        elements = parse_tle(path.read_text(), source=f"file:{path.name}")
    else:
        elements = sources.elements_for(exposure.mid)
    return exposure, elements, predict(exposure, elements, step_s=step_s)


MATCH_ARCSEC = 20.0  # default largest distance across a track for a match


def match_tolerance_px(exposure, match_arcsec: float = MATCH_ARCSEC) -> float:
    """``match_arcsec`` in the pixels of the image (mean pixel scale of its WCS)."""
    from astropy.wcs.utils import proj_plane_pixel_scales

    scale_arcsec = float(proj_plane_pixel_scales(exposure.wcs).mean() * 3600.0)
    return match_arcsec / scale_arcsec


def lint_image(
    exposure,
    tracks,
    *,
    detector: str = "hough",
    match_px: float | None = None,
    match_arcsec: float = MATCH_ARCSEC,
    guided: bool = True,
):
    """The image data, the streaks found and their matches with the predicted tracks.

    A streak matches a track within ``match_arcsec`` across it, converted to pixels with
    the image scale, unless ``match_px`` gives the tolerance in pixels directly.
    """
    if match_px is None:
        match_px = match_tolerance_px(exposure, match_arcsec)
    import numpy as np
    from astropy.io import fits

    from satlint.detect import bad_pixels, drop_artifacts, find
    from satlint.match import match

    with fits.open(exposure.path) as hdul:
        hdu = hdul[exposure.hdu]
        data = np.array(hdu.data)
        saturation = _number(hdu.header.get("SATURATE"))
    streaks = find(detector, data, saturation)
    if guided:
        bad = bad_pixels(data, saturation)
        streaks = drop_artifacts(with_guided(data, tracks, streaks, match_px), bad)
    return data, streaks, match(tracks, streaks, max_offset_px=match_px)


def _number(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def with_guided(data, tracks, streaks, max_offset_px):
    """Add the trails found along predicted tracks that the detector did not already find."""
    from satlint.detect import _lies_along
    from satlint.guided import along_tracks

    found = list(streaks)
    for g in along_tracks(data, tracks, max_offset_px=max_offset_px):
        if not any(_lies_along(g, s, 6.0) or _lies_along(s, g, 6.0) for s in found):
            found.append(g)
    return found


def parse_site(value: str):
    from satlint.fits import Site

    try:
        lat, lon, height = (float(v) for v in value.split(","))
    except ValueError as exc:
        raise ValueError(f"--site expects LAT,LON,HEIGHT, got {value!r}") from exc
    if not (-90 <= lat <= 90 and -180 <= lon <= 360):
        raise ValueError(f"--site out of range: {value!r}")
    return Site("command line", lat, lon, height)


def prediction_report(exposure, n_elements: int, tracks) -> dict:
    return {
        "satlint_version": __version__,
        "image": exposure.path,
        "hdu": exposure.hdu,
        "shape": list(exposure.shape),
        "exposure": {
            "start": exposure.start.isot,
            "end": exposure.end.isot,
            "exptime_s": exposure.exptime_s,
        },
        "site": {
            "name": exposure.site.name,
            "lat_deg": exposure.site.lat_deg,
            "lon_deg": exposure.site.lon_deg,
            "height_m": exposure.site.height_m,
            "norad_id": exposure.site.norad_id,
        },
        "objects_checked": n_elements,
        "tracks": [
            {
                "norad_id": t.norad_id,
                "name": t.name,
                "sunlit": t.sunlit,
                "enters": t.enters.isot,
                "leaves": t.leaves.isot,
                "length_px": round(t.length_px, 1),
                "elements": {
                    "source": t.source,
                    "epoch": t.elements_epoch.isot,
                    "age_days": round(t.elements_age_days, 3),
                },
                "segments": [
                    {
                        "x0": round(s.x0, 2),
                        "y0": round(s.y0, 2),
                        "x1": round(s.x1, 2),
                        "y1": round(s.y1, 2),
                        "t0": s.t0.isot,
                        "t1": s.t1.isot,
                    }
                    for s in t.segments
                ],
            }
            for t in tracks
        ],
    }


def lint_report(exposure, n_elements: int, tracks, matches, detector: str) -> dict:
    report = prediction_report(exposure, n_elements, tracks)
    report["detector"] = detector
    report["streaks"] = [match_report(m) for m in matches if m.streak is not None]
    report["not_detected"] = [m.track.norad_id for m in matches if m.streak is None]
    return report


def match_report(m) -> dict:
    s = m.streak
    out = {
        "status": m.status,
        "x0": round(s.x0, 1),
        "y0": round(s.y0, 1),
        "x1": round(s.x1, 1),
        "y1": round(s.y1, 1),
        "length_px": round(s.length_px, 1),
        "snr": round(s.snr, 1),
        "detector": s.detector,
        "norad_id": None,
        "name": None,
    }
    if m.track is not None:
        out.update(
            norad_id=m.track.norad_id,
            name=m.track.name,
            offset_px=round(m.offset_px, 1),
            angle_diff_deg=round(m.angle_diff_deg, 2),
        )
    return out
