"""satlint MCP server: predict and lint satellite trails in local FITS images as MCP tools.

Run it with ``satlint-mcp`` (stdio, for desktop MCP clients). The tools read FITS images
from the local disk, only under the folder given with ``--root`` (default: the current
folder), and never change them. Without an element file they download orbital elements
into the satlint cache, like the command line.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from satlint import __version__, run

INSTRUCTIONS = """\
satlint tells which known satellites cross an astronomical image and where their trails are.
- predict_trails: the satellites expected to cross a FITS image during its exposure, with
  their tracks in pixels, the source and age of the orbital elements, and whether each was
  sunlit.
- lint_image: the streaks detected in the image, each matched to a known satellite or
  flagged as unmatched, and the predicted tracks that were not detected.
Images are local FITS files with a celestial WCS, an exposure start and duration, and an
observatory (OBSGEO-* keywords, a known instrument, or the site argument). Pixel
coordinates are 0-based (column, row). Times are UTC. Results are not validated on real
images yet.
"""

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)

ImagePath = Annotated[
    str, Field(description="Path of the FITS image, relative to the server's root folder.")
]
Hdu = Annotated[
    int | None,
    Field(ge=0, description="HDU to use; default: the first image with a celestial WCS."),
]
Site = Annotated[
    str | None,
    Field(
        description=(
            "Observatory as 'LAT,LON,HEIGHT' (degrees, east positive, metres), when the "
            "image does not record it."
        )
    ),
]
ElementsFile = Annotated[
    str | None,
    Field(
        description=(
            "Two- or three-line element file under the root folder, instead of downloading "
            "orbital elements."
        )
    ),
]


def create_server(root: str | Path = ".") -> MCPServer:
    """Build the MCP server; image and element paths must lie under ``root``."""
    base = Path(root).resolve()

    def inside(path: str | None) -> Path | None:
        if path is None:
            return None
        resolved = (base / path).resolve()
        if not resolved.is_relative_to(base):
            raise ToolError(f"{path}: outside the folder this server may read")
        return resolved

    def call(function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        try:
            return function(*args, **kwargs)
        except run.input_errors() as exc:
            raise ToolError(str(exc)) from exc

    server = MCPServer(
        name="satlint",
        title="satlint",
        description="Which known satellites cross an astronomical image, and where.",
        instructions=INSTRUCTIONS,
        website_url="https://github.com/Fizioh/satlint",
        version=__version__,
    )

    @server.tool(name="predict_trails", title="Predict satellite trails", annotations=READ_ONLY)
    def predict_trails(
        image: ImagePath, hdu: Hdu = None, site: Site = None, elements_file: ElementsFile = None
    ) -> dict[str, Any]:
        """List the satellites expected to cross a FITS image during its exposure.

        Each track gives the NORAD id and name, entry and exit times, its segments in
        pixels, the source, epoch and age of the orbital elements, and whether the
        satellite was sunlit at mid-exposure (a satellite in the Earth's shadow leaves no
        trail).
        """
        exposure, elements, tracks = call(
            run.predict_image,
            inside(image),
            hdu=hdu,
            site=site,
            elements_file=inside(elements_file),
        )
        return run.prediction_report(exposure, len(elements), tracks)

    @server.tool(name="lint_image", title="Detect and identify trails", annotations=READ_ONLY)
    def lint_image(
        image: ImagePath,
        hdu: Hdu = None,
        site: Site = None,
        elements_file: ElementsFile = None,
        detector: Annotated[
            str, Field(description="Streak detector: 'hough' (default) or 'mrt' (slower).")
        ] = "hough",
        match_arcsec: Annotated[
            float,
            Field(gt=0, le=600, description="Largest distance across a track for a match, arcsec."),
        ] = 20.0,
        match_px: Annotated[
            float | None,
            Field(gt=0, le=2000, description="The same tolerance in pixels, instead of arcsec."),
        ] = None,
    ) -> dict[str, Any]:
        """Detect the streaks in a FITS image and match them with the predicted satellites.

        Returns the prediction, then each detected streak (ends in pixels, length,
        signal-to-noise ratio, detector, status 'matched' or 'unmatched', and for a match
        the NORAD id and name), and the NORAD ids of predicted tracks not detected.
        The image is not changed and no mask or catalogue is written.
        """
        exposure, elements, tracks = call(
            run.predict_image,
            inside(image),
            hdu=hdu,
            site=site,
            elements_file=inside(elements_file),
        )
        _, _, matches = call(
            run.lint_image,
            exposure,
            tracks,
            detector=detector,
            match_px=match_px,
            match_arcsec=match_arcsec,
        )
        return run.lint_report(exposure, len(elements), tracks, matches, detector)

    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="satlint-mcp", description=__doc__.splitlines()[0])
    parser.add_argument(
        "--root",
        default=".",
        help="folder the tools may read images and element files from (default: current)",
    )
    args = parser.parse_args(argv)
    create_server(args.root).run("stdio")
