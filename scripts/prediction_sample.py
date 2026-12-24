"""The images and reference trails of the prediction protocol (docs/validation/).

Three steps, each written to files so that the next one can be checked and rerun:

1. ``list``: choose the images by a query on date and pointing only, and write them to a
   TSV file. This list goes in the report before anything is run on the images.
       python scripts/prediction_sample.py list --archive ztf --out ztf-images.tsv
       python scripts/prediction_sample.py list --archive decam --out decam-images.tsv
2. ``run``: for every image of a list (or one part of it), download it, run ``satlint lint``,
   keep its JSON report, delete the image, and write a cutout of every *candidate*: a
   detected streak with exactly one sunlit prediction within 200 px across it, in the same
   direction (2 degrees), the gate of the protocol.
       python scripts/prediction_sample.py run ztf-images.tsv --out results --part 1/10
3. Candidates are then checked by eye on their cutouts, and the answer (yes or no) is
   written in the ``by_eye`` column of ``candidates.tsv``.
4. ``measure``: the tables of the report, from the candidates kept by eye.
5. ``compare``: the check against SatChecker's field-of-view service, on the same reports.
       python scripts/prediction_sample.py compare results
       python scripts/prediction_sample.py measure results/candidates.tsv --reports results
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import decam_sample
import ztf_sample
from ztf_sample import USER_AGENT, _retry, lint_one

# ZTF: 20 pointings spread in right ascension, at two declinations, and 10 dates spread
# over 2025: for each pointing and date, the first science image of the 14 days that
# follow (quality flags clear). At most 200 images.
ZTF_POSITIONS = [(18.0 * k, 10.0 if k % 2 == 0 else 40.0) for k in range(20)]
ZTF_DATES_JD = [2460690.5 + 36.5 * i for i in range(10)]  # from 2025-01-15
# DECam: one night a week in 2025 (50 nights from 2025-01-06), whatever the pointing: the
# first public instcal exposure of each night. DECam points at survey fields, so a grid of
# pointings finds almost nothing (tried on 2026-12-24: 0 images for 10 pointings x 5 dates).
DECAM_NIGHTS = [(date(2025, 1, 6) + timedelta(days=7 * i)).isoformat() for i in range(50)]
WINDOW_DAYS = 14

GATE_ACROSS_PX = 200.0  # protocol 1.0
GATE_ACROSS_ARCSEC = 200.0  # protocol 1.1: the same gate on the sky, whatever the camera
PROTOCOLS = ("1.0", "1.1")
GATE_ANGLE_DEG = 2.0
FIELDS = ["archive", "ra", "dec", "window_start", "image", "url", "obsdate"]
CANDIDATE_FIELDS = [
    "image",
    "candidate",
    "norad_id",
    "name",
    "cutout",
    "archive",
    "scale_arcsec",
    "by_eye",
]
AGE_BINS_DAYS = [(0, 1), (1, 2), (2, 4), (4, 7), (7, 14)]


def _jd_to_date(jd: float) -> str:
    from astropy.time import Time

    return Time(jd, format="jd").strftime("%Y-%m-%d")


def list_ztf() -> list[dict]:
    from concurrent.futures import ThreadPoolExecutor

    cells = [(ra, dec, start) for ra, dec in ZTF_POSITIONS for start in ZTF_DATES_JD]

    def first(cell):
        ra, dec, start = cell
        found = _retry(lambda: ztf_sample.search(ra, dec, start, start + WINDOW_DAYS))
        if not found:
            return None
        url = ztf_sample.image_url(found[0])
        print(url.rsplit("/", 1)[1], flush=True)
        return {
            "archive": "ztf",
            "ra": ra,
            "dec": dec,
            "window_start": _jd_to_date(start),
            "image": url.rsplit("/", 1)[1].removesuffix("_sciimg.fits"),
            "url": url,
            "obsdate": found[0]["obsdate"],
        }

    # The archive answers slowly; the queries run side by side, the list keeps their order.
    with ThreadPoolExecutor(max_workers=8) as pool:
        return [r for r in pool.map(first, cells) if r is not None]


def list_decam() -> list[dict]:
    from concurrent.futures import ThreadPoolExecutor

    def first(night):
        found = _retry(lambda: decam_sample.search(None, None, night, night))
        if not found:
            return None
        row = found[0]
        name = Path(row["archive_filename"]).name.removesuffix(".fits.fz")
        print(name, flush=True)
        return {
            "archive": "decam",
            "ra": row["ra_center"],
            "dec": row["dec_center"],
            "window_start": night,
            "image": name,
            "url": decam_sample.image_url(row),
            "obsdate": row["dateobs_center"],
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        return [r for r in pool.map(first, DECAM_NIGHTS) if r is not None]


def gate_px(protocol: str, scale_arcsec: float) -> float:
    """The largest distance across a track for a candidate, in pixels of the image."""
    return GATE_ACROSS_PX if protocol == "1.0" else GATE_ACROSS_ARCSEC / scale_arcsec


def candidates(report: dict, across_px: float = GATE_ACROSS_PX) -> list[dict]:
    """The detected streaks with exactly one sunlit prediction near them (the gate)."""
    out = []
    tracks = [t for t in report["tracks"] if t["sunlit"]]
    for s in report["streaks"]:
        near = [t for t in tracks if _near(s, t, across_px)]
        if len(near) == 1:
            out.append({"streak": s, "track": near[0]})
    return out


def _near(s: dict, t: dict, across_px: float = GATE_ACROSS_PX) -> bool:
    first, last = t["segments"][0], t["segments"][-1]
    tx0, ty0, tx1, ty1 = first["x0"], first["y0"], last["x1"], last["y1"]
    length = math.hypot(tx1 - tx0, ty1 - ty0)
    if length == 0:
        return False
    ux, uy = (tx1 - tx0) / length, (ty1 - ty0) / length
    a_s = math.degrees(math.atan2(s["y1"] - s["y0"], s["x1"] - s["x0"])) % 180.0
    a_t = math.degrees(math.atan2(uy, ux)) % 180.0
    d = abs(a_s - a_t)
    if min(d, 180.0 - d) > GATE_ANGLE_DEG:
        return False
    return all(
        abs((x - tx0) * uy - (y - ty0) * ux) <= across_px
        for x, y in ((s["x0"], s["y0"]), (s["x1"], s["y1"]))
    )


def pixel_scale_arcsec(fits_path: Path, hdu: int) -> float:
    from astropy.io import fits
    from astropy.wcs import WCS
    from astropy.wcs.utils import proj_plane_pixel_scales

    with fits.open(fits_path) as hdul:
        wcs = WCS(hdul[hdu].header).celestial
    return float(proj_plane_pixel_scales(wcs).mean() * 3600.0)


def offsets(report: dict, cand: dict) -> dict:
    """The offsets of one reference trail from its predicted track (prediction protocol).

    Cross-track: signed distance from the predicted line to the middle of the detected
    streak. Along-track: mean shift of the detected ends along the track, only when the
    predicted track starts and ends inside the image (otherwise the image edge, not the
    satellite, sets where the trail stops), in seconds of time with the apparent speed.
    """
    s, t = cand["streak"], cand["track"]
    first, last = t["segments"][0], t["segments"][-1]
    tx0, ty0, tx1, ty1 = first["x0"], first["y0"], last["x1"], last["y1"]
    length = math.hypot(tx1 - tx0, ty1 - ty0)
    ux, uy = (tx1 - tx0) / length, (ty1 - ty0) / length
    mx, my = (s["x0"] + s["x1"]) / 2, (s["y0"] + s["y1"]) / 2
    cross = (mx - tx0) * uy - (my - ty0) * ux
    # The farthest end, for the corridor: a trail is inside only if both its ends are.
    cross_max = max(
        abs((x - tx0) * uy - (y - ty0) * ux) for x, y in ((s["x0"], s["y0"]), (s["x1"], s["y1"]))
    )
    along_s = None
    exposure = report["exposure"]
    # "enters" and "leaves" are the times the track comes into and out of the image: it
    # starts and ends inside the image when they are the start and end of the exposure.
    if t["enters"] == exposure["start"] and t["leaves"] == exposure["end"]:
        # The detected ends, ordered along the track direction, against the predicted ones.
        ends = sorted(
            ((x - tx0) * ux + (y - ty0) * uy) for x, y in ((s["x0"], s["y0"]), (s["x1"], s["y1"]))
        )
        shift = (ends[0] - 0.0 + ends[1] - length) / 2
        along_s = shift / (length / exposure["exptime_s"])
    return {
        "cross_px": cross,
        "cross_max_px": cross_max,
        "along_s": along_s,
        "age_days": t["elements"]["age_days"],
    }


def measure(candidate_files: list[Path], reports_dirs: list[Path], protocol: str = "1.0") -> str:
    """The tables of the report, from the candidates kept by eye."""
    import numpy as np

    rows = []
    for path in candidate_files:
        for c in csv.DictReader(path.open(), delimiter="\t"):
            if c["by_eye"].strip().lower() not in ("yes", "y", "oui", "o"):
                continue
            report = next(
                json.loads((d / f"{c['image']}.json").read_text())
                for d in reports_dirs
                if (d / f"{c['image']}.json").exists()
            )
            across = gate_px(protocol, float(c["scale_arcsec"]))
            cand = candidates(report, across)[int(c["candidate"])]
            o = offsets(report, cand)
            scale = float(c["scale_arcsec"])
            rows.append(
                {
                    **c,
                    **o,
                    "cross_arcsec": o["cross_px"] * scale,
                    "cross_max_arcsec": o["cross_max_px"] * scale,
                }
            )
    lines = []
    for archive in sorted({r["archive"] for r in rows}):
        sel = [r for r in rows if r["archive"] == archive]
        lines += [
            f"### {archive} ({len(sel)} reference trails)",
            "",
            "| Element age (days) | Trails | Cross-track median / 95th pct / max (arcsec) "
            "| Along-track trails | Along-track median / 95th pct / max (s) |",
            "| --- | --- | --- | --- | --- |",
        ]
        for lo, hi in [(0, 14), *AGE_BINS_DAYS]:
            b = [r for r in sel if lo <= abs(r["age_days"]) < hi]
            cross = np.abs([r["cross_arcsec"] for r in b])
            along = np.abs([r["along_s"] for r in b if r["along_s"] is not None])
            label = "all" if (lo, hi) == (0, 14) else f"{lo}-{hi}"
            lines.append(
                f"| {label} | {len(b)} | {_stats(cross)} | {len(along)} | {_stats(along)} |"
            )
        lines.append("")
    lines += _corridor(rows)
    return "\n".join(lines)


def _stats(values) -> str:
    import numpy as np

    if len(values) == 0:
        return "-"
    return " / ".join(
        f"{v:.1f}" for v in (np.median(values), np.percentile(values, 95), np.max(values))
    )


def _corridor(rows: list[dict]) -> list[str]:
    """Corridor widths from half of the images (seed 0), coverage on the other half."""
    import numpy as np

    images = sorted({r["image"] for r in rows})
    rng = np.random.default_rng(0)
    half = set(rng.permutation(images)[: len(images) // 2])
    fit = [r for r in rows if r["image"] in half]
    test = [r for r in rows if r["image"] not in half]
    lines = [
        "### Corridor (widths from one half of the images, coverage on the other)",
        "",
        "| Element age (days) | Width: 95th pct of cross-track (arcsec) | Held-out trails "
        "| Entirely inside |",
        "| --- | --- | --- | --- |",
    ]
    inside_all = total = 0
    for lo, hi in AGE_BINS_DAYS:
        f = np.abs([r["cross_arcsec"] for r in fit if lo <= abs(r["age_days"]) < hi])
        t = [r for r in test if lo <= abs(r["age_days"]) < hi]
        if len(f) == 0:
            lines.append(f"| {lo}-{hi} | - | {len(t)} | - |")
            continue
        width = float(np.percentile(f, 95))
        inside = sum(r["cross_max_arcsec"] <= width for r in t)
        inside_all += inside
        total += len(t)
        lines.append(f"| {lo}-{hi} | {width:.1f} | {len(t)} | {inside} |")
    share = f"{inside_all / total:.2f}" if total else "-"
    lines += ["", f"Coverage on the held-out half: {inside_all} / {total} ({share})."]
    return lines


SATCHECKER_FOV = "https://satchecker.cps.iau.org/fov/satellite-passes/"


def satchecker_objects(report: dict, header_text: str, fetch=None) -> set[int]:
    """The NORAD ids that SatChecker's field-of-view service puts inside the image during
    the exposure, seen from the same site, from the same start time and for as long."""
    import numpy as np
    from astropy.io import fits
    from astropy.time import Time
    from astropy.wcs import WCS

    wcs = WCS(fits.Header.fromstring(header_text, sep="\n")).celestial
    ny, nx = report["shape"]
    cra, cdec = (float(v) for v in wcs.pixel_to_world_values((nx - 1) / 2, (ny - 1) / 2))
    cx, cy = wcs.pixel_to_world_values(np.array([-0.5, nx - 0.5]), np.array([-0.5, ny - 0.5]))
    radius = max(_sep_deg(cra, cdec, float(x), float(y)) for x, y in zip(cx, cy, strict=True))
    # SatChecker samples each object once a second and keeps the samples inside the
    # circle: a satellite in low orbit can cross a small image between two samples, so the
    # circle is widened by what it moves in a second, and the samples are joined below.
    radius += FAST_MARGIN_DEG
    site, exposure = report["site"], report["exposure"]
    base = {
        "latitude": site["lat_deg"],
        "longitude": site["lon_deg"],
        "elevation": site["height_m"],
        "ra": cra,
        "dec": cdec,
        "fov_radius": radius,
        "group_by": "satellite",
        "async": "False",
    }
    start = Time(exposure["start"], scale="utc").jd
    # SatChecker returns at most 1000 positions per request: the exposure is asked for in
    # windows, each split again while its answer reaches that cap.
    positions: dict[int, list[dict]] = {}
    windows = [
        (t, min(SATCHECKER_WINDOW_S, exposure["exptime_s"] - t))
        for t in np.arange(0.0, exposure["exptime_s"], SATCHECKER_WINDOW_S)
    ]
    while windows:
        t0, length = windows.pop(0)
        params = {**base, "start_time_jd": start + t0 / 86400.0, "duration": length}
        answer = (fetch or _fetch_json)(SATCHECKER_FOV, params)
        data = answer.get("data", {})
        if data.get("total_position_results", 0) >= SATCHECKER_CAP and length > 2:
            windows[:0] = [(t0, length / 2), (t0 + length / 2, length / 2)]
            continue
        for sat in data.get("satellites", {}).values():
            positions.setdefault(int(sat["norad_id"]), []).extend(sat["positions"])
    answer = {
        "data": {"satellites": {n: {"norad_id": n, "positions": p} for n, p in positions.items()}}
    }
    inside = set()
    for sat in answer.get("data", {}).get("satellites", {}).values():
        ra = np.array([p["ra"] for p in sat["positions"]], dtype=float)
        dec = np.array([p["dec"] for p in sat["positions"]], dtype=float)
        order = np.argsort([p["julian_date"] for p in sat["positions"]])
        x, y = wcs.world_to_pixel_values(ra[order], dec[order])
        box = (-0.5, nx - 0.5, -0.5, ny - 0.5)
        if np.any((x >= box[0]) & (x <= box[1]) & (y >= box[2]) & (y <= box[3])) or any(
            _crosses(x[i], y[i], x[i + 1], y[i + 1], *box) for i in range(len(x) - 1)
        ):
            inside.add(int(sat["norad_id"]))
    return inside


SATCHECKER_CAP = 1000  # positions per answer, as SatChecker documents
SATCHECKER_WINDOW_S = 60.0
FAST_MARGIN_DEG = 2.0  # more than a satellite in low orbit moves in a second, seen from the ground


def _crosses(x0, y0, x1, y1, xmin, xmax, ymin, ymax) -> bool:
    """Whether the segment from (x0, y0) to (x1, y1) meets the rectangle (Liang-Barsky)."""
    t0, t1 = 0.0, 1.0
    dx, dy = x1 - x0, y1 - y0
    for p, q in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if p == 0:
            if q < 0:
                return False
            continue
        r = q / p
        if p < 0:
            t0 = max(t0, r)
        else:
            t1 = min(t1, r)
        if t0 > t1:
            return False
    return True


def _sep_deg(ra1, dec1, ra2, dec2) -> float:
    r1, d1, r2, d2 = (math.radians(v) for v in (ra1, dec1, ra2, dec2))
    h = math.sin((d2 - d1) / 2) ** 2 + math.cos(d1) * math.cos(d2) * math.sin((r2 - r1) / 2) ** 2
    return math.degrees(2 * math.asin(math.sqrt(min(1.0, h))))


def _fetch_json(url: str, params: dict) -> dict:
    import urllib.parse

    request = urllib.request.Request(
        f"{url}?{urllib.parse.urlencode(params)}", headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.load(response)


def compare(reports_dirs: list[Path], fetch=None) -> str:
    """The check of the protocol: objects predicted by satlint, by SatChecker, by both."""
    both = only_satlint = only_satchecker = images = 0
    for d in reports_dirs:
        for path in sorted(d.glob("*.json")):
            if path.name == "summary.json":
                continue
            report = json.loads(path.read_text())
            header = path.with_suffix(".header.txt")
            if not header.exists():
                continue
            mine = {t["norad_id"] for t in report["tracks"]}
            theirs = _retry(lambda r=report, h=header: satchecker_objects(r, h.read_text(), fetch))
            images += 1
            both += len(mine & theirs)
            only_satlint += len(mine - theirs)
            only_satchecker += len(theirs - mine)
    total = both + only_satlint + only_satchecker
    share = f"{both / total:.3f}" if total else "-"
    return "\n".join(
        [
            f"Images compared: {images}",
            "",
            "| Objects predicted by | Count |",
            "| --- | --- |",
            f"| both | {both} |",
            f"| satlint only | {only_satlint} |",
            f"| SatChecker only | {only_satchecker} |",
            "",
            f"Share predicted by both: {share} (expected at least 0.98).",
        ]
    )


def cutout(fits_path: Path, hdu: int, cand: dict, out: Path) -> None:
    """A PNG of the streak with the predicted track drawn beside it (offset 30 px, so that
    the trail itself stays visible), for the check by eye."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from astropy.io import fits

    data = np.asarray(fits.getdata(fits_path, ext=hdu), dtype=float)
    s, t = cand["streak"], cand["track"]
    xs = [s["x0"], s["x1"]] + [v for g in t["segments"] for v in (g["x0"], g["x1"])]
    ys = [s["y0"], s["y1"]] + [v for g in t["segments"] for v in (g["y0"], g["y1"])]
    pad = 80
    h, w = data.shape
    x0, x1 = int(max(min(xs) - pad, 0)), int(min(max(xs) + pad, w))
    y0, y1 = int(max(min(ys) - pad, 0)), int(min(max(ys) + pad, h))
    crop = data[y0:y1, x0:x1]
    finite = crop[np.isfinite(crop)]
    med = np.median(finite)
    std = 1.4826 * np.median(np.abs(finite - med)) or 1.0
    fig, ax = plt.subplots(figsize=(7, 7 * (y1 - y0) / max(x1 - x0, 1) + 0.6))
    ax.imshow(
        crop,
        origin="lower",
        cmap="gray",
        vmin=med - std,
        vmax=med + 6 * std,
        extent=(x0, x1, y0, y1),
    )
    for g in t["segments"]:
        dx, dy = g["x1"] - g["x0"], g["y1"] - g["y0"]
        n = math.hypot(dx, dy) or 1.0
        ox, oy = -dy / n * 30, dx / n * 30
        ax.plot([g["x0"] + ox, g["x1"] + ox], [g["y0"] + oy, g["y1"] + oy], color="orange", lw=1)
    ax.set_title(
        f"{t['name']} ({t['norad_id']}) — orange: prediction, 30 px to the side", fontsize=9
    )
    ax.set_xticks([]), ax.set_yticks([])
    fig.tight_layout()
    fig.savefig(out, dpi=90)
    plt.close(fig)


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=900) as response:
        return response.read()


