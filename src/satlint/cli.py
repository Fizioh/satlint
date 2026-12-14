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
    _add_inputs(predict)
    predict.add_argument(
        "--png",
        type=Path,
        metavar="FILE",
        help='also draw the image with the predicted tracks (needs "satlint[plot]")',
    )

    lint = commands.add_parser(
        "lint",
        help="detect streaks in an image and match them with the predicted satellites",
        description=(
            "Detect the streaks in a FITS image, match each one with a predicted satellite "
            "track, and list the streaks with no known object and the predicted tracks that "
            "were not detected. Optionally write a mask of the detected streaks."
        ),
    )
    _add_inputs(lint)
    lint.add_argument("--detector", default="hough", help="streak detector to use (default: hough)")
    lint.add_argument(
        "--no-guided",
        action="store_true",
        help="skip the matched filter that looks for fainter trails along the predicted tracks",
    )
    lint.add_argument(
        "--match-px",
        type=float,
        default=20.0,
        help="largest distance across the track, in pixels, for a match (default: 20)",
    )
    lint.add_argument(
        "--mask",
        type=Path,
        metavar="FILE",
        help="write a FITS mask (1 on the detected streaks) with the WCS of the image",
    )
    lint.add_argument(
        "--write-dq",
        action="store_true",
        help="also set a bit on the streak pixels in the image's DQ extension (changes the "
        "file; a DQ extension is added if there is none)",
    )
    lint.add_argument(
        "--dq-bit",
        type=int,
        default=16384,
        help="bit set by --write-dq (default: 16384, the satellite bit of acstools)",
    )
    lint.add_argument(
        "--catalog",
        type=Path,
        metavar="FILE",
        help='write the streak catalogue: .parquet (needs "satlint[parquet]") or .vot',
    )
    return parser


def _add_inputs(command: argparse.ArgumentParser) -> None:
    command.add_argument("image", type=Path, help="FITS image with a celestial WCS")
    command.add_argument("--hdu", type=int, help="HDU to use (default: first image with a WCS)")
    command.add_argument(
        "--site",
        metavar="LAT,LON,HEIGHT",
        help="observatory latitude and longitude (degrees, east positive) and height (m), "
        "when the image does not record it",
    )
    command.add_argument(
        "--elements",
        type=Path,
        metavar="FILE",
        help="two- or three-line element file to use instead of downloading elements",
    )
    command.add_argument(
        "--step", type=float, default=1.0, help="sampling step in seconds (default: 1)"
    )
    command.add_argument("--json", action="store_true", help="print JSON instead of a table")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "predict":
        return _predict(args)
    if args.command == "lint":
        return _lint(args)
    return 0  # pragma: no cover


INPUT_ERRORS: tuple[type[Exception], ...] = (OSError, ValueError, ImportError)


def _input_errors() -> tuple[type[Exception], ...]:
    from satlint.detect import DetectorError
    from satlint.elements import ElementsError
    from satlint.fits import FitsMetadataError
    from satlint.sources import SourceError

    return (FitsMetadataError, ElementsError, SourceError, DetectorError, *INPUT_ERRORS)


def _exposure_and_tracks(args: argparse.Namespace):
    from satlint import sources
    from satlint.elements import parse_tle
    from satlint.fits import read_exposure
    from satlint.predict import predict

    site = _parse_site(args.site) if args.site else None
    exposure = read_exposure(args.image, hdu=args.hdu, site=site)
    if args.elements:
        elements = parse_tle(args.elements.read_text(), source=f"file:{args.elements.name}")
    else:
        elements = sources.elements_for(exposure.mid)
    return exposure, elements, predict(exposure, elements, step_s=args.step)


