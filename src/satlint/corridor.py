"""The uncertainty corridor of a predicted track: how far across it the real trail may be.

Public orbital elements lose accuracy with age, so the corridor of a track is as wide as
the age of its elements asks for. satlint ships no widths: the caller gives a table of
half-widths by element age, such as the one the prediction protocol measures
(docs/validation/prediction-protocol.md). Without a table, a track has no corridor.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path

from astropy.wcs import WCS
from astropy.wcs.utils import proj_plane_pixel_scales

COLUMNS = ("age_min_days", "age_max_days", "half_width_arcsec")


class CorridorTableError(ValueError):
    """A table of corridor widths cannot be read."""


@dataclass(frozen=True)
class CorridorTable:
    """Half-width of the corridor across a track, in arcseconds, by bin of element age.

    Each row is ``(age_min_days, age_max_days, half_width_arcsec)``.
    """

    rows: tuple[tuple[float, float, float], ...]

    def half_width_arcsec(self, age_days: float) -> float | None:
        """The half-width for elements of this age, older or newer than the exposure.

        ``None`` when no bin holds the age: a width is never extrapolated.
        """
        age = abs(age_days)
        for low, high, width in self.rows:
            if low <= age < high:
                return width
        return None


def read_corridor_table(path: str | Path) -> CorridorTable:
    """Read a CSV table with the columns ``age_min_days``, ``age_max_days`` and
    ``half_width_arcsec``; other columns are ignored."""
    path = Path(path)
    rows: list[tuple[int, float, float, float]] = []
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        try:
            missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
            if missing:
                raise CorridorTableError(f"{path}: no column {', '.join(missing)}")
            for record in reader:
                line = reader.line_num
                try:
                    low, high, width = (float(record[c]) for c in COLUMNS)
                except (TypeError, ValueError) as exc:
                    raise CorridorTableError(f"{path}, line {line}: not a number") from exc
                if not (0 <= low < high and math.isfinite(high)):
                    raise CorridorTableError(
                        f"{path}, line {line}: the age bin needs 0 <= age_min_days < age_max_days"
                    )
                if not (width >= 0 and math.isfinite(width)):
                    raise CorridorTableError(
                        f"{path}, line {line}: half_width_arcsec must be zero or more"
                    )
                rows.append((line, low, high, width))
        except csv.Error as exc:
            # The header or a row that csv cannot parse. reader.line_num stays on the last
            # line read without error: the reader underneath counts the one that failed.
            raise CorridorTableError(f"{path}, line {reader.reader.line_num}: {exc}") from exc
    if not rows:
        raise CorridorTableError(f"{path}: no row")
    rows.sort(key=lambda r: r[1])
    for previous, row in zip(rows, rows[1:], strict=False):
        if row[1] < previous[2]:
            raise CorridorTableError(
                f"{path}, line {row[0]}: the age bin overlaps the one of line {previous[0]}"
            )
    return CorridorTable(tuple((low, high, width) for _, low, high, width in rows))


def pixel_scale_arcsec(wcs: WCS) -> float:
    """Mean size of a pixel on the sky, in arcseconds."""
    return float(proj_plane_pixel_scales(wcs).mean() * 3600.0)
