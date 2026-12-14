"""The ``mrt`` detector: acstools' findsat_mrt (modified Radon transform) behind satlint's
detector interface.

findsat_mrt sums the image along every line, finds the lines whose sum stands out, and
keeps those whose signal is wide enough, strong enough and present along most of their
length. It is slower than the Hough detector. It needs the ``mrt`` extra (acstools and
photutils).

Large images are averaged down by blocks first (the transform grows fast with the image
size), and the ends found on the reduced image are scaled back. findsat_mrt returns lines
that cross the whole image, and can be a fraction of a degree off; satlint first adjusts
each line's angle and offset to the signal, then places the ends where the signal is.
"""

from __future__ import annotations

import contextlib
import io
import logging
import math
import warnings

import numpy as np

from satlint.detect import DetectorError, Streak, _refine_ends, background

NAME = "mrt"
MAX_SIDE_PX = 512  # larger images are reduced by blocks before the transform


def mrt(
    data: np.ndarray,
    *,
    min_snr: float = 5.0,
    min_length_px: float = 25.0,
    max_width_px: float = 75.0,
    max_side_px: int = MAX_SIDE_PX,
) -> list[Streak]:
    """Streaks found by findsat_mrt, as satlint streaks in the pixels of ``data``."""
    try:
        from acstools.findsat_mrt import TrailFinder
        from astropy.nddata import block_reduce
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise DetectorError('the mrt detector needs acstools: pip install "satlint[mrt]"') from exc
    try:
        import photutils  # noqa: F401  # findsat_mrt silently finds nothing without it
    except ImportError as exc:  # pragma: no cover
        raise DetectorError('the mrt detector needs photutils: pip install "satlint[mrt]"') from exc

    data = np.asarray(data, dtype=float)
    median, std = background(data)
    if not std > 0:
        return []
    clean = np.where(np.isfinite(data), data - median, 0.0)
    factor = max(1, math.ceil(max(clean.shape) / max_side_px))
    small = block_reduce(clean, factor, func=np.mean) if factor > 1 else clean

    quiet = logging.getLogger("findsat_mrt"), logging.getLogger("utils_findsat_mrt")
    levels = [log.level for log in quiet]
    for log in quiet:
        log.setLevel(logging.WARNING)
    try:
        with contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings():
            # Expected on blank parts of the transform and on images without trails.
            warnings.simplefilter("ignore", RuntimeWarning)
            warnings.filterwarnings("ignore", message="No sources were found")
            finder = TrailFinder(
                small,
                processes=1,
                plot=False,
                save_catalog=False,
                save_diagnostic=False,
                threshold=min_snr,
                min_length=max(int(min_length_px / factor), 5),
                max_width=max(int(max_width_px / factor), 3),
            )
            finder.run_mrt()
            finder.find_mrt_sources()
            finder.filter_sources()
    finally:
        for log, level in zip(quiet, levels, strict=True):
            log.setLevel(level)

    sources = getattr(finder, "source_list", None)
    if sources is None:
        return []
    # The ends are found on the image the transform saw, where the line is exact, then
    # scaled back to the pixels of the full image.
    _, small_std = background(small)
    clipped = np.minimum(small, 5.0 * small_std)
    streaks = []
    for row in sources:
        if int(row["status"]) != 2:  # 2: passed every findsat_mrt check
            continue
        (x0, y0), (x1, y1) = np.asarray(row["endpoints"], dtype=float)
        chord = _refit(clipped, Streak(x0, y0, x1, y1, float(row["snr"]), NAME))
        e = _refine_ends(clipped, small_std, chord, from_peak=True, min_median_sigma=0.0)
        e = e or chord
        x0, y0, x1, y1 = ((v + 0.5) * factor - 0.5 for v in (e.x0, e.y0, e.x1, e.y1))
        s = Streak(x0, y0, x1, y1, float(row["snr"]), NAME)
        if s.length_px >= min_length_px:
            streaks.append(s)
    return sorted(streaks, key=lambda s: -s.snr)


def _refit(clipped: np.ndarray, s: Streak, max_angle_deg: float = 1.5, max_offset_px: float = 3.0):
    """The line near ``s`` (rotated about its middle, shifted across) with the most signal.

    findsat_mrt quantises angles; over a line crossing the image, a few tenths of a degree
    take the trail out of a 3-pixel band at one end.
    """
    h, w = clipped.shape
    mx, my = (s.x0 + s.x1) / 2, (s.y0 + s.y1) / 2
    base = math.atan2(s.y1 - s.y0, s.x1 - s.x0)
    half = s.length_px / 2
    t = np.arange(-half, half + 1.0)
    best, best_score = s, -np.inf
    for da in np.radians(np.arange(-max_angle_deg, max_angle_deg + 1e-9, 0.1)):
        ux, uy = math.cos(base + da), math.sin(base + da)
        for o in np.arange(-max_offset_px, max_offset_px + 1e-9, 0.5):
            xs = mx - o * uy + t * ux
            ys = my + o * ux + t * uy
            ok = (xs >= 0) & (xs <= w - 1) & (ys >= 0) & (ys <= h - 1)
            if ok.sum() < 10:
                continue
            score = clipped[np.rint(ys[ok]).astype(int), np.rint(xs[ok]).astype(int)].sum()
            if score > best_score:
                end = np.flatnonzero(ok)
                i, j = end[0], end[-1]
                best_score = score
                best = Streak(xs[i], ys[i], xs[j], ys[j], s.snr, s.detector)
    return best
