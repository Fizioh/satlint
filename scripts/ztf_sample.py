"""Run satlint on a small sample of real ZTF science images from IRSA.

For each sky position, the script asks the IRSA image search for ZTF science images taken
in the given date range, keeps the first ones (sorted by observation time, quality flags
clear), downloads each image, runs ``satlint lint`` on it with a PNG overlay and a streak
catalogue, then deletes the image. Only satlint's outputs are kept, under ``--out``.

The sample is chosen by position and date only, never by looking at the images.

    python scripts/ztf_sample.py --out results --per-position 1
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

SEARCH = "https://irsa.ipac.caltech.edu/ibe/search/ztf/products/sci"
DATA = "https://irsa.ipac.caltech.edu/ibe/data/ztf/products/sci"
USER_AGENT = "satlint-archive-sample (+https://github.com/Fizioh/satlint)"

# Fields spread over the sky reachable from Palomar (RA, Dec in degrees).
POSITIONS = [
    (10.68, 41.27),
    (83.8, -5.4),
    (150.1, 2.2),
    (180.0, 30.0),
    (240.0, 10.0),
    (330.0, 10.0),
]
JD_START = 2460676.5  # 2025-01-01
JD_END = 2460690.5  # 2025-01-15
PALOMAR = "33.3563,-116.8650,1712"


def search(ra: float, dec: float) -> list[dict]:
    where = f"obsjd>{JD_START} AND obsjd<{JD_END} AND infobits=0"
    query = urllib.parse.urlencode({"POS": f"{ra},{dec}", "ct": "csv", "WHERE": where})
    with _open(f"{SEARCH}?{query}") as response:
        rows = list(csv.DictReader(io.TextIOWrapper(response, encoding="utf-8")))
    return sorted(rows, key=lambda r: float(r["obsjd"]))


def image_url(row: dict) -> str:
    ffd = row["filefracday"]
    name = (
        f"ztf_{ffd}_{int(row['field']):06d}_{row['filtercode']}_c{int(row['ccdid']):02d}"
        f"_{row['imgtypecode']}_q{row['qid']}_sciimg.fits"
    )
    return f"{DATA}/{ffd[:4]}/{ffd[4:8]}/{ffd[8:]}/{name}"


def _open(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=300)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--per-position", type=int, default=1)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    summary = []
    for ra, dec in POSITIONS:
        try:
            rows = search(ra, dec)[: args.per_position]
        except OSError as exc:
            summary.append({"position": f"{ra},{dec}", "error": f"search: {exc}"})
            continue
        for row in rows:
            url = image_url(row)
            name = url.rsplit("/", 1)[1].removesuffix(".fits")
            fits_path = args.out / f"{name}.fits"
            entry = {"position": f"{ra},{dec}", "image": name, "obsdate": row["obsdate"]}
            try:
                t0 = time.time()
                with _open(url) as response, fits_path.open("wb") as fh:
                    fh.write(response.read())
                entry["download_s"] = round(time.time() - t0, 1)
                from astropy.io import fits

                # The header is kept (small, no pixels) to check how satlint reads it.
                (args.out / f"{name}.header.txt").write_text(
                    fits.getheader(fits_path).tostring(sep="\n")
                )
                t0 = time.time()
                run = subprocess.run(
                    [
                        "satlint",
                        "lint",
                        str(fits_path),
                        "--site",
                        PALOMAR,
                        "--json",
                        "--catalog",
                        str(args.out / f"{name}.vot"),
                    ],
                    capture_output=True,
                    text=True,
                )
                entry["lint_s"] = round(time.time() - t0, 1)
                if run.returncode != 0:
                    entry["error"] = run.stderr.strip()[-500:]
                else:
                    report = json.loads(run.stdout)
                    (args.out / f"{name}.json").write_text(run.stdout)
                    streaks = report["streaks"]
                    entry.update(
                        objects_checked=report["objects_checked"],
                        predicted=len(report["tracks"]),
                        predicted_sunlit=sum(t["sunlit"] for t in report["tracks"]),
                        detected=len(streaks),
                        matched=sum(s["status"] == "matched" for s in streaks),
                        unmatched=sum(s["status"] == "unmatched" for s in streaks),
                    )
                    subprocess.run(
                        [
                            "satlint",
                            "predict",
                            str(fits_path),
                            "--site",
                            PALOMAR,
                            "--png",
                            str(args.out / f"{name}.png"),
                        ],
                        capture_output=True,
                    )
            except OSError as exc:
                entry["error"] = str(exc)
            finally:
                fits_path.unlink(missing_ok=True)  # the images are never kept
            summary.append(entry)
            print(json.dumps(entry), flush=True)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(to_markdown(summary))
    return 0


def to_markdown(summary: list[dict]) -> str:
    lines = [
        "| Image | Date (UTC) | Predicted (sunlit) | Detected | Matched | Unmatched | Note |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for e in summary:
        lines.append(
            f"| {e.get('image', e['position'])} | {e.get('obsdate', '')} "
            f"| {e.get('predicted', '')} ({e.get('predicted_sunlit', '')}) "
            f"| {e.get('detected', '')} | {e.get('matched', '')} | {e.get('unmatched', '')} "
            f"| {e.get('error', '')[:120]} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
