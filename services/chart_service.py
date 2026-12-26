"""Automatic publication-grade chart & graph generator using Matplotlib."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

from services.diagram_service import (
    BORDER_LIGHT,
    MUTED,
    NAVY,
    PRIMARY,
    PRIMARY_DARK,
    SKY,
    SLATE,
    TEAL,
    WHITE,
    _wrap,
    configure_matplotlib_fonts,
)

SERIES_COLORS = [
    PRIMARY,
    SKY,
    TEAL,
    "#4F46E5",
    "#0284C7",
    "#D97706",
    "#1E3A8A",
    "#059669",
]


def _to_float_list(raw_values: Any) -> list[float]:
    if not isinstance(raw_values, list):
        return []
    out: list[float] = []
    for v in raw_values:
        try:
            out.append(float(str(v).replace(",", "").replace("%", "").strip()))
        except Exception:
            return []
    return out


def _render_bar_chart(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    labels = [str(l).strip() for l in (spec.get("labels") or []) if str(l).strip()]
    values = _to_float_list(spec.get("values"))
    if len(labels) < 2 or len(labels) != len(values):
        return None
    labels = labels[:8]
    values = values[:8]
    unit = str(spec.get("unit") or "").strip()
    title = str(spec.get("title") or "Comparative Chart").strip()

    configure_matplotlib_fonts(f"{title} {' '.join(labels)} {spec.get('y_label', '')}")

    use_horizontal = max(len(l) for l in labels) > 16 or len(labels) >= 6
    fig, ax = plt.subplots(figsize=(8.6, 4.4 if not use_horizontal else 4.8), dpi=200)
    fig.patch.set_facecolor(WHITE)
    ax.set_facecolor("#F8FBFF")

    palette = [SERIES_COLORS[i % len(SERIES_COLORS)] for i in range(len(labels))]
    max_val = max(values) if values else 1.0
    if max_val <= 0:
        max_val = 1.0

    if use_horizontal:
        y_pos = np.arange(len(labels))
        bars = ax.barh(y_pos, values, color=palette, height=0.62, edgecolor=WHITE, linewidth=0.8, zorder=3)
        ax.set_yticks(y_pos)
        ax.set_yticklabels([_wrap(l, width=26, max_lines=2) for l in labels], fontsize=8.3, color=NAVY)
        ax.invert_yaxis()
        ax.set_xlim(0, max_val * 1.22)
        ax.grid(axis="x", linestyle="--", linewidth=0.6, color=BORDER_LIGHT, zorder=0)
        for bar, val in zip(bars, values):
            lbl = f"{val:g}{' ' + unit if unit else ''}"
            ax.text(val + max_val * 0.02, bar.get_y() + bar.get_height() / 2, lbl, va="center", ha="left", fontsize=8.0, fontweight="bold", color=NAVY)
        if spec.get("y_label"):
            ax.set_xlabel(str(spec["y_label"]), fontsize=8.5, color=SLATE, fontweight="bold")
    else:
        x_pos = np.arange(len(labels))
        bars = ax.bar(x_pos, values, color=palette, width=0.58, edgecolor=WHITE, linewidth=0.8, zorder=3)
        ax.set_xticks(x_pos)
        ax.set_xticklabels([_wrap(l, width=15, max_lines=2) for l in labels], fontsize=8.2, color=NAVY)
        ax.set_ylim(0, max_val * 1.24)
        ax.grid(axis="y", linestyle="--", linewidth=0.6, color=BORDER_LIGHT, zorder=0)
        for bar, val in zip(bars, values):
            lbl = f"{val:g}{'%' if unit == '%' else (' ' + unit if unit else '')}"
            ax.text(bar.get_x() + bar.get_width() / 2, val + max_val * 0.028, lbl, ha="center", va="bottom", fontsize=8.1, fontweight="bold", color=NAVY)
        if spec.get("y_label"):
            ax.set_ylabel(str(spec["y_label"]), fontsize=8.5, color=SLATE, fontweight="bold")

    ax.set_title(_wrap(title, width=62, max_lines=2), fontsize=11.5, fontweight="bold", color=NAVY, pad=14, loc="left")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(BORDER_LIGHT)
    ax.spines["bottom"].set_color(BORDER_LIGHT)
    ax.tick_params(colors=SLATE, labelsize=8.0)

    fig.tight_layout(pad=1.1)
    fig.savefig(out_path, dpi=200, facecolor=WHITE, bbox_inches="tight")
    plt.close(fig)
    with Image.open(out_path) as im:
        return {"width": im.width, "height": im.height}


def _render_pie_chart(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    labels = [str(l).strip() for l in (spec.get("labels") or []) if str(l).strip()]
    values = _to_float_list(spec.get("values"))
    if len(labels) < 2 or len(labels) != len(values) or any(v < 0 for v in values) or sum(values) <= 0:
        return None
    labels = labels[:7]
    values = values[:7]
    title = str(spec.get("title") or "Distribution Breakdown").strip()

    configure_matplotlib_fonts(f"{title} {' '.join(labels)}")
    fig, ax = plt.subplots(figsize=(8.4, 4.5), dpi=200)
    fig.patch.set_facecolor(WHITE)
    palette = [SERIES_COLORS[i % len(SERIES_COLORS)] for i in range(len(labels))]

    wedges, _, autotexts = ax.pie(
        values,
        colors=palette,
        startangle=140,
        autopct=lambda pct: f"{pct:.1f}%" if pct >= 5 else "",
        pctdistance=0.77,
        wedgeprops={"width": 0.46, "edgecolor": WHITE, "linewidth": 2.0},
    )
    for t in autotexts:
        t.set_color(WHITE)
        t.set_fontsize(7.9)
        t.set_fontweight("bold")

    total = sum(values)
    unit = str(spec.get("unit") or "").strip()
    legend_labels = [
        f"{_wrap(l, 26, 1)}  ({v:g}{'%' if unit == '%' else ''} · {v/total*100:.1f}%)"
        for l, v in zip(labels, values)
    ]
    ax.legend(
        wedges,
        legend_labels,
        title="Breakdown",
        title_fontsize=8.6,
        loc="center left",
        bbox_to_anchor=(1.02, 0.5),
        frameon=True,
        facecolor="#F8FBFF",
        edgecolor="#BFDBFE",
        fontsize=8.0,
    )
    ax.set_title(_wrap(title, width=60, max_lines=2), fontsize=11.5, fontweight="bold", color=NAVY, pad=12, loc="left")
    ax.text(0, 0, "Total\n" + f"{total:g}{'%' if unit == '%' else ''}", ha="center", va="center", fontsize=9.0, fontweight="bold", color=NAVY)

    fig.tight_layout(pad=1.0)
    fig.savefig(out_path, dpi=200, facecolor=WHITE, bbox_inches="tight")
    plt.close(fig)
    with Image.open(out_path) as im:
        return {"width": im.width, "height": im.height}


def _render_line_chart(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    labels = [str(l).strip() for l in (spec.get("labels") or []) if str(l).strip()]
    if len(labels) < 2:
        return None
    title = str(spec.get("title") or "Trend Analysis").strip()

    raw_series = spec.get("series")
    series_list: list[tuple[str, list[float]]] = []
    if isinstance(raw_series, list) and raw_series:
        for s in raw_series[:3]:
            if isinstance(s, dict):
                vals = _to_float_list(s.get("values"))
                if len(vals) == len(labels):
                    series_list.append((str(s.get("name") or f"Series {len(series_list)+1}"), vals))
    if not series_list:
        vals = _to_float_list(spec.get("values"))
        if len(vals) == len(labels):
            series_list.append((str(spec.get("y_label") or "Value"), vals))
    if not series_list:
        return None

    configure_matplotlib_fonts(f"{title} {' '.join(labels)} {' '.join(n for n, _ in series_list)}")
    fig, ax = plt.subplots(figsize=(8.6, 4.4), dpi=200)
    fig.patch.set_facecolor(WHITE)
    ax.set_facecolor("#F8FBFF")

    x = np.arange(len(labels))
    for i, (name, vals) in enumerate(series_list):
        c = SERIES_COLORS[i % len(SERIES_COLORS)]
        ax.plot(x, vals, marker="o", markersize=6.2, linewidth=2.3, color=c, label=_wrap(name, 22, 1), zorder=4)
        if len(series_list) == 1:
            ax.fill_between(x, vals, color=c, alpha=0.11, zorder=2)
            y_span = (max(vals) - min(vals)) or max(abs(max(vals)), 1.0)
            for xi, yi in zip(x, vals):
                ax.text(xi, yi + y_span * 0.055, f"{yi:g}", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=NAVY)

    ax.set_xticks(x)
    ax.set_xticklabels([_wrap(l, 12, 2) for l in labels], fontsize=8.2, color=NAVY)
    ax.grid(axis="y", linestyle="--", linewidth=0.6, color=BORDER_LIGHT, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(BORDER_LIGHT)
    ax.spines["bottom"].set_color(BORDER_LIGHT)
    if spec.get("y_label"):
        ax.set_ylabel(str(spec["y_label"]), fontsize=8.5, color=SLATE, fontweight="bold")
    if len(series_list) > 1:
        ax.legend(frameon=True, facecolor=WHITE, edgecolor="#BFDBFE", fontsize=8.0, loc="best")
    ax.set_title(_wrap(title, width=62, max_lines=2), fontsize=11.5, fontweight="bold", color=NAVY, pad=14, loc="left")
    ax.margins(y=0.18)

    fig.tight_layout(pad=1.0)
    fig.savefig(out_path, dpi=200, facecolor=WHITE, bbox_inches="tight")
    plt.close(fig)
    with Image.open(out_path) as im:
        return {"width": im.width, "height": im.height}


CHART_RENDERERS = {
    "bar": _render_bar_chart,
    "bar_chart": _render_bar_chart,
    "pie": _render_pie_chart,
    "pie_chart": _render_pie_chart,
    "donut": _render_pie_chart,
    "line": _render_line_chart,
    "line_graph": _render_line_chart,
    "line_chart": _render_line_chart,
}


def generate_chart(spec: dict[str, Any], temp_dir: Path) -> dict[str, Any] | None:
    """Render a bar, pie, or line chart from structured numeric spec into temp_dir."""
    if not isinstance(spec, dict):
        return None
    ctype = str(spec.get("type") or "bar").strip().lower().replace("-", "_").replace(" ", "_")
    renderer = CHART_RENDERERS.get(ctype, _render_bar_chart)
    title = str(spec.get("title") or "").strip()
    if not title:
        return None

    out_path = temp_dir / f"chart_{ctype}_{uuid.uuid4().hex[:8]}.png"
    try:
        dims = renderer(spec, out_path)
        if not dims or not out_path.exists() or out_path.stat().st_size < 2000:
            return None
        return {
            "kind": "chart",
            "chart_type": ctype.replace("_chart", "").replace("_graph", ""),
            "path": str(out_path),
            "filename": out_path.name,
            "width": dims["width"],
            "height": dims["height"],
            "title": title,
            "caption": str(spec.get("caption") or f"Chart: {title}").strip(),
            "explanation": str(spec.get("explanation") or "").strip(),
            "is_illustrative": bool(spec.get("is_illustrative", True)),
        }
    except Exception:
        plt.close("all")
        return None
