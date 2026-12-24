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
   written in the ``by_eye`` column of ``candidates.tsv``. Measuring the offsets comes after.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import urllib.request
from pathlib import Path

import decam_sample
import ztf_sample
from ztf_sample import USER_AGENT, _retry, lint_one

# ZTF: 20 pointings spread in right ascension, at two declinations, and 10 dates spread
# over 2025: for each pointing and date, the first science image of the 14 days that
# follow (quality flags clear). At most 200 images.
ZTF_POSITIONS = [(18.0 * k, 10.0 if k % 2 == 0 else 40.0) for k in range(20)]
ZTF_DATES_JD = [2460690.5 + 36.5 * i for i in range(10)]  # from 2025-01-15
# DECam: 10 pointings and 5 dates, the first public instcal exposure of the 14 days that
# follow. At most 50 images.
DECAM_POSITIONS = [(36.0 * k, -10.0 if k % 2 == 0 else -40.0) for k in range(10)]
DECAM_DATES = ["2025-02-01", "2025-04-15", "2025-06-27", "2025-09-08", "2025-11-20"]
WINDOW_DAYS = 14

GATE_ACROSS_PX = 200.0
GATE_ANGLE_DEG = 2.0
FIELDS = ["archive", "ra", "dec", "window_start", "image", "url", "obsdate"]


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
    from datetime import date, timedelta

    rows = []
    for ra, dec in DECAM_POSITIONS:
        for start in DECAM_DATES:
            end = (date.fromisoformat(start) + timedelta(days=WINDOW_DAYS)).isoformat()
            found = _retry(
                lambda ra=ra, dec=dec, start=start, end=end: decam_sample.search(
                    ra, dec, start, end
                )
            )
            if not found:
                continue
            row = found[0]
            rows.append(
                {
                    "archive": "decam",
                    "ra": ra,
                    "dec": dec,
                    "window_start": start,
                    "image": Path(row["archive_filename"]).name.removesuffix(".fits.fz"),
                    "url": decam_sample.image_url(row),
                    "obsdate": row["dateobs_center"],
                }
            )
            print(rows[-1]["image"], flush=True)
    return rows


def candidates(report: dict) -> list[dict]:
    """The detected streaks with exactly one sunlit prediction near them (the gate)."""
    out = []
    tracks = [t for t in report["tracks"] if t["sunlit"]]
    for s in report["streaks"]:
        near = [t for t in tracks if _near(s, t)]
        if len(near) == 1:
            out.append({"streak": s, "track": near[0]})
    return out


def _near(s: dict, t: dict) -> bool:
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
        abs((x - tx0) * uy - (y - ty0) * ux) <= GATE_ACROSS_PX
        for x, y in ((s["x0"], s["y0"]), (s["x1"], s["y1"]))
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


def run(images: Path, out: Path, part: str) -> int:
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
            request = urllib.request.Request(row["url"], headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=900) as response:
                fits_path.write_bytes(response.read())
            entry.update(lint_one(fits_path, name, out, hdu=hdu if hdu else None))
            if "error" not in entry:
                report = json.loads((out / f"{name}.json").read_text())
                for i, cand in enumerate(candidates(report)):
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
        writer = csv.DictWriter(
            fh, ["image", "candidate", "norad_id", "name", "cutout", "by_eye"], delimiter="\t"
        )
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
    args = parser.parse_args(argv)
    if args.command == "list":
        rows = list_ztf() if args.archive == "ztf" else list_decam()
        with args.out.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, FIELDS, delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)
        print(f"{len(rows)} images listed on {time.strftime('%Y-%m-%d')}")
        return 0
    return run(args.images, args.out, args.part)


if __name__ == "__main__":
    sys.exit(main())
