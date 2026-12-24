"""Run satlint on a small sample of real DECam images from the NOIRLab Astro Data Archive.

For each sky position, the script asks the archive for public DECam images calibrated by
the Community Pipeline (``instcal``) whose centre is within 1 degree of it, taken in the
given date range, keeps the first ones by observation time, downloads the primary header
and the first CCD of each, runs ``satlint lint`` on that CCD with a PNG overlay and a
streak catalogue, then deletes the image. Only satlint's outputs are kept, under ``--out``.

The sample is chosen by position and date only, never by looking at the images.

    python scripts/decam_sample.py --out results --per-position 1
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

from ztf_sample import USER_AGENT, _retry, lint_one, to_markdown

ARCHIVE = "https://astroarchive.noirlab.edu"
# Fields spread over the sky reachable from Cerro Tololo (RA, Dec in degrees).
POSITIONS = [
    (150.1, 2.2),
    (53.1, -27.8),
    (180.0, -30.0),
    (240.0, -10.0),
    (330.0, -20.0),
]
DATE_START = "2025-04-01"
DATE_END = "2025-12-31"
FIELDS = ["md5sum", "archive_filename", "dateobs_center", "ra_center", "dec_center"]
CCD_HDU = 1  # the first CCD extension; HDU 0 holds the time and the telescope


def query(
    ra: float | None, dec: float | None, start: str = DATE_START, end: str = DATE_END
) -> dict:
    """The JSON body of the archive search for one position (or any position, if None)."""
    search = [
        ["instrument", "decam"],
        ["proc_type", "instcal"],
        ["prod_type", "image"],
        ["obs_type", "object"],
        ["caldat", start, end],
    ]
    if ra is not None and dec is not None:
        search += [["ra_center", ra - 1.0, ra + 1.0], ["dec_center", dec - 1.0, dec + 1.0]]
    # Public only: nothing still under its proprietary period.
    search.append(["release_date", "2000-01-01", time.strftime("%Y-%m-%d")])
    return {"outfields": FIELDS, "search": search}


def search(
    ra: float | None, dec: float | None, start: str = DATE_START, end: str = DATE_END
) -> list[dict]:
    request = urllib.request.Request(
        f"{ARCHIVE}/api/adv_search/find/?rectype=file&limit=200",
        data=json.dumps(query(ra, dec, start, end)).encode(),
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        rows = json.load(response)
    # The first element describes the result (version, count); the rows follow.
    rows = [r for r in rows if isinstance(r, dict) and "md5sum" in r]
    # One file per exposure: the archive keeps several processings of the same exposure
    # (v1, rm, ...); the first by file name is kept.
    first: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: (r["dateobs_center"], r["archive_filename"])):
        first.setdefault(r["dateobs_center"], r)
    return list(first.values())


def image_url(row: dict) -> str:
    return f"{ARCHIVE}/api/retrieve/{row['md5sum']}/?hdus=0,{CCD_HDU}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--per-position", type=int, default=1)
    parser.add_argument("--start", default=DATE_START, help="first night (YYYY-MM-DD)")
    parser.add_argument("--end", default=DATE_END, help="last night (YYYY-MM-DD)")
    parser.add_argument(
        "--list",
        action="store_true",
        help="only list the images the sample would take, without downloading them",
    )
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    summary = []
    for ra, dec in POSITIONS:
        try:
            found = _retry(lambda ra=ra, dec=dec: search(ra, dec, args.start, args.end))
            rows = found[: args.per_position]
        except (OSError, ValueError) as exc:
            summary.append({"position": f"{ra},{dec}", "error": f"search: {exc}"})
            continue
        for row in rows:
            name = Path(row["archive_filename"]).name.removesuffix(".fits.fz")
            if args.list:
                print(f"{ra},{dec}\t{name}\t{row['md5sum']}\t{row['dateobs_center']}", flush=True)
                continue
            name = f"{name}_hdu{CCD_HDU}"
            fits_path = args.out / f"{name}.fits"
            entry = {"position": f"{ra},{dec}", "image": name, "obsdate": row["dateobs_center"]}
            try:
                t0 = time.time()
                request = urllib.request.Request(image_url(row), headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=600) as response:
                    fits_path.write_bytes(response.read())
                entry["download_s"] = round(time.time() - t0, 1)
                entry.update(lint_one(fits_path, name, args.out, hdu=CCD_HDU))
            except OSError as exc:
                entry["error"] = str(exc)
            finally:
                fits_path.unlink(missing_ok=True)  # the images are never kept
            summary.append(entry)
            print(json.dumps(entry), flush=True)
    if args.list:
        return 0 if not summary else 1  # summary holds only search errors here
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(to_markdown(summary))
    return 0 if any("error" not in e for e in summary) else 1


if __name__ == "__main__":
    sys.exit(main())
