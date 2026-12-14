"""Pair detected streaks with predicted tracks, and draw the streak mask.

A detected streak matches a predicted track when it runs in the same direction (within
``max_angle_deg``) and both its ends lie within ``max_offset_px`` of the predicted line.
Only the distance across the track is checked: the error of public orbital elements is
mostly along the track, so a satellite often crosses the image earlier or later than
predicted, on the same line.

Each streak is paired with at most one track and each track with at most one streak,
closest first. What is left is reported as is: a detected streak with no known object
("unmatched"), or a predicted track with no detected streak (too faint, in the Earth's
shadow, or missed).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from satlint.detect import Streak
from satlint.predict import Segment, Track


@dataclass(frozen=True)
class Match:
    track: Track | None
    streak: Streak | None
    offset_px: float | None  # largest distance of the streak's ends from the predicted line
    angle_diff_deg: float | None

    @property
    def status(self) -> str:
        if self.track is not None and self.streak is not None:
            return "matched"
        return "unmatched" if self.streak is not None else "not detected"


def match(
    tracks: Sequence[Track],
    streaks: Sequence[Streak],
    *,
    max_offset_px: float = 20.0,
    max_angle_deg: float = 2.0,
) -> list[Match]:
    """Matched pairs first (closest first), then unmatched streaks, then undetected tracks."""
    pairs = []
    for i, track in enumerate(tracks):
        for j, streak in enumerate(streaks):
            best = None
            for seg in track.segments:
                if seg.length_px == 0:
                    continue
                angle = _angle_diff(seg, streak)
                offset = _offset(seg, streak)
                fits_track = angle <= max_angle_deg and offset <= max_offset_px
                if fits_track and (best is None or offset < best[0]):
                    best = (offset, angle)
            if best is not None:
                pairs.append((best[0], best[1], i, j))
    used_tracks: set[int] = set()
    used_streaks: set[int] = set()
    out: list[Match] = []
    for offset, angle, i, j in sorted(pairs):
        if i in used_tracks or j in used_streaks:
            continue
        used_tracks.add(i)
        used_streaks.add(j)
        out.append(Match(tracks[i], streaks[j], offset, angle))
    out += [Match(None, s, None, None) for j, s in enumerate(streaks) if j not in used_streaks]
    out += [Match(t, None, None, None) for i, t in enumerate(tracks) if i not in used_tracks]
    return out


def streak_mask(shape: tuple[int, int], streaks: Sequence[Streak], half_width_px: float = 5.0):
    """A uint8 mask, 1 on the pixels within ``half_width_px`` of a detected streak."""
    rows, cols = np.indices(shape)
    mask = np.zeros(shape, dtype=np.uint8)
    for s in streaks:
        if s.length_px == 0:
            continue
        ux, uy = (s.x1 - s.x0) / s.length_px, (s.y1 - s.y0) / s.length_px
        along = (cols - s.x0) * ux + (rows - s.y0) * uy
        across = np.abs((cols - s.x0) * uy - (rows - s.y0) * ux)
        inside = (along >= -half_width_px) & (along <= s.length_px + half_width_px)
        mask[inside & (across <= half_width_px)] = 1
    return mask


def _angle_diff(seg: Segment, streak: Streak) -> float:
    a = math.degrees(math.atan2(seg.y1 - seg.y0, seg.x1 - seg.x0)) % 180.0
    d = abs(a - streak.angle_deg)
    return min(d, 180.0 - d)


def _offset(seg: Segment, streak: Streak) -> float:
    ux, uy = (seg.x1 - seg.x0) / seg.length_px, (seg.y1 - seg.y0) / seg.length_px
    return max(
        abs((x - seg.x0) * uy - (y - seg.y0) * ux)
        for x, y in ((streak.x0, streak.y0), (streak.x1, streak.y1))
    )


DQ_SATELLITE_BIT = 16384  # the bit acstools uses for satellite trails in HST DQ arrays


def write_dq(path, hdu: int, mask: np.ndarray, bit: int = DQ_SATELLITE_BIT) -> str:
    """Set ``bit`` on the masked pixels of the image's data quality extension, in place.

    The extension is the ``DQ`` one with the same shape as the image, if the file has one;
    otherwise a ``DQ`` extension is appended. Other bits are left as they are. Returns what
    was done, for the report.
    """
    from astropy.io import fits

    if bit <= 0 or bit & (bit - 1):
        raise ValueError(f"--dq-bit must be a power of two, got {bit}")
    with fits.open(path, mode="update") as hdul:
        shape = hdul[hdu].data.shape
        target = next(
            (h for h in hdul if h.name == "DQ" and h.data is not None and h.data.shape == shape),
            None,
        )
        if target is None:
            dq = np.zeros(shape, dtype=np.int32)
            dq[mask > 0] = bit
            hdul.append(fits.ImageHDU(dq, name="DQ"))
            return f"DQ extension added, bit {bit} on {int((mask > 0).sum())} pixels"
        if np.issubdtype(target.data.dtype, np.integer) and bit > np.iinfo(target.data.dtype).max:
            raise ValueError(f"bit {bit} does not fit the {target.data.dtype} DQ extension")
        target.data[mask > 0] |= np.asarray(bit, dtype=target.data.dtype)
        return f"bit {bit} set on {int((mask > 0).sum())} pixels of the existing DQ extension"
