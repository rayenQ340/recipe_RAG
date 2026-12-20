"""
Charts for the benchmark report (static PNG images, light background).

Grouped bars only: one bar per configuration, groups = metrics or query types, one y-axis per chart.
Colors are the first three slots of a palette validated for colour-vision deficiencies (blue, orange, aqua),
always in the same order, so a configuration keeps its colour in every chart. Exact numbers are in report.md.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display needed
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Patch, Rectangle  # noqa: E402

SERIES = ["#257de0", "#f47230", "#00b894"]
TEXT, TEXT_2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"


def _rounded_bar(ax, x: float, width: float, height: float, color: str, radius_y: float) -> None:
    """A bar with rounded top corners and a square base (4 px-like rounding at the data end)."""
    if height <= 0:
        return
    r = min(radius_y, height / 2)
    # Rounded top: a rounded box covering only the top of the bar; the square body below overlaps it.
    ax.add_patch(FancyBboxPatch((x, height - 2 * r), width, 2 * r, boxstyle=f"round,pad=0,rounding_size={width * 0.18}",
                                mutation_aspect=r / (width * 0.18), facecolor=color, edgecolor="none", snap=False))
    ax.add_patch(Rectangle((x, 0), width, height - r, facecolor=color, edgecolor="none", snap=False))


def grouped_bars(groups: list[str], series: dict[str, list[float]], title: str, ylabel: str, ymax: float,
                 path: Path, subtitle: str = "") -> Path:
    n = len(series)
    fig, ax = plt.subplots(figsize=(max(6.5, 1.25 * len(groups) * max(n, 2) / 2 + 2), 4.2), dpi=160)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)

    slot = 0.8 / n          # width of one bar + its gap
    width = slot - 0.03     # the gap between adjacent bars shows the surface
    for i, (name, values) in enumerate(series.items()):
        for g, value in enumerate(values):
            if value is None:
                continue
            _rounded_bar(ax, g - 0.4 + i * slot + 0.015, width, value, SERIES[i], ymax * 0.02)

    ax.set_xlim(-0.6, len(groups) - 0.4)
    ax.set_ylim(0, ymax)
    ax.set_xticks(range(len(groups)), groups, color=TEXT, fontsize=9)
    ax.tick_params(axis="y", colors=TEXT_2, labelsize=8, length=0)
    ax.tick_params(axis="x", length=0)
    ax.set_ylabel(ylabel, color=TEXT_2, fontsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#bdbdbd")

    fig.suptitle(title, x=0.01, ha="left", fontsize=12, fontweight="bold", color=TEXT)
    if subtitle:
        ax.set_title(subtitle, loc="left", fontsize=9, color=TEXT_2, pad=26)
    handles = [Patch(facecolor=SERIES[i], label=name) for i, name in enumerate(series)]
    ax.legend(handles=handles, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=n, frameon=False, fontsize=9,
              labelcolor=TEXT, handlelength=1.0, borderaxespad=0.3)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor=SURFACE)
    plt.close(fig)
    return path
