"""Draw predicted tracks over the image, to check them by eye.

Needs the ``plot`` extra: ``pip install "satlint[plot]"``.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.visualization import ImageNormalize, ZScaleInterval

from satlint.fits import Exposure
from satlint.predict import Track


def plot_tracks(exposure: Exposure, tracks: Sequence[Track], output: str | Path) -> Path:
    """Write a PNG of the image (zscale) with each predicted track and its NORAD id."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ImportError('drawing tracks needs matplotlib: pip install "satlint[plot]"') from exc

    data = fits.getdata(exposure.path, ext=exposure.hdu).astype(float)
    finite = data[np.isfinite(data)]
    norm = ImageNormalize(finite if finite.size else np.zeros(1), interval=ZScaleInterval())

    ny, nx = exposure.shape
    width = 8.0
    fig, ax = plt.subplots(figsize=(width, width * ny / nx), dpi=150)
    ax.imshow(data, origin="lower", cmap="gray", norm=norm, interpolation="nearest")
    for track in tracks:
        colour = "tab:orange" if track.sunlit else "tab:blue"
        for s in track.segments:
            ax.plot([s.x0, s.x1], [s.y0, s.y1], color=colour, linewidth=1.0, alpha=0.8)
        longest = max(track.segments, key=lambda s: s.length_px)
        ax.annotate(
            str(track.norad_id),
            ((longest.x0 + longest.x1) / 2, (longest.y0 + longest.y1) / 2),
            color=colour,
            fontsize=7,
            xytext=(3, 3),
            textcoords="offset points",
        )
    ax.set_xlim(-0.5, nx - 0.5)
    ax.set_ylim(-0.5, ny - 0.5)
    ax.set_title(
        f"{Path(exposure.path).name}  {exposure.start.isot} UTC  {exposure.exptime_s:g} s  "
        f"{len(tracks)} predicted (orange: sunlit, blue: in shadow)",
        fontsize=8,
    )
    ax.set_axis_off()
    fig.tight_layout()
    output = Path(output)
    fig.savefig(output)
    plt.close(fig)
    return output
