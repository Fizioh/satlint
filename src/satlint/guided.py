"""Detection guided by the prediction: a matched filter across each predicted track.

A satellite's trail lies on its predicted line, shifted across it by the error of the
orbital elements and placed anywhere along it. So instead of searching the whole image, the
image is averaged along lines parallel to the predicted track, for every offset across it
within the corridor; the profile this gives is filtered with the expected cross-section of a
trail (a Gaussian of the seeing width), and its peak, if it stands far enough above the
noise of the profile, is the trail.

Averaging along the whole line is what makes this sensitive: a trail too faint to see in
any one pixel adds up over hundreds of pixels. The noise is measured on the profile itself,
away from the peak, so it accounts for whatever the image holds (stars, gradients).
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

from satlint.detect import Streak, _refine_ends, background
from satlint.predict import Track

NAME = "matched-filter"


def along_tracks(
    data: np.ndarray,
    tracks: Sequence[Track],
    *,
    max_offset_px: float = 20.0,
    psf_sigma_px: float = 1.5,
    min_snr: float = 7.0,
) -> list[Streak]:
    """One streak per predicted track whose trail stands out within ``max_offset_px``."""
    data = np.asarray(data, dtype=float)
    median, std = background(data)
    if not std > 0:
        return []
    clean = np.where(np.isfinite(data), np.minimum(data - median, 5.0 * std), 0.0)
    out = []
    for track in tracks:
        if not track.segments:
            continue
        first, last = track.segments[0], track.segments[-1]
        found = _search(
            clean, std, first.x0, first.y0, last.x1, last.y1, max_offset_px, psf_sigma_px, min_snr
        )
        if found is not None:
            out.append(found)
    return out


def _search(clean, std, x0, y0, x1, y1, max_offset_px, psf_sigma_px, min_snr):
    h, w = clean.shape
    length = math.hypot(x1 - x0, y1 - y0)
    if length < 1:
        return None
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    nx, ny = -uy, ux
    # The whole line across the image, not only the predicted piece: the trail may sit
    # earlier or later along it.
    reach = math.hypot(h, w)
    t = np.arange(-reach, reach, 1.0)
    margin = int(max_offset_px) + 6 * int(math.ceil(psf_sigma_px)) + 20
    offsets = np.arange(-margin, margin + 1)
    profile = np.full(len(offsets), np.nan)
    for i, o in enumerate(offsets):
        xs = x0 + t * ux + o * nx
        ys = y0 + t * uy + o * ny
        inside = (xs >= 0) & (xs <= w - 1) & (ys >= 0) & (ys <= h - 1)
        if inside.sum() < 20:
            continue
        cols = np.rint(xs[inside]).astype(int)
        rows = np.rint(ys[inside]).astype(int)
        # The median, not the mean: a star on the line moves it by almost nothing.
        profile[i] = np.median(clean[rows, cols])
    if np.isnan(profile).mean() > 0.5:
        return None
    profile = np.where(np.isnan(profile), np.nanmedian(profile), profile)
    half = int(math.ceil(4 * psf_sigma_px))
    k = np.exp(-0.5 * (np.arange(-half, half + 1) / psf_sigma_px) ** 2)
    k /= math.sqrt((k**2).sum())
    filtered = np.convolve(profile - np.median(profile), k[::-1], mode="same")

    corridor = np.abs(offsets) <= max_offset_px
    peak = int(np.flatnonzero(corridor)[np.argmax(filtered[corridor])])
    away = np.abs(offsets - offsets[peak]) > 3 * half
    noise = 1.4826 * np.median(np.abs(filtered[away] - np.median(filtered[away])))
    if not noise > 0:
        return None
    snr = float((filtered[peak] - np.median(filtered[away])) / noise)
    if snr < min_snr:
        return None
    o = float(offsets[peak])
    # The line at the best offset, clipped to the image, then its ends where the signal is.
    line = _clip_to_image(x0 + o * nx, y0 + o * ny, ux, uy, w, h)
    if line is None:
        return None
    candidate = Streak(*line, snr, NAME)
    # The profile already proved the trail; the ends are where its signal is along the line.
    s = _refine_ends(clean, std, candidate, from_peak=True, min_median_sigma=0.0)
    if s is None:
        return None
    return Streak(s.x0, s.y0, s.x1, s.y1, snr, NAME)


def _clip_to_image(px, py, ux, uy, w, h):
    """Ends of the line through (px, py) with direction (ux, uy) inside the image."""
    lo, hi = -math.inf, math.inf
    for p, u, size in ((px, ux, w - 1), (py, uy, h - 1)):
        if abs(u) < 1e-12:
            if not 0 <= p <= size:
                return None
            continue
        a, b = (0 - p) / u, (size - p) / u
        lo, hi = max(lo, min(a, b)), min(hi, max(a, b))
    if hi - lo < 2:
        return None
    return (px + lo * ux, py + lo * uy, px + hi * ux, py + hi * uy)
