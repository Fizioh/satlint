"""Injection-recovery bench: how many synthetic trails each detector finds, by brightness.

Synthetic trails are added to an image (a real FITS image, or Gaussian noise), the detectors
are run, and each injected trail is marked recovered or not. Streaks already found in the
image before any injection are set aside, so that only the injected trails are counted;
other detections on the injected image are false positives.

A detection on the line of the injected trail that covers less than half of it is counted
as partial, neither recovered nor false.

One trial = one image with one injected trail, so that trails never overlap and each
detection can be attributed. Everything is drawn from a seeded generator: the same command
gives the same rows.

    satlint-bench [IMAGE] --trials 50 --peaks 0.5,1,2,4,8 --output rows.csv
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from satlint.detect import Streak, background, bad_pixels, drop_artifacts, find
from satlint.guided import along_tracks

WIDTH_SIGMA_PX = 1.2  # Gaussian cross-section of the injected trails (sigma, pixels)
MIN_LENGTH_PX = 100.0
PREDICTION_OFFSET_PX = 8.0  # prediction error across the track given to the guided search

# A detection recovers an injected trail when it runs in the same direction, lies on its
# line, and covers at least half of it.
MAX_ANGLE_DEG = 2.0
MAX_OFFSET_PX = 4.0
MIN_OVERLAP = 0.5


@dataclass(frozen=True)
class Trail:
    x0: float
    y0: float
    x1: float
    y1: float
    peak_sigma: float  # peak of the cross-section, in units of the background noise

    @property
    def length_px(self) -> float:
        return math.hypot(self.x1 - self.x0, self.y1 - self.y0)

    @property
    def angle_deg(self) -> float:
        return math.degrees(math.atan2(self.y1 - self.y0, self.x1 - self.x0)) % 180.0


def inject(image: np.ndarray, trail: Trail, std: float) -> np.ndarray:
    """``image`` plus a straight trail with a Gaussian cross-section."""
    rows, cols = np.indices(image.shape)
    dx, dy = trail.x1 - trail.x0, trail.y1 - trail.y0
    length = trail.length_px
    along = ((cols - trail.x0) * dx + (rows - trail.y0) * dy) / length
    across = ((cols - trail.x0) * dy - (rows - trail.y0) * dx) / length
    profile = np.exp(-0.5 * (across / WIDTH_SIGMA_PX) ** 2)
    inside = (along >= 0) & (along <= length)
    return image + np.where(inside, trail.peak_sigma * std * profile, 0.0)


def random_trail(rng: np.random.Generator, shape, peak_sigma: float) -> Trail:
    """A trail with a uniform direction, crossing a random part of the image."""
    ny, nx = shape
    if math.hypot(nx - 1, ny - 1) < 1.2 * MIN_LENGTH_PX:
        raise ValueError(f"image {ny}x{nx} too small for trails of {MIN_LENGTH_PX:g} px or more")
    while True:
        x0, x1 = rng.uniform(0, nx - 1, 2)
        y0, y1 = rng.uniform(0, ny - 1, 2)
        t = Trail(float(x0), float(y0), float(x1), float(y1), peak_sigma)
        if t.length_px >= MIN_LENGTH_PX:
            return t


def tolerance_px(detector_name: str, shape) -> float:
    """Distance across the trail allowed for a detection's ends.

    The ``mrt`` detector works on an image reduced by blocks, so its ends are only known to
    one reduced pixel: the tolerance grows with the reduction factor.
    """
    if detector_name == "mrt":
        from satlint.mrt import MAX_SIDE_PX

        return max(MAX_OFFSET_PX, float(math.ceil(max(shape) / MAX_SIDE_PX)) * 2.0)
    return MAX_OFFSET_PX


def on_line(s: Streak, t: Trail, tol_px: float = MAX_OFFSET_PX) -> bool:
    """Same direction, and both ends of the detection on the line of the trail."""
    d = abs(s.angle_deg - t.angle_deg)
    if min(d, 180.0 - d) > MAX_ANGLE_DEG:
        return False
    ux, uy = (t.x1 - t.x0) / t.length_px, (t.y1 - t.y0) / t.length_px
    return all(
        abs((x - t.x0) * uy - (y - t.y0) * ux) <= tol_px for x, y in ((s.x0, s.y0), (s.x1, s.y1))
    )


def recovers(s: Streak, t: Trail, tol_px: float = MAX_OFFSET_PX) -> bool:
    """On the line of the trail and covering at least half of it."""
    if not on_line(s, t, tol_px):
        return False
    ux, uy = (t.x1 - t.x0) / t.length_px, (t.y1 - t.y0) / t.length_px
    a = sorted(((s.x0 - t.x0) * ux + (s.y0 - t.y0) * uy, (s.x1 - t.x0) * ux + (s.y1 - t.y0) * uy))
    overlap = max(0.0, min(a[1], t.length_px) - max(a[0], 0.0))
    return overlap >= MIN_OVERLAP * t.length_px


def _guided(data, trail: Trail, rng: np.random.Generator) -> list[Streak]:
    """The matched filter along a prediction offset across the trail by a fixed distance."""
    from astropy.time import Time

    from satlint.predict import Segment, Track

    side = rng.choice([-1.0, 1.0])
    nx, ny = -(trail.y1 - trail.y0) / trail.length_px, (trail.x1 - trail.x0) / trail.length_px
    o = side * PREDICTION_OFFSET_PX
    t0 = Time("2000-01-01T00:00:00")
    seg = Segment(
        trail.x0 + o * nx, trail.y0 + o * ny, trail.x1 + o * nx, trail.y1 + o * ny, t0, t0
    )
    track = Track(0, "injected", "bench", t0, 0.0, True, [seg])
    return along_tracks(data, [track])


def run(
    image: np.ndarray,
    *,
    detectors: Sequence[str],
    peaks: Sequence[float],
    trials: int,
    seed: int = 0,
    saturation: float | None = None,
    false_positives: list[dict] | None = None,
) -> list[dict]:
    """One row per trial and detector, each run the way ``satlint lint`` runs it
    (:func:`satlint.detect.find`, with the image's saturation level).

    When ``false_positives`` is a list, each false streak is appended to it (detector,
    brightness, trial, ends, length, signal-to-noise ratio), for the error analysis."""
    if trials < 1 or not peaks:
        raise ValueError("at least one trial and one brightness are needed")
    image = np.asarray(image, dtype=float)
    _, std = background(image)
    names = [*detectors, "matched-filter"]
    bad = bad_pixels(image, saturation)
    before = {name: find(name, image, saturation) for name in detectors}
    rows = []
    for peak in peaks:
        # One generator per brightness: running one brightness alone (in a job of its own,
        # say) gives the same rows as running it among others.
        rng = np.random.default_rng([seed, int(round(peak * 1000))])
        for k in range(trials):
            trail = random_trail(rng, image.shape, peak)
            data = inject(image, trail, std)
            guided_rng = np.random.default_rng([seed, int(round(peak * 1000)), k])
            for name in names:
                found = (
                    drop_artifacts(_guided(data, trail, guided_rng), bad)
                    if name == "matched-filter"
                    else find(name, data, saturation)
                )
                tol = tolerance_px(name, image.shape)
                hit = any(recovers(s, trail, tol) for s in found)
                partial = not hit and any(on_line(s, trail, tol) for s in found)
                new = [
                    s
                    for s in found
                    if not on_line(s, trail, tol)
                    and not any(_already(s, b) for b in before.get(name, []))
                ]
                if false_positives is not None:
                    false_positives.extend(
                        {
                            "detector": name,
                            "peak_sigma": peak,
                            "trial": k,
                            "x0": round(s.x0, 1),
                            "y0": round(s.y0, 1),
                            "x1": round(s.x1, 1),
                            "y1": round(s.y1, 1),
                            "length_px": round(s.length_px, 1),
                            "snr": round(s.snr, 1),
                        }
                        for s in new
                    )
                rows.append(
                    {
                        "detector": name,
                        "peak_sigma": peak,
                        "trial": k,
                        "length_px": round(trail.length_px, 1),
                        "angle_deg": round(trail.angle_deg, 2),
                        "recovered": int(hit),
                        "partial": int(partial),
                        "false_positives": len(new),
                    }
                )
    return rows


ALREADY_PX = 20.0  # a streak found again within 20 px across the line of the first one


def _already(s: Streak, b: Streak, tol_px: float = ALREADY_PX) -> bool:
    """Whether ``s`` is ``b`` found again, ``b`` being a streak found before any trail was
    injected (step 2 of the protocol): ``s`` lies on the line of ``b``, or both its ends
    are within ``tol_px`` of ``b`` itself.

    A trail already in the image is often found again with other ends once a trail is
    injected (shorter, or cut where the new trail crosses it), and a short artefact (the
    edge of a star, a bleed) with another direction: it is still what was there before,
    not a false positive.
    """
    if b.length_px == 0:
        return False
    if on_line(s, Trail(b.x0, b.y0, b.x1, b.y1, 0.0), tol_px):
        return True
    return all(_to_segment(x, y, b) <= tol_px for x, y in ((s.x0, s.y0), (s.x1, s.y1)))


def _to_segment(x: float, y: float, b: Streak) -> float:
    """Distance from a point to the segment ``b``."""
    dx, dy = b.x1 - b.x0, b.y1 - b.y0
    t = max(0.0, min(1.0, ((x - b.x0) * dx + (y - b.y0) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - (b.x0 + t * dx), y - (b.y0 + t * dy))


def read_rows(path: Path) -> list[dict]:
    """The rows of a CSV written with ``--output``, with their numbers parsed."""
    with Path(path).open(newline="") as fh:
        return [
            {
                **r,
                "peak_sigma": float(r["peak_sigma"]),
                "trial": int(r["trial"]),
                "recovered": int(r["recovered"]),
                "partial": int(r["partial"]),
                "false_positives": int(r["false_positives"]),
            }
            for r in csv.DictReader(fh)
        ]


def summary(rows: Sequence[dict]) -> list[dict]:
    """Completeness (with a 95% Wilson interval) and false positives per trial, by peak."""
    out = []
    keys = sorted({(r["detector"], r["peak_sigma"]) for r in rows})
    for name, peak in keys:
        sel = [r for r in rows if r["detector"] == name and r["peak_sigma"] == peak]
        n = len(sel)
        k = sum(r["recovered"] for r in sel)
        lo, hi = _wilson(k, n)
        out.append(
            {
                "detector": name,
                "peak_sigma": peak,
                "trials": n,
                "recovered": k,
                "partial": sum(r["partial"] for r in sel),
                "completeness": k / n,
                "ci95_low": lo,
                "ci95_high": hi,
                "false_positives_per_trial": sum(r["false_positives"] for r in sel) / n,
            }
        )
    return out


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def to_markdown(table: Sequence[dict]) -> str:
    lines = [
        "| Detector | Peak (sigma) | Trials | Completeness (95% interval) | Partial "
        "| False positives / trial |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in table:
        lines.append(
            f"| {r['detector']} | {r['peak_sigma']:g} | {r['trials']} "
            f"| {r['completeness']:.2f} ({r['ci95_low']:.2f}-{r['ci95_high']:.2f}) "
            f"| {r['partial']} "
            f"| {r['false_positives_per_trial']:.2f} |"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="satlint-bench",
        description="Inject synthetic trails and measure how many each detector recovers.",
    )
    parser.add_argument("image", nargs="?", type=Path, help="FITS image (default: Gaussian noise)")
    parser.add_argument("--hdu", type=int, help="HDU of the image (default: first image)")
    parser.add_argument("--detectors", default="hough", help="comma-separated (default: hough)")
    parser.add_argument(
        "--peaks", default="0.5,1,2,4,8", help="peak brightness in sigma, comma-separated"
    )
    parser.add_argument("--trials", type=int, default=50, help="trials per peak (default: 50)")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--size", default="512,512", help="noise image size ROWS,COLS")
    parser.add_argument("--output", type=Path, help="also write one row per trial (CSV)")
    parser.add_argument(
        "--false-positives",
        type=Path,
        metavar="CSV",
        help="also write one row per false streak: where it is, for the error analysis",
    )
    parser.add_argument(
        "--summarize",
        type=Path,
        nargs="+",
        metavar="CSV",
        help="print the table for rows already written with --output (several runs can be "
        "given, one per brightness say) instead of running trials",
    )
    args = parser.parse_args(argv)
    if args.summarize:
        try:
            rows = [r for path in args.summarize for r in read_rows(path)]
        except (OSError, KeyError, ValueError) as exc:
            print(f"satlint-bench: {exc}", file=sys.stderr)
            return 2
        print(to_markdown(summary(rows)))
        return 0
    try:
        if args.image:
            from astropy.io import fits

            with fits.open(args.image) as hdul:
                index = (
                    args.hdu
                    if args.hdu is not None
                    else next(
                        i for i, h in enumerate(hdul) if h.data is not None and h.data.ndim == 2
                    )
                )
                image = np.asarray(hdul[index].data, dtype=float)
                saturation = hdul[index].header.get("SATURATE")
        else:
            ny, nx = (int(v) for v in args.size.split(","))
            image = np.random.default_rng(args.seed).normal(0.0, 1.0, (ny, nx))
            saturation = None
        peaks = [float(v) for v in args.peaks.split(",")]
        names = [v.strip() for v in args.detectors.split(",") if v.strip()]
        false_positives: list[dict] = []
        rows = run(
            image,
            detectors=names,
            peaks=peaks,
            trials=args.trials,
            seed=args.seed,
            saturation=float(saturation) if saturation is not None else None,
            false_positives=false_positives,
        )
    except (OSError, ValueError, StopIteration, RuntimeError) as exc:
        print(f"satlint-bench: {exc}", file=sys.stderr)
        return 2
    if args.output:
        with args.output.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    if args.false_positives:
        fields = ["detector", "peak_sigma", "trial", "x0", "y0", "x1", "y1", "length_px", "snr"]
        with args.false_positives.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(false_positives)
    print(to_markdown(summary(rows)))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