def run(images: Path, out: Path, part: str, protocol: str = "1.0") -> int:
    k, n = (int(v) for v in part.split("/"))
    rows = list(csv.DictReader(images.open(), delimiter="\t"))
    rows = rows[k - 1 :: n]  # one image in n, so every part spreads over dates and sky
    out.mkdir(parents=True, exist_ok=True)
    found = []
    summary = []
    for row in rows:
        name = row["image"]
        hdu = 1 if row["archive"] == "decam" else 0
        fits_path = out / f"{name}.fits"
        entry = {"image": name}
        try:
            fits_path.write_bytes(_retry(lambda row=row: _download(row["url"])))
            entry.update(lint_one(fits_path, name, out, hdu=hdu if hdu else None))
            if "error" not in entry:
                report = json.loads((out / f"{name}.json").read_text())
                scale = pixel_scale_arcsec(fits_path, hdu)
                for i, cand in enumerate(candidates(report, gate_px(protocol, scale))):
                    png = out / f"{name}_candidate{i}.png"
                    cutout(fits_path, hdu, cand, png)
                    t = cand["track"]
                    found.append(
                        {
                            "image": name,
                            "candidate": i,
                            "norad_id": t["norad_id"],
                            "name": t["name"],
                            "cutout": png.name,
                            "archive": row["archive"],
                            "scale_arcsec": round(scale, 4),
                            "by_eye": "",
                        }
                    )
        except OSError as exc:
            entry["error"] = str(exc)
        finally:
            fits_path.unlink(missing_ok=True)  # the images are never kept
        summary.append(entry)
        print(json.dumps(entry), flush=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    with (out / "candidates.tsv").open("w", newline="") as fh:
        writer = csv.DictWriter(fh, CANDIDATE_FIELDS, delimiter="\t")
        writer.writeheader()
        writer.writerows(found)
    print(f"{len(rows)} images, {len(found)} candidates")
    return 0 if any("error" not in e for e in summary) else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list")
    p.add_argument("--archive", choices=["ztf", "decam"], required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("run")
    p.add_argument("images", type=Path)
    p.add_argument("--out", type=Path, default=Path("results"))
    p.add_argument("--part", default="1/1", help="k/n: run one image in n, starting at the k-th")
    p.add_argument("--protocol", choices=PROTOCOLS, default="1.0", help="version of the gate")
    p = sub.add_parser("measure")
    p.add_argument("candidates", type=Path, nargs="+", help="candidates.tsv files, by_eye filled")
    p.add_argument(
        "--reports", type=Path, nargs="+", required=True, help="folders of the JSON reports"
    )
    p.add_argument("--protocol", choices=PROTOCOLS, default="1.0", help="version of the gate")
    p = sub.add_parser("compare")
    p.add_argument("reports", type=Path, nargs="+", help="folders of the JSON reports of run")
    args = parser.parse_args(argv)
    if args.command == "compare":
        print(compare(args.reports))
        return 0
    if args.command == "measure":
        print(measure(args.candidates, args.reports, args.protocol))
        return 0
    if args.command == "list":
        rows = list_ztf() if args.archive == "ztf" else list_decam()
        with args.out.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, FIELDS, delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)
        print(f"{len(rows)} images listed on {time.strftime('%Y-%m-%d')}")
        return 0
    return run(args.images, args.out, args.part, args.protocol)


if __name__ == "__main__":
    sys.exit(main())
