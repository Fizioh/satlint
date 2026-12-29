"""Streak detectors behind one interface.

A detector takes an image (a 2-D array) and returns the streaks it found, as segments in
pixel coordinates. Detectors are plugins: satlint ships ``hough`` (needs the ``hough``
extra, scikit-image) and ``mrt`` (acstools' findsat_mrt, needs the ``mrt`` extra), and
other packages can add their own through the
``satlint.detectors`` entry point group, with a callable that has the same signature as
:func:`hough`.

    from satlint.detect import detector
    streaks = detector("hough")(data)
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import entry_points

import numpy as np
from astropy.stats import sigma_clipped_stats


@dataclass(frozen=True)
class Streak:
    x0: float
    y0: float
    x1: float
    y1: float
    snr: float  # integrated signal along the streak over the noise of the same pixels
    detector: str

    @property
    def length_px(self) -> float:
        return math.hypot(self.x1 - self.x0, self.y1 - self.y0)

    @property
    def angle_deg(self) -> float:
        """Direction in [0, 180), from the x axis toward the y axis."""
        return math.degrees(math.atan2(self.y1 - self.y0, self.x1 - self.x0)) % 180.0


Detector = Callable[..., list[Streak]]


class DetectorError(RuntimeError):
    """A detector is unknown, or its optional dependency is not installed."""


def available() -> list[str]:
    """Names of the detectors that can be loaded."""
    return sorted({"hough", "mrt", *(ep.name for ep in entry_points(group="satlint.detectors"))})


def detector(name: str) -> Detector:
    """The detector called ``name``: built in, or from the ``satlint.detectors`` entry points."""
    if name == "hough":
        return hough
    if name == "mrt":
        from satlint.mrt import mrt

        return mrt
    for ep in entry_points(group="satlint.detectors"):
        if ep.name == name:
            return ep.load()
    raise DetectorError(f"unknown detector {name!r}; available: {', '.join(available())}")


def find(name: str, data: np.ndarray, saturation: float | None = None) -> list[Streak]:
    """The streaks detector ``name`` finds in ``data``, the way ``satlint lint`` runs it:
    without those along the detector rows or columns that touch a bad pixel, those shorter
    than ``SHORT_NEAR_BAD_PX`` that touch one at any angle (:func:`bad_pixels`,
    :func:`drop_artifacts`), and those that run along an edge of the image
    (:func:`drop_along_edges`).

    Hiding the bad pixels from the detector instead (as NaN) was tried on four ZTF images
    and gave more false streaks: the edges of the holes stand out in bright nebulae.
    """
    data = np.asarray(data, dtype=float)
    streaks = drop_artifacts(
        detector(name)(data), bad_pixels(data, saturation), short_px=SHORT_NEAR_BAD_PX
    )
    return drop_along_edges(streaks, data.shape)


# A blind detector's streak shorter than this that touches a saturated star is taken for a
# spike, a bleed trail or a halo, whatever its angle: on the ZTF M31 field such streaks
# were 51 to 131 px long, while injected trails as short as this that also touch a bad
# pixel came up in 1 trial out of 2000.
SHORT_NEAR_BAD_PX = 300.0
EDGE_PX = 15.0


def drop_along_edges(streaks: list[Streak], shape, edge_px: float = EDGE_PX) -> list[Streak]:
    """``streaks`` without those whose two ends lie within ``edge_px`` of the same side of
    the image: they run along the edge, where the background estimate is worst (on ZTF
    images, the edge of a bright galaxy cut by the frame)."""
    h, w = shape[:2]

    def side(x: float, y: float) -> set[str]:
        out = set()
        if x <= edge_px:
            out.add("left")
        if x >= w - 1 - edge_px:
            out.add("right")
        if y <= edge_px:
            out.add("bottom")
        if y >= h - 1 - edge_px:
            out.add("top")
        return out

    return [s for s in streaks if not side(s.x0, s.y0) & side(s.x1, s.y1)]


def bad_pixels(data: np.ndarray, saturation: float | None = None, grow_px: int = 2) -> np.ndarray:
    """Pixels that are not sky: the non-finite ones and, when the saturation level is known
    (the ``SATURATE`` header keyword), those at or above it, plus every pixel within
    ``grow_px`` of them, where the edges of bleed trails and saturated stars still stand out.
    """
    data = np.asarray(data)
    bad = ~np.isfinite(data)
    if saturation is not None and np.isfinite(saturation):
        with np.errstate(invalid="ignore"):
            bad |= data >= saturation
    return _grow(bad, grow_px)


def drop_artifacts(
    streaks: list[Streak],
    bad: np.ndarray,
    angle_tol_deg: float = 2.0,
    near_px: int = 3,
    short_px: float = 0.0,
) -> list[Streak]:
    """``streaks`` without those that pass within ``near_px`` of a bad pixel and either run
    along the detector rows or columns (within ``angle_tol_deg``) or are shorter than
    ``short_px``.

    Bleed trails, the diffraction spikes of telescopes whose spider is aligned with the
    detector, the row and column artifacts that start at saturated stars and bad columns
    all look like that. A satellite trail is lost only if it is within ``angle_tol_deg``
    of a row or a column and also crosses a saturated star or a bad column.
    """
    if not np.any(bad):
        return list(streaks)
    near = _grow(bad, near_px)
    h, w = near.shape
    kept = []
    for s in streaks:
        a = s.angle_deg
        along_axis = min(a, abs(a - 90.0), 180.0 - a) <= angle_tol_deg
        if along_axis or s.length_px < short_px:
            n = max(int(s.length_px), 1) + 1
            cols = np.clip(np.rint(np.linspace(s.x0, s.x1, n)).astype(int), 0, w - 1)
            rows = np.clip(np.rint(np.linspace(s.y0, s.y1, n)).astype(int), 0, h - 1)
            if near[rows, cols].any():
                continue
        kept.append(s)
    return kept


def _grow(mask: np.ndarray, px: int) -> np.ndarray:
    """``mask`` with every pixel within ``px`` (in x and in y) of a set pixel also set."""
    if px <= 0 or not mask.any():
        return mask.copy()
    out = mask.copy()
    for _ in range(px):  # one pixel at a time: a 3x3 maximum, done with shifted slices
        grown = out.copy()
        grown[1:, :] |= out[:-1, :]
        grown[:-1, :] |= out[1:, :]
        out = grown.copy()
        grown[:, 1:] |= out[:, :-1]
        grown[:, :-1] |= out[:, 1:]
        out = grown
    return out


def background(data: np.ndarray) -> tuple[float, float]:
    """Sigma-clipped median and standard deviation of the finite pixels."""
    finite = data[np.isfinite(data)]
    _, median, std = sigma_clipped_stats(finite, sigma=3.0, maxiters=5)
    return float(median), float(std)


def subtract_local_background(data: np.ndarray, box: int = 32) -> tuple[np.ndarray, float]:
    """``data`` minus a smooth background (medians of ``box``-pixel blocks, interpolated),
    with non-finite pixels set to 0, and the noise left once it is removed.

    Nebulae, galaxies and gradients are tens of pixels wide or more: removing them before
    thresholding keeps them from being taken for streaks, which are a few pixels wide.
    """
    data = np.asarray(data, dtype=float)
    ny, nx = data.shape
    by, bx = max(1, -(-ny // box)), max(1, -(-nx // box))
    padded = np.full((by * box, bx * box), np.nan)
    padded[:ny, :nx] = data
    blocks = padded.reshape(by, box, bx, box).transpose(0, 2, 1, 3).reshape(by, bx, -1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # blocks with no finite pixel
        medians = np.nanmedian(blocks, axis=2)
    fill = np.nanmedian(medians) if np.isfinite(medians).any() else 0.0
    medians = np.where(np.isfinite(medians), medians, fill)
    # Bilinear interpolation of the block medians, placed at the block centres.
    cy = (np.arange(by) + 0.5) * box - 0.5
    cx = (np.arange(bx) + 0.5) * box - 0.5
    rows = np.array([np.interp(np.arange(nx), cx, m) for m in medians])
    smooth = np.array([np.interp(np.arange(ny), cy, rows[:, j]) for j in range(nx)]).T
    clean = np.where(np.isfinite(data), data - smooth, 0.0)
    _, std = background(np.where(np.isfinite(data), clean, np.nan))
    return clean, std


def hough(
    data: np.ndarray,
    *,
    threshold_sigma: float = 2.0,
    min_length_px: float = 50.0,
    min_snr: float = 10.0,
    line_gap_px: int = 10,
    seed: int = 0,
    runs: int = 3,
) -> list[Streak]:
    """Straight streaks found by a probabilistic Hough transform on the bright pixels.

    Pixels more than ``threshold_sigma`` above the background are kept, isolated ones are
    dropped, the Hough transform proposes segments, collinear segments are merged, and a
    streak is kept when its integrated signal-to-noise ratio reaches ``min_snr``.

    The probabilistic transform samples pixels at random, so one run can report a
    feature of the image that another does not. The search is run ``runs`` times (seeds
    ``seed``, ``seed + 1``, ...) and a streak of the first run is kept only if most runs
    find it too: real trails are found every time, chance alignments are not.
    """
    try:
        from skimage.morphology import disk, opening
        from skimage.transform import probabilistic_hough_line
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise DetectorError(
            "the hough detector needs scikit-image: pip install 'satlint[hough]'"
        ) from exc

    clean, std = subtract_local_background(data)
    if not std > 0:
        return []
    bright = opening(clean > threshold_sigma * std, disk(1))

    def search(rng: int) -> list[Streak]:
        segments = probabilistic_hough_line(
            bright,
            threshold=10,
            line_length=int(min_length_px // 2),
            line_gap=line_gap_px,
            rng=rng,
        )
        return _score(clean, std, segments, min_length_px, min_snr)

    found = [search(seed + k) for k in range(max(runs, 1))]
    need = len(found) // 2 + 1
    return [
        s
        for s in found[0]
        if 1 + sum(any(_agree(s, o) for o in other) for other in found[1:]) >= need
    ]


def _agree(a: Streak, b: Streak, tol_px: float = 20.0) -> bool:
    """Whether two streaks are the same one found twice: both ends of the shorter lie
    within ``tol_px`` of the longer."""
    short, long_ = sorted((a, b), key=lambda s: s.length_px)
    if long_.length_px == 0:
        return False
    return all(
        _to_segment(x, y, long_) <= tol_px for x, y in ((short.x0, short.y0), (short.x1, short.y1))
    )


def _to_segment(x: float, y: float, b: Streak) -> float:
    dx, dy = b.x1 - b.x0, b.y1 - b.y0
    t = max(0.0, min(1.0, ((x - b.x0) * dx + (y - b.y0) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - (b.x0 + t * dx), y - (b.y0 + t * dy))


def _score(clean, std, segments, min_length_px, min_snr) -> list[Streak]:
    """The streaks made from the segments of one Hough run, joined, refined and scored."""
    # Collinear pieces of one faint streak are joined, then the whole is scored.
    candidates = [
        Streak(float(x0), float(y0), float(x1), float(y1), 0.0, "hough")
        for (x0, y0), (x1, y1) in _merge_collinear(segments)
    ]
    streaks = []
    joined = _join_along(sorted(candidates, key=lambda c: -c.length_px))
    refined = [
        r for c in joined if (r := _refine_ends(clean, std, c)) is not None and r.length_px > 0
    ]
    for c in _join_along(sorted(refined, key=lambda c: -c.length_px)):
        # Joining can bridge two separate pieces (spikes of two stars on one line, say):
        # the whole must still be continuous.
        if (
            c.length_px < min_length_px
            or not _continuous(clean, std, c)
            or not _narrow(clean, std, c)
        ):
            continue
        snr = _snr(clean, std, c.x0, c.y0, c.x1, c.y1)
        if snr >= min_snr:
            streaks.append(Streak(c.x0, c.y0, c.x1, c.y1, snr, "hough"))
    return sorted(streaks, key=lambda s: -s.snr)


def _join_along(streaks: list[Streak], offset_px: float = 6.0):
    """Join each streak lying along a longer one into it, spanning both."""
    kept: list[Streak] = []
    for s in streaks:
        for i, k in enumerate(kept):
            if _lies_along(s, k, offset_px):
                ux, uy = (k.x1 - k.x0) / k.length_px, (k.y1 - k.y0) / k.length_px
                ends = sorted(
                    [(k.x0, k.y0), (k.x1, k.y1), (s.x0, s.y0), (s.x1, s.y1)],
                    key=lambda p: (p[0] - k.x0) * ux + (p[1] - k.y0) * uy,
                )
                (ax, ay), (bx, by) = ends[0], ends[-1]
                kept[i] = Streak(ax, ay, bx, by, 0.0, k.detector)
                break
        else:
            kept.append(s)
    return kept


def _refine_ends(
    clean: np.ndarray,
    std: float,
    s: Streak,
    window: int = 21,
    *,
    from_peak: bool = False,
    min_median_sigma: float = 1.5,
) -> Streak | None:
    """Move the ends of a streak to where its signal starts and stops along its line.

    The line is followed across the whole image, the signal in a 3-pixel band is smoothed
    over ``window`` pixels, and the ends are those of the run above 3 times the noise of
    that average that contains the middle of the detection. Returns None when the signal
    is not continuous along the streak (stars in a row): the median of the band along it
    must stand above the noise.
    """
    h, w = clean.shape
    ux, uy = (s.x1 - s.x0) / s.length_px, (s.y1 - s.y0) / s.length_px
    reach = math.hypot(h, w)
    t = np.arange(-reach, reach + s.length_px, 1.0)
    xs, ys = s.x0 + t * ux, s.y0 + t * uy
    inside = (xs >= 0) & (xs <= w - 1) & (ys >= 0) & (ys <= h - 1)
    t, xs, ys = t[inside], xs[inside], ys[inside]
    if len(t) < window:
        return None
    band = np.zeros(len(t))
    for k in (-1, 0, 1):
        cols = np.clip(np.rint(xs - k * uy).astype(int), 0, w - 1)
        rows = np.clip(np.rint(ys + k * ux).astype(int), 0, h - 1)
        band += np.minimum(clean[rows, cols], 5.0 * std)
    smooth = np.convolve(band / 3.0, np.ones(window) / window, mode="same")
    above = smooth > 3.0 * std / math.sqrt(3 * window)
    # With from_peak, start from the brightest stretch of the line rather than the middle of
    # the given segment: a trail can cover any part of it.
    at_middle = int(np.argmin(np.abs(t - s.length_px / 2)))
    middle = int(np.argmax(smooth)) if from_peak else at_middle
    if not above[middle]:
        return None
    lo = middle
    while lo > 0 and above[lo - 1]:
        lo -= 1
    hi = middle
    while hi < len(t) - 1 and above[hi + 1]:
        hi += 1
    # The smoothing spreads the signal by half a window on each side, except where the
    # run reaches the edge of the image: the trail may simply go on beyond it.
    half = window // 2
    if lo > 0:
        lo = min(lo + half, middle)
    if hi < len(t) - 1:
        hi = max(hi - half, middle)
    if np.median(band[lo : hi + 1] / 3.0) < min_median_sigma * std / math.sqrt(3):
        return None
    return Streak(float(xs[lo]), float(ys[lo]), float(xs[hi]), float(ys[hi]), s.snr, s.detector)


def _continuous(
    clean: np.ndarray,
    std: float,
    s: Streak,
    min_median_sigma: float = 1.5,
    short_px: float = 150.0,
    short_min_cover: float = 0.95,
) -> bool:
    """Whether the signal is continuous along ``s``: the median of the 3-pixel band along it
    stands above the noise, as :func:`_refine_ends` requires (stars in a row do not pass).

    A streak shorter than ``short_px`` must also stand above that level on nearly all its
    length (``short_min_cover``): the short false streaks of crowded fields are chains of
    two or three stars or galaxies, with gaps between them, and a short real trail has
    none. Longer trails may fade or flare along the way, so they are not held to this.
    """
    band = _band(clean, std, s)
    level = min_median_sigma * std / math.sqrt(3)
    if np.median(band) < level:
        return False
    return s.length_px >= short_px or float(np.mean(band >= level)) >= short_min_cover


def _narrow(clean: np.ndarray, std: float, s: Streak, max_ratio: float = 0.5) -> bool:
    """Whether ``s`` is narrow: on each side, 6 to 8 pixels away, the median level along it
    is below ``max_ratio`` of the level on it. A trail is a few pixels wide; the edge of a
    galaxy or of a glow is bright on one side too."""
    centre = float(np.median(_band(clean, std, s)))
    if centre <= 0:
        return False
    for side in (1, -1):
        level = float(np.median(_band(clean, std, s, offsets=[side * k for k in (6, 7, 8)])))
        if level >= max_ratio * centre:
            return False
    return True


def _band(clean: np.ndarray, std: float, s: Streak, offsets=(-1, 0, 1)) -> np.ndarray:
    """The mean of the band along ``s`` made of the lines at ``offsets`` pixels across it
    (by default the 3-pixel band on it), one value per pixel of length, each pixel clipped
    at 5 sigma."""
    h, w = clean.shape
    n = max(int(s.length_px), 1) + 1
    xs, ys = np.linspace(s.x0, s.x1, n), np.linspace(s.y0, s.y1, n)
    ux, uy = (s.x1 - s.x0) / max(s.length_px, 1e-9), (s.y1 - s.y0) / max(s.length_px, 1e-9)
    band = np.zeros(n)
    for k in offsets:
        cols = np.clip(np.rint(xs - k * uy).astype(int), 0, w - 1)
        rows = np.clip(np.rint(ys + k * ux).astype(int), 0, h - 1)
        band += np.minimum(clean[rows, cols], 5.0 * std)
    return band / len(offsets)


def _lies_along(s: Streak, k: Streak, offset_px: float) -> bool:
    if k.length_px == 0:  # a single point has no direction
        return False
    # A short piece of a wide streak can be a few degrees off its direction, so only
    # the distance of its two ends from the longer streak's line is checked.
    ux, uy = (k.x1 - k.x0) / k.length_px, (k.y1 - k.y0) / k.length_px
    for x, y in ((s.x0, s.y0), (s.x1, s.y1)):
        if abs((x - k.x0) * uy - (y - k.y0) * ux) > offset_px:
            return False
    return True


def _merge_collinear(segments, angle_tol_deg: float = 3.0, offset_tol_px: float = 4.0):
    """Group segments on the same line and return the extreme ends of each group."""
    groups: list[dict] = []
    for (x0, y0), (x1, y1) in segments:
        theta = math.atan2(y1 - y0, x1 - x0) % math.pi
        # Distance of the line from the origin, measured along its normal.
        rho = -x0 * math.sin(theta) + y0 * math.cos(theta)
        for g in groups:
            dtheta = abs(theta - g["theta"])
            dtheta = min(dtheta, math.pi - dtheta)
            if math.degrees(dtheta) <= angle_tol_deg and abs(rho - _rho(g, theta)) <= offset_tol_px:
                g["points"] += [(x0, y0), (x1, y1)]
                break
        else:
            groups.append({"theta": theta, "points": [(x0, y0), (x1, y1)]})
    for g in groups:
        ux, uy = math.cos(g["theta"]), math.sin(g["theta"])
        ends = sorted(g["points"], key=lambda p: p[0] * ux + p[1] * uy)
        yield ends[0], ends[-1]


def _rho(group, theta):
    x, y = group["points"][0]
    return -x * math.sin(theta) + y * math.cos(theta)


def _snr(clean: np.ndarray, std: float, x0, y0, x1, y1, half_width: int = 1) -> float:
    """Signal along the segment, above the level just beside it, over the expected noise.

    The level beside it is the median of two bands 6 to 8 pixels away on each side: what
    stands out from its surroundings over a few pixels is a streak; a wide glow is not.
    """
    n = max(int(math.hypot(x1 - x0, y1 - y0)), 1)
    xs = np.linspace(x0, x1, n + 1)
    ys = np.linspace(y0, y1, n + 1)
    nx, ny = -(y1 - y0) / n, (x1 - x0) / n
    norm = math.hypot(nx, ny) or 1.0
    nx, ny = nx / norm, ny / norm

    def band(offsets):
        pixels = set()
        for k in offsets:
            cols = np.rint(xs + k * nx).astype(int)
            rows = np.rint(ys + k * ny).astype(int)
            ok = (rows >= 0) & (rows < clean.shape[0]) & (cols >= 0) & (cols < clean.shape[1])
            pixels.update(zip(rows[ok].tolist(), cols[ok].tolist(), strict=True))
        if not pixels:
            return np.array([])
        rows, cols = np.array(list(pixels)).T
        # Each pixel counts for at most 5 sigma, so a few stars do not make a streak.
        return np.minimum(clean[rows, cols], 5.0 * std)

    core = band(range(-half_width, half_width + 1))
    if not len(core):
        return 0.0
    side = band([-8, -7, -6, 6, 7, 8])
    level = float(np.median(side)) if len(side) else 0.0
    return float((core - level).sum() / (std * math.sqrt(len(core))))
