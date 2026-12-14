"""How far older orbital elements drift from newer ones: a measure of their error with age.

For each object present in two element files, the older set is propagated to the epoch of
the newer one and compared with it there. The newer set, at its own epoch, stands in for
the truth: this is the usual "TLE consistency" method. It does not measure the error of
the newer set itself, so it gives a lower bound of the error at a given age.

Differences are split into radial, in-track (along the motion) and cross-track components.
For a satellite trail, the cross-track error moves the whole trail sideways and the
in-track error slides it along itself, which changes where it starts and ends.

    satlint-consistency OLD.tle NEW.tle [--output rows.csv]
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from satlint.elements import ElementSet, parse_tle

AGE_BINS_DAYS = (0.5, 1.0, 2.0, 4.0, 7.0, 14.0)
MAX_DIFF_KM = 1000.0  # beyond this, a manoeuvre or a re-identification, not an element error


@dataclass(frozen=True)
class Difference:
    norad_id: int
    age_days: float  # newer epoch minus older epoch
    radial_km: float
    in_track_km: float
    cross_track_km: float


def compare(older: Sequence[ElementSet], newer: Sequence[ElementSet]) -> list[Difference]:
    """Differences for every object present in both, when the newer epoch is later."""
    by_id = {es.norad_id: es for es in older}
    out: list[Difference] = []
    for new in newer:
        old = by_id.get(new.norad_id)
        if old is None:
            continue
        s_old, s_new = old.satrec, new.satrec
        age = (s_new.jdsatepoch + s_new.jdsatepochF) - (s_old.jdsatepoch + s_old.jdsatepochF)
        if age <= 0:
            continue
        e1, r_old, _ = s_old.sgp4(s_new.jdsatepoch, s_new.jdsatepochF)
        e2, r_new, v_new = s_new.sgp4(s_new.jdsatepoch, s_new.jdsatepochF)
        if e1 or e2:
            continue
        r_new, v_new, d = np.array(r_new), np.array(v_new), np.array(r_old) - np.array(r_new)
        radial = r_new / np.linalg.norm(r_new)
        cross = np.cross(r_new, v_new)
        cross /= np.linalg.norm(cross)
        in_track = np.cross(cross, radial)
        out.append(
            Difference(
                new.norad_id,
                float(age),
                float(d @ radial),
                float(d @ in_track),
                float(d @ cross),
            )
        )
    return out


def summarise(diffs: Sequence[Difference]) -> list[dict]:
    """Median and 95th percentile of each component by age bin, outliers set apart."""
    rows = []
    lower = 0.0
    for upper in AGE_BINS_DAYS:
        chosen = [d for d in diffs if lower < d.age_days <= upper]
        kept = [
            d
            for d in chosen
            if max(abs(d.radial_km), abs(d.in_track_km), abs(d.cross_track_km)) <= MAX_DIFF_KM
        ]
        row = {"age_days": f"{lower:g}-{upper:g}", "objects": len(kept)}
        row["outliers"] = len(chosen) - len(kept)
        for name in ("in_track_km", "cross_track_km", "radial_km"):
            values = np.abs([getattr(d, name) for d in kept])
            row[f"{name}_median"] = float(np.median(values)) if len(values) else None
            row[f"{name}_p95"] = float(np.percentile(values, 95)) if len(values) else None
        rows.append(row)
        lower = upper
    return rows


def to_markdown(rows: Sequence[dict]) -> str:
    def fmt(v):
        return "-" if v is None else f"{v:.2f}"

    lines = [
        "| Age (days) | Objects | Outliers | In-track median / p95 (km) "
        "| Cross-track median / p95 (km) | Radial median / p95 (km) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(
            f"| {r['age_days']} | {r['objects']} | {r['outliers']} "
            f"| {fmt(r['in_track_km_median'])} / {fmt(r['in_track_km_p95'])} "
            f"| {fmt(r['cross_track_km_median'])} / {fmt(r['cross_track_km_p95'])} "
            f"| {fmt(r['radial_km_median'])} / {fmt(r['radial_km_p95'])} |"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="satlint-consistency",
        description="Measure how far older orbital elements drift from newer ones, by age.",
    )
    parser.add_argument("older", type=Path, help="element file with the older sets")
    parser.add_argument("newer", type=Path, help="element file with the newer sets")
    parser.add_argument("--output", type=Path, help="also write one row per object (CSV)")
    args = parser.parse_args(argv)
    try:
        older = parse_tle(args.older.read_text(), source=args.older.name)
        newer = parse_tle(args.newer.read_text(), source=args.newer.name)
    except (OSError, ValueError) as exc:
        print(f"satlint-consistency: {exc}", file=sys.stderr)
        return 2
    diffs = compare(older, newer)
    if args.output:
        with args.output.open("w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["norad_id", "age_days", "radial_km", "in_track_km", "cross_track_km"])
            for d in diffs:
                writer.writerow(
                    [d.norad_id, f"{d.age_days:.4f}"]
                    + [f"{v:.4f}" for v in (d.radial_km, d.in_track_km, d.cross_track_km)]
                )
    print(f"{len(diffs)} objects compared ({len(older)} older sets, {len(newer)} newer sets)\n")
    print(to_markdown(summarise(diffs)))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
