"""The streak catalogue: one row per detected streak, written as Parquet or VOTable.

Parquet is the main format (compact, typed, read by pandas, polars, DuckDB and astropy);
VOTable is the exchange format of the Virtual Observatory tools (TOPCAT, Aladin). The format
follows the file extension: ``.parquet``, or ``.vot`` / ``.xml`` for VOTable.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from astropy.table import MaskedColumn, Table

from satlint import __version__
from satlint.fits import Exposure
from satlint.match import Match

COLUMNS = {
    "image": "file name of the image",
    "hdu": "HDU of the image",
    "exposure_start": "start of the exposure (UTC, ISO)",
    "exptime_s": "exposure time (s)",
    "detector": "detector that found the streak (matched-filter: along a predicted track)",
    "x0": "first end, column (pixel, 0-based)",
    "y0": "first end, row (pixel, 0-based)",
    "x1": "second end, column (pixel, 0-based)",
    "y1": "second end, row (pixel, 0-based)",
    "ra0": "first end, right ascension (deg, ICRS)",
    "dec0": "first end, declination (deg, ICRS)",
    "ra1": "second end, right ascension (deg, ICRS)",
    "dec1": "second end, declination (deg, ICRS)",
    "length_px": "length (pixels)",
    "snr": "integrated signal-to-noise ratio",
    "status": "matched (with a known object) or unmatched",
    "norad_id": "NORAD catalogue number of the matched object",
    "name": "name of the matched object",
    "offset_px": "largest distance of the streak's ends from the predicted line (pixels)",
    "angle_diff_deg": "angle between the streak and the predicted track (deg)",
    "elements_source": "source of the orbital elements of the matched object",
    "elements_age_days": "age of those elements at mid-exposure (days)",
    "sunlit": "matched object sunlit when it crosses the image",
}


def catalogue(exposure: Exposure, matches: Sequence[Match]) -> Table:
    """One row per detected streak, matched or not."""
    rows = [m for m in matches if m.streak is not None]
    s = [m.streak for m in rows]
    t = [m.track for m in rows]
    xs0, ys0 = np.array([v.x0 for v in s], float), np.array([v.y0 for v in s], float)
    xs1, ys1 = np.array([v.x1 for v in s], float), np.array([v.y1 for v in s], float)
    sky0 = exposure.wcs.pixel_to_world(xs0, ys0) if rows else None
    sky1 = exposure.wcs.pixel_to_world(xs1, ys1) if rows else None
    no_match = [x is None for x in t]

    def masked(values, dtype, fill):
        return MaskedColumn(
            [fill if v is None else v for v in values], dtype=dtype, mask=no_match or None
        )

    table = Table()
    table["image"] = [Path(exposure.path).name] * len(rows)
    table["hdu"] = np.full(len(rows), exposure.hdu, dtype=np.int16)
    table["exposure_start"] = [exposure.start.isot] * len(rows)
    table["exptime_s"] = np.full(len(rows), exposure.exptime_s)
    table["detector"] = [v.detector for v in s] if rows else np.array([], str)
    table["x0"], table["y0"], table["x1"], table["y1"] = xs0, ys0, xs1, ys1
    table["ra0"] = sky0.ra.deg if rows else np.array([], float)
    table["dec0"] = sky0.dec.deg if rows else np.array([], float)
    table["ra1"] = sky1.ra.deg if rows else np.array([], float)
    table["dec1"] = sky1.dec.deg if rows else np.array([], float)
    table["length_px"] = np.array([v.length_px for v in s], float)
    table["snr"] = np.array([v.snr for v in s], float)
    table["status"] = [m.status for m in rows] if rows else np.array([], str)
    table["norad_id"] = masked([x and x.norad_id for x in t], np.int64, 0)
    table["name"] = masked([x and x.name for x in t], str, "")
    table["offset_px"] = masked([m.offset_px for m in rows], float, np.nan)
    table["angle_diff_deg"] = masked([m.angle_diff_deg for m in rows], float, np.nan)
    table["elements_source"] = masked([x and x.source for x in t], str, "")
    table["elements_age_days"] = masked([x and x.elements_age_days for x in t], float, np.nan)
    table["sunlit"] = masked([None if x is None else x.sunlit for x in t], bool, False)
    for name, text in COLUMNS.items():
        table[name].description = text
    site = exposure.site
    table.meta.update({"satlint_version": __version__, "site": site.name})
    if site.in_orbit:
        table.meta["site_norad_id"] = site.norad_id
    else:
        table.meta.update(
            {
                "site_lat_deg": site.lat_deg,
                "site_lon_deg": site.lon_deg,
                "site_height_m": site.height_m,
            }
        )
    return table


def write_catalogue(table: Table, path: Path) -> None:
    """Write as Parquet or VOTable, from the extension of ``path``."""
    suffix = Path(path).suffix.lower()
    if suffix == ".parquet":
        _write_parquet(table, path)
    elif suffix in (".vot", ".xml"):
        table.write(path, format="votable", overwrite=True)
    else:
        raise ValueError(f"catalogue format from {path}: use .parquet, .vot or .xml")


def _write_parquet(table: Table, path: Path) -> None:
    """Parquet with real nulls for masked values (astropy's writer stores the fill value)."""
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise ImportError('writing Parquet needs pyarrow: pip install "satlint[parquet]"') from exc
    arrays, fields = [], []
    for name in table.colnames:
        col = table[name]
        mask = np.asarray(col.mask) if hasattr(col, "mask") else None
        values = np.asarray(col)
        if values.dtype.kind == "U":
            values = values.astype(object)
        array = pa.array(values, mask=mask if mask is not None and mask.any() else None)
        arrays.append(array)
        fields.append(pa.field(name, array.type, metadata={"description": col.description or ""}))
    meta = {k: str(v) for k, v in table.meta.items()}
    pq.write_table(pa.Table.from_arrays(arrays, schema=pa.schema(fields, metadata=meta)), path)
