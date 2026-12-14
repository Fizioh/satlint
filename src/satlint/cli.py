"""Command line interface: ``satlint <command>``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from satlint import __version__

EXIT_INPUT_ERROR = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="satlint",
        description="Predict, detect and catalog satellite contamination in astronomical images.",
    )
    parser.add_argument("--version", action="version", version=f"satlint {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    predict = commands.add_parser(
        "predict",
        help="list the satellites expected to cross an image, with their tracks in pixels",
        description=(
            "List the satellites expected to cross a FITS image during the exposure, with "
            "their tracks in pixels, the source and age of the orbital elements used, and "
            "whether each one was sunlit."
        ),
    )
    predict.add_argument("image", type=Path, help="FITS image with a celestial WCS")
    predict.add_argument("--hdu", type=int, help="HDU to use (default: first image with a WCS)")
    predict.add_argument(
        "--site",
        metavar="LAT,LON,HEIGHT",
        help="observatory latitude and longitude (degrees, east positive) and height (m), "
        "when the image does not record it",
    )
    predict.add_argument(
        "--elements",
        type=Path,
        metavar="FILE",
        help="two- or three-line element file to use instead of downloading elements",
    )
    predict.add_argument(
        "--step", type=float, default=1.0, help="sampling step in seconds (default: 1)"
    )
    predict.add_argument("--json", action="store_true", help="print JSON instead of a table")
    predict.add_argument(
        "--png",
        type=Path,
        metavar="FILE",
        help='also draw the image with the predicted tracks (needs "satlint[plot]")',
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "predict":
        return _predict(args)
    return 0  # pragma: no cover


def _predict(args: argparse.Namespace) -> int:
    from satlint.elements import ElementsError, parse_tle
    from satlint.fits import FitsMetadataError, read_exposure
    from satlint.predict import predict
    from satlint.sources import SourceError, elements_for

    try:
        site = _parse_site(args.site) if args.site else None
        exposure = read_exposure(args.image, hdu=args.hdu, site=site)
        if args.elements:
            elements = parse_tle(args.elements.read_text(), source=f"file:{args.elements.name}")
        else:
            elements = elements_for(exposure.mid)
        tracks = predict(exposure, elements, step_s=args.step)
        if args.png:
            from satlint.plot import plot_tracks

            plot_tracks(exposure, tracks, args.png)
    except (FitsMetadataError, ElementsError, SourceError, OSError, ValueError, ImportError) as exc:
        print(f"satlint predict: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    if args.json:
        json.dump(_report(exposure, len(elements), tracks), sys.stdout, indent=2)
        print()
    else:
        _print_table(exposure, len(elements), tracks)
    return 0


def _parse_site(value: str):
    from satlint.fits import Site

    try:
        lat, lon, height = (float(v) for v in value.split(","))
    except ValueError as exc:
        raise ValueError(f"--site expects LAT,LON,HEIGHT, got {value!r}") from exc
    if not (-90 <= lat <= 90 and -180 <= lon <= 360):
        raise ValueError(f"--site out of range: {value!r}")
    return Site("command line", lat, lon, height)


def _report(exposure, n_elements: int, tracks) -> dict:
    return {
        "satlint_version": __version__,
        "image": exposure.path,
        "hdu": exposure.hdu,
        "shape": list(exposure.shape),
        "exposure": {
            "start": exposure.start.isot,
            "end": exposure.end.isot,
            "exptime_s": exposure.exptime_s,
        },
        "site": {
            "name": exposure.site.name,
            "lat_deg": exposure.site.lat_deg,
            "lon_deg": exposure.site.lon_deg,
            "height_m": exposure.site.height_m,
        },
        "objects_checked": n_elements,
        "tracks": [
            {
                "norad_id": t.norad_id,
                "name": t.name,
                "sunlit": t.sunlit,
                "enters": t.enters.isot,
                "leaves": t.leaves.isot,
                "length_px": round(t.length_px, 1),
                "elements": {
                    "source": t.source,
                    "epoch": t.elements_epoch.isot,
                    "age_days": round(t.elements_age_days, 3),
                },
                "segments": [
                    {
                        "x0": round(s.x0, 2),
                        "y0": round(s.y0, 2),
                        "x1": round(s.x1, 2),
                        "y1": round(s.y1, 2),
                        "t0": s.t0.isot,
                        "t1": s.t1.isot,
                    }
                    for s in t.segments
                ],
            }
            for t in tracks
        ],
    }


def _print_table(exposure, n_elements: int, tracks) -> None:
    print(
        f"{exposure.path}: {exposure.start.isot} UTC, {exposure.exptime_s:g} s, "
        f"{exposure.site.name}; {n_elements} objects checked, {len(tracks)} expected to cross"
    )
    if not tracks:
        return
    print(f"{'NORAD':>6}  {'name':<24} {'lit':<4} {'enters (UTC)':<23} {'px':>6}  elements")
    for t in tracks:
        print(
            f"{t.norad_id:>6}  {t.name[:24]:<24} {'yes' if t.sunlit else 'no':<4} "
            f"{t.enters.isot:<23} {t.length_px:>6.0f}  "
            f"{t.source}, {t.elements_age_days:+.1f} d"
        )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