def _predict(args: argparse.Namespace) -> int:
    try:
        exposure, elements, tracks = _exposure_and_tracks(args)
        if args.png:
            from satlint.plot import plot_tracks

            plot_tracks(exposure, tracks, args.png)
    except _input_errors() as exc:
        print(f"satlint predict: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    if args.json:
        json.dump(_report(exposure, len(elements), tracks), sys.stdout, indent=2)
        print()
    else:
        _print_table(exposure, len(elements), tracks)
    return 0


def _lint(args: argparse.Namespace) -> int:
    from astropy.io import fits

    from satlint.detect import detector
    from satlint.match import match, streak_mask

    try:
        exposure, elements, tracks = _exposure_and_tracks(args)
        data = fits.getdata(exposure.path, ext=exposure.hdu)
        streaks = detector(args.detector)(data)
        if not args.no_guided:
            streaks = _with_guided(data, tracks, streaks, args.match_px)
        matches = match(tracks, streaks, max_offset_px=args.match_px)
        if args.mask:
            header = exposure.wcs.to_header(relax=True)  # keeps SIP distortion
            header["SATLINT"] = (__version__, "satlint version that wrote this mask")
            header["COMMENT"] = "1 on the pixels of detected streaks, 0 elsewhere"
            fits.PrimaryHDU(streak_mask(data.shape, streaks), header=header).writeto(
                args.mask, overwrite=True
            )
        dq_note = None
        if args.write_dq:
            from satlint.match import write_dq

            dq_note = write_dq(
                exposure.path, exposure.hdu, streak_mask(data.shape, streaks), args.dq_bit
            )
        if args.catalog:
            from satlint.catalog import catalogue, write_catalogue

            write_catalogue(catalogue(exposure, matches), args.catalog)
    except _input_errors() as exc:
        print(f"satlint lint: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    report = _report(exposure, len(elements), tracks)
    report["detector"] = args.detector
    report["streaks"] = [_match_report(m) for m in matches if m.streak is not None]
    report["not_detected"] = [m.track.norad_id for m in matches if m.streak is None]
    if dq_note:
        report["dq"] = dq_note
    if args.json:
        json.dump(report, sys.stdout, indent=2)
        print()
    else:
        _print_lint(exposure, len(elements), tracks, matches)
        if dq_note:
            print(f"  {dq_note}")
    return 0


def _with_guided(data, tracks, streaks, max_offset_px):
    """Add the trails found along predicted tracks that the detector did not already find."""
    from satlint.detect import _lies_along
    from satlint.guided import along_tracks

    found = list(streaks)
    for g in along_tracks(data, tracks, max_offset_px=max_offset_px):
        if not any(_lies_along(g, s, 6.0) or _lies_along(s, g, 6.0) for s in found):
            found.append(g)
    return found


def _match_report(m) -> dict:
    s = m.streak
    out = {
        "status": m.status,
        "x0": round(s.x0, 1),
        "y0": round(s.y0, 1),
        "x1": round(s.x1, 1),
        "y1": round(s.y1, 1),
        "length_px": round(s.length_px, 1),
        "snr": round(s.snr, 1),
        "detector": s.detector,
        "norad_id": None,
        "name": None,
    }
    if m.track is not None:
        out.update(
            norad_id=m.track.norad_id,
            name=m.track.name,
            offset_px=round(m.offset_px, 1),
            angle_diff_deg=round(m.angle_diff_deg, 2),
        )
    return out


def _print_lint(exposure, n_elements: int, tracks, matches) -> None:
    streaks = [m for m in matches if m.streak is not None]
    matched = [m for m in streaks if m.track is not None]
    missed = [m for m in matches if m.streak is None]
    print(
        f"{exposure.path}: {len(streaks)} streaks detected, {len(matched)} matched with a "
        f"known object; {len(tracks)} predicted ({n_elements} objects checked), "
        f"{len(missed)} not detected"
    )
    for m in streaks:
        s = m.streak
        who = f"{m.track.norad_id} {m.track.name}" if m.track else "UNMATCHED"
        print(
            f"  ({s.x0:6.0f},{s.y0:6.0f}) -> ({s.x1:6.0f},{s.y1:6.0f})  "
            f"{s.length_px:5.0f} px  SNR {s.snr:6.0f}  {who}"
        )
    for m in missed:
        lit = "sunlit" if m.track.sunlit else "in shadow"
        print(f"  not detected: {m.track.norad_id} {m.track.name} ({lit})")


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
