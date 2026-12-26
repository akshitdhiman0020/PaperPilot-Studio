"""Automatic educational diagram generator using Matplotlib & NetworkX."""

from __future__ import annotations

import math
import os
import re
import textwrap
import uuid
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle
import networkx as nx

# Executive White / Navy / Light-Blue Theme
NAVY = "#0F172A"
NAVY_MID = "#1E293B"
SLATE = "#334155"
MUTED = "#64748B"
PRIMARY = "#2563EB"
PRIMARY_DARK = "#1D4ED8"
SKY = "#0EA5E9"
SKY_SOFT = "#EFF6FF"
SKY_TINT = "#E0F2FE"
CARD_BG = "#F8FBFF"
BORDER_BLUE = "#93C5FD"
BORDER_LIGHT = "#CBD5E1"
TEAL = "#0D9488"
TEAL_SOFT = "#F0FDFA"
INDIGO = "#4F46E5"
INDIGO_SOFT = "#EEF2FF"
AMBER = "#D97706"
AMBER_SOFT = "#FFFBEB"
WHITE = "#FFFFFF"

TIER_PALETTE = [
    ("#EFF6FF", "#2563EB", "#0F172A"),
    ("#E0F2FE", "#0284C7", "#0F172A"),
    ("#EEF2FF", "#4F46E5", "#0F172A"),
    ("#F0FDFA", "#0D9488", "#0F172A"),
    ("#F8FAFC", "#475569", "#0F172A"),
]

_FONT_INITIALIZED = False
_LATIN_FONT = "DejaVu Sans"
_HINDI_FONT = "DejaVu Sans"


def _has_devanagari(text: str) -> bool:
    return bool(re.search(r"[\u0900-\u097F]", str(text or "")))


def configure_matplotlib_fonts(sample_text: str = "") -> str:
    """Register Unicode/Devanagari fonts once and return the best font family for sample_text."""
    global _FONT_INITIALIZED, _LATIN_FONT, _HINDI_FONT
    if not _FONT_INITIALIZED:
        project_fonts = Path(__file__).resolve().parent.parent / "static" / "fonts"
        win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

        # Register Latin clean sans font
        for path in (
            win_fonts / "segoeui.ttf",
            win_fonts / "arial.ttf",
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        ):
            if path.exists():
                try:
                    font_manager.fontManager.addfont(str(path))
                    _LATIN_FONT = font_manager.FontProperties(fname=str(path)).get_name()
                    break
                except Exception:
                    continue

        # Register Hindi Devanagari font
        for path in (
            project_fonts / "NotoSansDevanagari-Regular.ttf",
            win_fonts / "Nirmala.ttc",
            win_fonts / "mangal.ttf",
            Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
        ):
            if path.exists():
                try:
                    font_manager.fontManager.addfont(str(path))
                    _HINDI_FONT = font_manager.FontProperties(fname=str(path)).get_name()
                    break
                except Exception:
                    continue
        _FONT_INITIALIZED = True

    chosen = _HINDI_FONT if _has_devanagari(sample_text) else _LATIN_FONT
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = [chosen, _LATIN_FONT, "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    return chosen


def _wrap(text: Any, width: int = 18, max_lines: int = 3) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if not s:
        return ""
    lines = textwrap.wrap(s, width=width)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        if len(lines[-1]) > 3:
            lines[-1] = lines[-1][: max(1, width - 3)].rstrip() + "..."
    return "\n".join(lines)


def _new_canvas(title: str, fig_w: float = 9.4, fig_h: float = 5.2, subtitle: str = ""):
    sample = f"{title} {subtitle}"
    configure_matplotlib_fonts(sample)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=200)
    fig.patch.set_facecolor(WHITE)
    ax.set_facecolor("#F8FBFF")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 60)
    ax.axis("off")

    # Outer crisp frame
    border = FancyBboxPatch(
        (0.8, 0.8), 98.4, 58.4,
        boxstyle="round,pad=0.3,rounding_size=1.8",
        linewidth=1.1, edgecolor="#BFDBFE", facecolor="#F8FBFF", zorder=0,
    )
    ax.add_patch(border)

    # Navy header band
    header = FancyBboxPatch(
        (1.0, 51.4), 98.0, 7.6,
        boxstyle="round,pad=0.1,rounding_size=1.4",
        linewidth=0, facecolor=NAVY, zorder=1,
    )
    ax.add_patch(header)
    ax.add_patch(Rectangle((1.0, 51.2), 98.0, 1.8, facecolor=NAVY, linewidth=0, zorder=1))
    ax.add_patch(Rectangle((1.0, 50.8), 98.0, 0.65, facecolor=PRIMARY, linewidth=0, zorder=2))

    clean_title = _wrap(title, width=66, max_lines=1)
    ax.text(4.0, 55.2 if subtitle else 54.9, clean_title, color=WHITE, fontsize=11.5, fontweight="bold", va="center", ha="left", zorder=3)
    if subtitle:
        ax.text(4.0, 52.6, _wrap(subtitle, width=82, max_lines=1), color="#BFDBFE", fontsize=7.8, va="center", ha="left", zorder=3)
    return fig, ax


def _save_fig(fig: plt.Figure, out_path: Path) -> dict[str, Any]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    fig.savefig(out_path, dpi=200, facecolor=WHITE, bbox_inches="tight", pad_inches=0.08)
    plt.close(fig)
    from PIL import Image
    with Image.open(out_path) as im:
        return {"width": im.width, "height": im.height}


def _draw_box(ax, cx, cy, w, h, label, sublabel="", fc=WHITE, ec=PRIMARY, tc=NAVY, fontsize=8.4, lw=1.5, shape="round", zorder=4):
    if shape == "diamond":
        pts = [(cx, cy + h / 2), (cx + w / 2, cy), (cx, cy - h / 2), (cx - w / 2, cy)]
        patch = Polygon(pts, closed=True, facecolor=fc, edgecolor=ec, linewidth=lw, zorder=zorder)
    elif shape == "pill":
        patch = FancyBboxPatch(
            (cx - w / 2, cy - h / 2), w, h,
            boxstyle=f"round,pad=0.2,rounding_size={h * 0.45}",
            facecolor=fc, edgecolor=ec, linewidth=lw, zorder=zorder,
        )
    else:
        patch = FancyBboxPatch(
            (cx - w / 2, cy - h / 2), w, h,
            boxstyle="round,pad=0.2,rounding_size=1.2",
            facecolor=fc, edgecolor=ec, linewidth=lw, zorder=zorder,
        )
    ax.add_patch(patch)
    wrapped = _wrap(label, width=max(10, int(w * 1.1)), max_lines=2 if sublabel else 3)
    if sublabel:
        ax.text(cx, cy + h * 0.14, wrapped, ha="center", va="center", fontsize=fontsize, fontweight="bold", color=tc, zorder=zorder + 1, linespacing=1.18)
        ax.text(cx, cy - h * 0.22, _wrap(sublabel, width=max(12, int(w * 1.45)), max_lines=2), ha="center", va="center", fontsize=max(6.2, fontsize - 1.9), color=MUTED, zorder=zorder + 1, linespacing=1.12)
    else:
        ax.text(cx, cy, wrapped, ha="center", va="center", fontsize=fontsize, fontweight="bold", color=tc, zorder=zorder + 1, linespacing=1.2)


def _draw_arrow(ax, x1, y1, x2, y2, color=PRIMARY, label="", lw=1.6, rad=0.0, zorder=3):
    arr = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle="-|>,head_length=5.5,head_width=3.6",
        connectionstyle=f"arc3,rad={rad}",
        color=color, linewidth=lw, zorder=zorder,
    )
    ax.add_patch(arr)
    if label:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2 + 1.3
        ax.text(
            mx, my, _wrap(label, width=18, max_lines=1),
            ha="center", va="center", fontsize=6.8, fontweight="bold", color=PRIMARY_DARK,
            bbox=dict(boxstyle="round,pad=0.22", facecolor=WHITE, edgecolor=BORDER_BLUE, linewidth=0.7),
            zorder=zorder + 3,
        )


def _render_flowchart(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    nodes = [n for n in (spec.get("nodes") or []) if isinstance(n, dict) and str(n.get("label", "")).strip()]
    if len(nodes) < 2:
        return None
    nodes = nodes[:8]
    edges = spec.get("edges") or []

    sample = " ".join(str(n.get("label", "")) for n in nodes)
    configure_matplotlib_fonts(f"{spec.get('title', '')} {sample}")

    fig, ax = _new_canvas(spec.get("title", "Process Flowchart"), fig_w=9.4, fig_h=5.0, subtitle=spec.get("subtitle", "End-to-end execution workflow"))
    n = len(nodes)

    positions: dict[str, tuple[float, float]] = {}
    if n <= 4:
        gap = 86.0 / max(1, n - 1) if n > 1 else 0
        xs = [7.0 + i * gap for i in range(n)] if n > 1 else [50.0]
        box_w = min(19.0, max(13.5, 68.0 / n))
        box_h = 14.5
        for i, node in enumerate(nodes):
            nid = str(node.get("id") or f"n{i+1}")
            x, y = xs[i], 28.0
            positions[nid] = (x, y)
            ntype = str(node.get("type", "process")).lower()
            if ntype in ("start", "end"):
                _draw_box(ax, x, y, box_w, box_h * 0.78, node["label"], node.get("note", ""), fc="#DBEAFE", ec=PRIMARY_DARK, shape="pill")
            elif ntype == "decision":
                _draw_box(ax, x, y, box_w * 1.06, box_h * 1.15, node["label"], "", fc=AMBER_SOFT, ec=AMBER, tc=NAVY, fontsize=7.6, shape="diamond")
            else:
                _draw_box(ax, x, y, box_w, box_h, node["label"], node.get("note", ""), fc=WHITE, ec=PRIMARY)
            ax.text(x, y + box_h * 0.62, f"STEP {i+1:02d}", ha="center", va="bottom", fontsize=6.5, fontweight="bold", color=PRIMARY)
            if i < n - 1 and not edges:
                _draw_arrow(ax, x + box_w / 2 + 0.5, y, xs[i + 1] - box_w / 2 - 0.5, y)
    else:
        # Serpentine 2-row layout for 5-8 nodes (super clean, zero overlapping!)
        top_count = math.ceil(n / 2)
        bot_count = n - top_count
        box_w = min(19.5, max(14.5, 68.0 / max(top_count, bot_count)))
        box_h = 11.8
        top_xs = [12.0 + i * (76.0 / max(1, top_count - 1)) for i in range(top_count)] if top_count > 1 else [50.0]
        bot_xs = [12.0 + i * (76.0 / max(1, bot_count - 1)) for i in range(bot_count)] if bot_count > 1 else [50.0]
        # Reverse bottom row for natural serpentine reading flow
        ordered_coords = [(x, 38.0) for x in top_xs] + [(x, 15.5) for x in reversed(bot_xs)]

        for i, node in enumerate(nodes):
            nid = str(node.get("id") or f"n{i+1}")
            x, y = ordered_coords[i]
            positions[nid] = (x, y)
            ntype = str(node.get("type", "process")).lower()
            if ntype in ("start", "end") or i in (0, n - 1):
                _draw_box(ax, x, y, box_w, box_h * 0.85, node["label"], node.get("note", ""), fc="#DBEAFE", ec=PRIMARY_DARK, shape="pill", fontsize=7.9)
            elif ntype == "decision":
                _draw_box(ax, x, y, box_w * 1.04, box_h * 1.15, node["label"], "", fc=AMBER_SOFT, ec=AMBER, fontsize=7.2, shape="diamond")
            else:
                _draw_box(ax, x, y, box_w, box_h, node["label"], node.get("note", ""), fc=WHITE, ec=PRIMARY, fontsize=7.9)
            ax.text(x - box_w / 2 + 2.2, y + box_h / 2 + 1.0, f"{i+1:02d}", ha="left", va="bottom", fontsize=6.6, fontweight="bold", color=PRIMARY)

        # Draw explicit or sequential arrows
        drawn = 0
        for edge in edges:
            if not isinstance(edge, dict):
                continue
            src = str(edge.get("from", ""))
            dst = str(edge.get("to", ""))
            if src in positions and dst in positions and src != dst:
                sx, sy = positions[src]
                dx, dy = positions[dst]
                if abs(sy - dy) < 2:
                    dir_x = 1 if dx > sx else -1
                    _draw_arrow(ax, sx + dir_x * (box_w / 2 + 0.5), sy, dx - dir_x * (box_w / 2 + 0.5), dy, label=str(edge.get("label", "")))
                else:
                    dir_y = -1 if dy < sy else 1
                    _draw_arrow(ax, sx, sy + dir_y * (box_h / 2 + 0.4), dx, dy - dir_y * (box_h / 2 + 0.4), label=str(edge.get("label", "")))
                drawn += 1
        if drawn == 0:
            for i in range(n - 1):
                sx, sy = ordered_coords[i]
                dx, dy = ordered_coords[i + 1]
                if abs(sy - dy) < 2:
                    dir_x = 1 if dx > sx else -1
                    _draw_arrow(ax, sx + dir_x * (box_w / 2 + 0.5), sy, dx - dir_x * (box_w / 2 + 0.5), dy)
                else:
                    _draw_arrow(ax, sx, sy - box_h / 2 - 0.5, dx, dy + box_h / 2 + 0.5)
        return _save_fig(fig, out_path)

    # Explicit edges for <= 4 nodes
    drawn = 0
    for edge in edges:
        if not isinstance(edge, dict):
            continue
        src = str(edge.get("from", ""))
        dst = str(edge.get("to", ""))
        if src in positions and dst in positions and src != dst:
            sx, sy = positions[src]
            dx, dy = positions[dst]
            if dx > sx:
                _draw_arrow(ax, sx + box_w / 2 + 0.5, sy, dx - box_w / 2 - 0.5, dy, label=str(edge.get("label", "")))
            else:
                _draw_arrow(ax, sx, sy - box_h / 2 - 0.5, dx, dy - box_h / 2 - 0.5, label=str(edge.get("label", "")), rad=0.32, color=SKY)
            drawn += 1
    if drawn == 0:
        keys = list(positions.keys())
        for i in range(len(keys) - 1):
            sx, sy = positions[keys[i]]
            dx, dy = positions[keys[i + 1]]
            _draw_arrow(ax, sx + box_w / 2 + 0.5, sy, dx - box_w / 2 - 0.5, dy)

    return _save_fig(fig, out_path)


def _render_process(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    nodes = [n for n in (spec.get("nodes") or []) if isinstance(n, dict) and str(n.get("label", "")).strip()]
    if len(nodes) < 2:
        return None
    nodes = nodes[:6]
    fig, ax = _new_canvas(spec.get("title", "Process Pipeline"), fig_w=9.4, fig_h=4.6, subtitle=spec.get("subtitle", "Sequential lifecycle stages"))
    n = len(nodes)
    pad = 4.0
    total_w = 92.0 - pad * (n - 1)
    cw = total_w / n
    y_mid = 27.0
    colors_seq = [PRIMARY, SKY, INDIGO, TEAL, PRIMARY_DARK, NAVY_MID]

    for i, node in enumerate(nodes):
        x0 = 4.0 + i * (cw + pad)
        accent = colors_seq[i % len(colors_seq)]
        card = FancyBboxPatch((x0, 12.5), cw, 30.0, boxstyle="round,pad=0.2,rounding_size=1.4", facecolor=WHITE, edgecolor=BORDER_BLUE, linewidth=1.2, zorder=2)
        ax.add_patch(card)
        # Top colored cap
        cap = FancyBboxPatch((x0, 35.8), cw, 6.7, boxstyle="round,pad=0.1,rounding_size=1.2", facecolor=accent, linewidth=0, zorder=3)
        ax.add_patch(cap)
        ax.add_patch(Rectangle((x0, 35.5), cw, 2.2, facecolor=accent, linewidth=0, zorder=3))
        ax.text(x0 + cw / 2, 39.2, f"STAGE {i+1:02d}", ha="center", va="center", fontsize=7.6, fontweight="bold", color=WHITE, zorder=4)
        ax.text(x0 + cw / 2, 28.0, _wrap(node["label"], width=max(10, int(cw * 1.1)), max_lines=3), ha="center", va="center", fontsize=8.4, fontweight="bold", color=NAVY, zorder=4, linespacing=1.2)
        note = str(node.get("note") or "")
        if note:
            ax.text(x0 + cw / 2, 18.8, _wrap(note, width=max(12, int(cw * 1.35)), max_lines=3), ha="center", va="center", fontsize=6.9, color=SLATE, zorder=4, linespacing=1.18)
        if i < n - 1:
            _draw_arrow(ax, x0 + cw + 0.4, y_mid, x0 + cw + pad - 0.4, y_mid, color=accent, lw=1.8, zorder=5)
    return _save_fig(fig, out_path)


def _render_architecture(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    layers = [l for l in (spec.get("layers") or []) if isinstance(l, dict) and (l.get("items") or l.get("nodes"))]
    if not layers:
        # Synthesize layers from flat nodes if provided
        nodes = [n for n in (spec.get("nodes") or []) if isinstance(n, dict) and str(n.get("label", "")).strip()]
        if len(nodes) < 3:
            return None
        half = max(1, len(nodes) // 2)
        layers = [
            {"name": "Input & Interface Layer", "items": [n["label"] for n in nodes[:half]]},
            {"name": "Processing & Output Layer", "items": [n["label"] for n in nodes[half:]]},
        ]

    layers = layers[:5]
    fig, ax = _new_canvas(spec.get("title", "System Architecture Diagram"), fig_w=9.4, fig_h=5.6, subtitle=spec.get("subtitle", "Layered component overview & data flow"))

    n_layers = len(layers)
    top_y = 48.0
    bottom_y = 4.2
    band_gap = 2.6 if n_layers <= 4 else 1.8
    band_h = (top_y - bottom_y - band_gap * (n_layers - 1)) / n_layers

    for i, layer in enumerate(layers):
        fc, ec, tc = TIER_PALETTE[i % len(TIER_PALETTE)]
        y0 = top_y - (i + 1) * band_h - i * band_gap
        band = FancyBboxPatch((3.5, y0), 93.0, band_h, boxstyle="round,pad=0.15,rounding_size=1.3", facecolor=fc, edgecolor=ec, linewidth=1.25, zorder=2)
        ax.add_patch(band)

        # Left tier badge
        label_w = 21.0
        tag_patch = FancyBboxPatch((4.5, y0 + 0.9), label_w - 1.5, band_h - 1.8, boxstyle="round,pad=0.1,rounding_size=0.9", facecolor=ec, linewidth=0, zorder=3)
        ax.add_patch(tag_patch)
        layer_name = str(layer.get("name") or f"Layer {i+1}")
        ax.text(4.5 + (label_w - 1.5) / 2, y0 + band_h / 2, _wrap(layer_name, width=15, max_lines=3), ha="center", va="center", fontsize=7.6, fontweight="bold", color=WHITE, zorder=4)

        raw_items = layer.get("items") or layer.get("nodes") or []
        items = [str(it.get("label") if isinstance(it, dict) else it).strip() for it in raw_items if str(it.get("label") if isinstance(it, dict) else it).strip()][:5]
        if items:
            area_x = 26.5
            area_w = 68.0
            gap = 2.2
            cw = (area_w - gap * (len(items) - 1)) / len(items)
            for j, item_text in enumerate(items):
                bx = area_x + j * (cw + gap) + cw / 2
                by = y0 + band_h / 2
                _draw_box(ax, bx, by, cw - 0.3, band_h - 2.3, item_text, fc=WHITE, ec=ec, tc=tc, fontsize=7.8, lw=1.1, zorder=4)

        # Vertical flow arrows between layers
        if i < n_layers - 1:
            next_y_top = y0 - band_gap
            for ax_x in (42.0, 60.0, 78.0):
                _draw_arrow(ax, ax_x, y0 - 0.15, ax_x, next_y_top + 0.25, color=ec, lw=1.35, zorder=5)

    return _save_fig(fig, out_path)


def _render_block_diagram(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    nodes = [n for n in (spec.get("nodes") or []) if isinstance(n, dict) and str(n.get("label", "")).strip()]
    if len(nodes) < 3:
        return None
    nodes = nodes[:6]
    fig, ax = _new_canvas(spec.get("title", "Block Diagram"), fig_w=9.4, fig_h=5.0, subtitle=spec.get("subtitle", "Functional system blocks & interactions"))

    # Left input / Center core / Right output if >=3, clean grid otherwise
    cols = min(3, len(nodes))
    rows = math.ceil(len(nodes) / cols)
    x_positions = [19.0, 50.0, 81.0][:cols] if cols == 3 else [30.0, 70.0][:cols]
    y_positions = [35.5, 16.5][:rows] if rows == 2 else [27.0]
    bw = 23.0 if cols == 3 else 28.0
    bh = 12.0 if rows == 2 else 15.0

    positions: dict[str, tuple[float, float]] = {}
    for i, node in enumerate(nodes):
        r, c = divmod(i, cols)
        x, y = x_positions[c], y_positions[r]
        nid = str(node.get("id") or f"b{i+1}")
        positions[nid] = (x, y)
        fc, ec, tc = TIER_PALETTE[i % len(TIER_PALETTE)]
        _draw_box(ax, x, y, bw, bh, node["label"], node.get("note", ""), fc=fc, ec=ec, tc=tc, fontsize=8.3, lw=1.5)

    edges = spec.get("edges") or []
    drawn = 0
    for e in edges:
        if isinstance(e, dict) and str(e.get("from")) in positions and str(e.get("to")) in positions:
            sx, sy = positions[str(e["from"])]
            dx, dy = positions[str(e["to"])]
            if (sx, sy) == (dx, dy):
                continue
            if abs(sy - dy) < 2:
                sgn = 1 if dx > sx else -1
                _draw_arrow(ax, sx + sgn * (bw / 2 + 0.5), sy, dx - sgn * (bw / 2 + 0.5), dy, label=str(e.get("label", "")))
            else:
                sgn = -1 if dy < sy else 1
                _draw_arrow(ax, sx, sy + sgn * (bh / 2 + 0.5), dx, dy - sgn * (bh / 2 + 0.5), label=str(e.get("label", "")), color=SKY)
            drawn += 1
    if drawn == 0:
        keys = list(positions.keys())
        for i in range(len(keys) - 1):
            sx, sy = positions[keys[i]]
            dx, dy = positions[keys[i + 1]]
            if abs(sy - dy) < 2:
                sgn = 1 if dx > sx else -1
                _draw_arrow(ax, sx + sgn * (bw / 2 + 0.5), sy, dx - sgn * (bw / 2 + 0.5), dy)
            else:
                _draw_arrow(ax, sx, sy - bh / 2 - 0.5, dx, dy + bh / 2 + 0.5, color=SKY)
    return _save_fig(fig, out_path)


def _render_dfd(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    nodes = [n for n in (spec.get("nodes") or []) if isinstance(n, dict) and str(n.get("label", "")).strip()]
    if len(nodes) < 3:
        return None
    fig, ax = _new_canvas(spec.get("title", "Data Flow Diagram (DFD)"), fig_w=9.4, fig_h=5.2, subtitle=spec.get("subtitle", "Entities, core processes, and data stores"))

    entities = [n for n in nodes if str(n.get("type", "")).lower() in ("entity", "external", "user", "actor")][:2]
    stores = [n for n in nodes if str(n.get("type", "")).lower() in ("store", "database", "db", "storage")][:2]
    procs = [n for n in nodes if n not in entities and n not in stores][:3]

    if not entities:
        entities = [nodes[0]]
    if not procs:
        procs = nodes[1 : min(4, len(nodes))]
    if not stores and len(nodes) >= 3 and nodes[-1] not in entities and nodes[-1] not in procs:
        stores = [nodes[-1]]

    positions: dict[str, tuple[float, float]] = {}

    # Draw external entities on the left (rectangles)
    for i, ent in enumerate(entities):
        y = 28.0 if len(entities) == 1 else (38.0 - i * 20.0)
        x = 15.0
        positions[str(ent.get("id") or f"e{i}")] = (x, y)
        _draw_box(ax, x, y, 20.0, 10.5, ent["label"], "External Entity", fc="#EFF6FF", ec=NAVY, fontsize=8.0, lw=1.6)

    # Draw processes in center (rounded pill/circles)
    for i, pr in enumerate(procs):
        y = 28.0 if len(procs) == 1 else (40.5 - i * (25.0 / max(1, len(procs) - 1)))
        x = 50.0
        positions[str(pr.get("id") or f"p{i}")] = (x, y)
        circ = FancyBboxPatch((x - 11.5, y - 5.2), 23.0, 10.4, boxstyle="round,pad=0.2,rounding_size=4.5", facecolor="#DBEAFE", edgecolor=PRIMARY, linewidth=1.7, zorder=4)
        ax.add_patch(circ)
        ax.text(x, y + 1.8, f"P{i+1}", ha="center", va="center", fontsize=7.0, fontweight="bold", color=PRIMARY_DARK, zorder=5)
        ax.text(x, y - 1.2, _wrap(pr["label"], width=19, max_lines=2), ha="center", va="center", fontsize=7.7, fontweight="bold", color=NAVY, zorder=5)

    # Draw data stores on the right (open-ended bars)
    for i, st in enumerate(stores):
        y = 28.0 if len(stores) == 1 else (38.0 - i * 20.0)
        x = 84.0
        positions[str(st.get("id") or f"s{i}")] = (x, y)
        ax.add_patch(Rectangle((x - 10.5, y - 4.6), 21.0, 9.2, facecolor=TEAL_SOFT, edgecolor="none", zorder=3))
        ax.plot([x - 10.5, x + 10.5], [y + 4.6, y + 4.6], color=TEAL, linewidth=2.0, zorder=4)
        ax.plot([x - 10.5, x + 10.5], [y - 4.6, y - 4.6], color=TEAL, linewidth=2.0, zorder=4)
        ax.plot([x - 10.5, x - 10.5], [y - 4.6, y + 4.6], color=TEAL, linewidth=2.0, zorder=4)
        ax.text(x, y + 1.3, f"D{i+1}  DATA STORE", ha="center", va="center", fontsize=6.0, fontweight="bold", color=TEAL, zorder=5)
        ax.text(x, y - 1.3, _wrap(st["label"], width=18, max_lines=2), ha="center", va="center", fontsize=7.6, fontweight="bold", color=NAVY, zorder=5)

    # Draw flows
    edges = spec.get("edges") or []
    drawn = 0
    for e in edges:
        if isinstance(e, dict) and str(e.get("from")) in positions and str(e.get("to")) in positions:
            sx, sy = positions[str(e["from"])]
            dx, dy = positions[str(e["to"])]
            if (sx, sy) == (dx, dy):
                continue
            off_s = 11.2 if dx > sx else (-11.2 if dx < sx else 0)
            off_d = -11.2 if dx > sx else (11.2 if dx < sx else 0)
            _draw_arrow(ax, sx + off_s, sy, dx + off_d, dy, label=str(e.get("label", "")), color=PRIMARY if dx >= sx else SKY)
            drawn += 1

    if drawn == 0:
        for ent in entities:
            ex, ey = positions[str(ent.get("id") or f"e{entities.index(ent)}")]
            px, py = positions[str(procs[0].get("id") or "p0")]
            _draw_arrow(ax, ex + 10.6, ey, px - 12.0, py, label="Request / Data")
        for i in range(len(procs) - 1):
            px1, py1 = positions[str(procs[i].get("id") or f"p{i}")]
            px2, py2 = positions[str(procs[i + 1].get("id") or f"p{i+1}")]
            _draw_arrow(ax, px1, py1 - 5.5, px2, py2 + 5.5, color=SKY)
        for st in stores:
            px, py = positions[str(procs[-1].get("id") or f"p{len(procs)-1}")]
            sx, sy = positions[str(st.get("id") or f"s{stores.index(st)}")]
            _draw_arrow(ax, px + 12.0, py, sx - 11.0, sy, label="Read / Write", color=TEAL)

    return _save_fig(fig, out_path)


def _render_er_diagram(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    entities = [e for e in (spec.get("entities") or []) if isinstance(e, dict) and str(e.get("name", "")).strip()]
    if len(entities) < 2:
        return None
    entities = entities[:5]
    relationships = spec.get("relationships") or []

    fig, ax = _new_canvas(spec.get("title", "Entity-Relationship (ER) Diagram"), fig_w=9.6, fig_h=5.6, subtitle=spec.get("subtitle", "Schema entities, attributes, keys & cardinalities"))
    n = len(entities)

    if n <= 3:
        coords = [(17.5, 27.5), (50.0, 27.5), (82.5, 27.5)][:n] if n == 3 else [(26.0, 27.5), (74.0, 27.5)]
        card_w = 24.0
    elif n == 4:
        coords = [(24.0, 36.5), (76.0, 36.5), (24.0, 15.0), (76.0, 15.0)]
        card_w = 27.0
    else:
        coords = [(18.5, 37.5), (50.0, 37.5), (81.5, 37.5), (32.0, 14.5), (68.0, 14.5)]
        card_w = 23.0

    pos_map: dict[str, tuple[float, float, float]] = {}
    for i, ent in enumerate(entities):
        cx, cy = coords[i]
        attrs = [str(a).strip() for a in (ent.get("attributes") or []) if str(a).strip()][:5]
        hdr_h = 4.6
        row_h = 3.0
        card_h = hdr_h + max(2, len(attrs)) * row_h + 1.2
        pos_map[ent["name"].strip().lower()] = (cx, cy, card_h)

        # Card body
        ax.add_patch(FancyBboxPatch((cx - card_w / 2, cy - card_h / 2), card_w, card_h, boxstyle="round,pad=0.1,rounding_size=0.9", facecolor=WHITE, edgecolor=PRIMARY, linewidth=1.35, zorder=3))
        # Header band
        ax.add_patch(FancyBboxPatch((cx - card_w / 2, cy + card_h / 2 - hdr_h), card_w, hdr_h, boxstyle="round,pad=0.1,rounding_size=0.8", facecolor=PRIMARY, linewidth=0, zorder=4))
        ax.add_patch(Rectangle((cx - card_w / 2, cy + card_h / 2 - hdr_h), card_w, hdr_h * 0.45, facecolor=PRIMARY, linewidth=0, zorder=4))
        ax.text(cx, cy + card_h / 2 - hdr_h / 2, _wrap(ent["name"].upper(), width=20, max_lines=1), ha="center", va="center", fontsize=8.0, fontweight="bold", color=WHITE, zorder=5)

        for idx, attr in enumerate(attrs):
            ay = cy + card_h / 2 - hdr_h - 1.8 - idx * row_h
            is_key = attr.upper().startswith(("PK", "FK")) or "ID" in attr.upper()[:5]
            ax.text(
                cx - card_w / 2 + 1.4, ay, _wrap(attr, width=24, max_lines=1),
                ha="left", va="center", fontsize=6.9,
                fontweight="bold" if is_key else "normal",
                color=PRIMARY_DARK if is_key else SLATE, zorder=5,
            )

    for rel in relationships:
        if not isinstance(rel, dict):
            continue
        k1 = str(rel.get("from", "")).strip().lower()
        k2 = str(rel.get("to", "")).strip().lower()
        if k1 in pos_map and k2 in pos_map and k1 != k2:
            x1, y1, h1 = pos_map[k1]
            x2, y2, h2 = pos_map[k2]
            if abs(y1 - y2) < 4:
                sgn = 1 if x2 > x1 else -1
                sx, sy = x1 + sgn * (card_w / 2 + 0.3), y1
                dx, dy = x2 - sgn * (card_w / 2 + 0.3), y2
            else:
                sgn = -1 if y2 < y1 else 1
                sx, sy = x1, y1 + sgn * (h1 / 2 + 0.3)
                dx, dy = x2, y2 - sgn * (h2 / 2 + 0.3)
            card = str(rel.get("cardinality") or rel.get("label") or "1:N")
            ax.plot([sx, dx], [sy, dy], color=SKY, linewidth=1.7, zorder=2)
            mx, my = (sx + dx) / 2, (sy + dy) / 2
            lbl = f"{rel.get('label', '')} ({card})" if rel.get("label") else card
            ax.text(
                mx, my, _wrap(lbl, width=18, max_lines=1),
                ha="center", va="center", fontsize=6.6, fontweight="bold", color=NAVY,
                bbox=dict(boxstyle="round,pad=0.28", facecolor=SKY_TINT, edgecolor=SKY, linewidth=0.9),
                zorder=6,
            )

    return _save_fig(fig, out_path)


def _render_mind_map(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    center = str(spec.get("center") or spec.get("title") or "").strip()
    branches = [b for b in (spec.get("branches") or []) if isinstance(b, dict) and str(b.get("label", "")).strip()]
    if not center or len(branches) < 2:
        return None
    branches = branches[:6]

    fig, ax = _new_canvas(spec.get("title", "Conceptual Mind Map"), fig_w=9.4, fig_h=5.6, subtitle=spec.get("subtitle", "Key themes & interconnected subtopics"))
    cx, cy = 50.0, 26.8
    branch_colors = [PRIMARY, SKY, INDIGO, TEAL, AMBER, "#DC2626"]

    n = len(branches)
    # Symmetrical angles avoiding directly colliding with header band
    angles = [math.radians(90 + (360 / n) * i + (30 if n == 6 else 18)) for i in range(n)]
    rx, ry = 27.5, 16.0

    for i, br in enumerate(branches):
        ang = angles[i]
        bx = cx + math.cos(ang) * rx
        by = cy + math.sin(ang) * ry
        bc = branch_colors[i % len(branch_colors)]

        # Curved connector from center to branch
        arr = FancyArrowPatch((cx, cy), (bx, by), connectionstyle="arc3,rad=0.12", arrowstyle="-", color=bc, linewidth=2.3, alpha=0.85, zorder=2)
        ax.add_patch(arr)

        # Child chips extending slightly outward
        children = [str(c).strip() for c in (br.get("children") or []) if str(c).strip()][:3]
        for j, child in enumerate(children):
            spread = (j - (len(children) - 1) / 2) * 5.4
            side = 1 if bx >= cx else -1
            lx = max(9.5, min(90.5, bx + side * 12.5))
            ly = max(5.2, min(46.0, by + spread))
            ax.plot([bx, lx], [by, ly], color=bc, linewidth=1.1, alpha=0.65, zorder=2)
            ax.text(
                lx, ly, _wrap(child, width=16, max_lines=2),
                ha="center", va="center", fontsize=6.5, color=SLATE,
                bbox=dict(boxstyle="round,pad=0.3", facecolor=WHITE, edgecolor=bc, linewidth=0.9),
                zorder=5,
            )

        _draw_box(ax, bx, by, 17.5, 6.8, br["label"], fc=WHITE, ec=bc, tc=NAVY, fontsize=7.6, lw=1.8, shape="pill", zorder=6)

    # Central hub drawn last so it sits cleanly on top
    _draw_box(ax, cx, cy, 22.0, 10.5, center, fc=NAVY, ec=PRIMARY, tc=WHITE, fontsize=8.8, lw=2.2, shape="pill", zorder=8)
    return _save_fig(fig, out_path)


def _render_conceptual(spec: dict[str, Any], out_path: Path) -> dict[str, Any] | None:
    """Use NetworkX spring/shell layout for conceptual relationship maps."""
    nodes = [n for n in (spec.get("nodes") or []) if isinstance(n, dict) and str(n.get("label", "")).strip()]
    if len(nodes) < 3:
        # Fallback cleanly if branches provided instead of nodes
        if spec.get("branches"):
            return _render_mind_map(spec, out_path)
        return None
    nodes = nodes[:8]
    edges = spec.get("edges") or []

    G = nx.DiGraph()
    for i, node in enumerate(nodes):
        nid = str(node.get("id") or f"c{i+1}")
        G.add_node(nid, label=node["label"], note=node.get("note", ""))

    node_ids = list(G.nodes())
    for e in edges:
        if isinstance(e, dict) and str(e.get("from")) in node_ids and str(e.get("to")) in node_ids and str(e["from"]) != str(e["to"]):
            G.add_edge(str(e["from"]), str(e["to"]), label=str(e.get("label", "")))
    if G.number_of_edges() == 0:
        for i in range(1, len(node_ids)):
            G.add_edge(node_ids[0], node_ids[i], label="")

    fig, ax = _new_canvas(spec.get("title", "Conceptual Framework"), fig_w=9.4, fig_h=5.2, subtitle=spec.get("subtitle", "Connected concepts & relationships"))
    raw_pos = nx.shell_layout(G, nlist=[[node_ids[0]], node_ids[1:]]) if len(node_ids) >= 4 else nx.circular_layout(G)

    positions: dict[str, tuple[float, float]] = {}
    for nid, (px, py) in raw_pos.items():
        positions[nid] = (50.0 + px * 32.0, 26.5 + py * 16.5)

    for u, v, data in G.edges(data=True):
        sx, sy = positions[u]
        dx, dy = positions[v]
        _draw_arrow(ax, sx, sy, dx, dy, color=SKY, lw=1.5, label=data.get("label", ""), zorder=2)

    for i, nid in enumerate(node_ids):
        x, y = positions[nid]
        fc, ec, tc = (NAVY, PRIMARY, WHITE) if i == 0 else TIER_PALETTE[i % len(TIER_PALETTE)]
        _draw_box(ax, x, y, 18.5 if i == 0 else 16.5, 8.8 if i == 0 else 7.6, G.nodes[nid]["label"], fc=fc, ec=ec, tc=tc, fontsize=7.8, lw=1.7, shape="pill", zorder=5)

    return _save_fig(fig, out_path)


RENDERERS = {
    "flowchart": _render_flowchart,
    "process": _render_process,
    "architecture": _render_architecture,
    "block_diagram": _render_block_diagram,
    "dfd": _render_dfd,
    "er_diagram": _render_er_diagram,
    "mind_map": _render_mind_map,
    "conceptual": _render_conceptual,
}


def generate_diagram(spec: dict[str, Any], temp_dir: Path) -> dict[str, Any] | None:
    """
    Render a structured diagram specification to a crisp 200 DPI PNG inside temp_dir.
    Returns visual asset metadata dict, or None if the spec is empty/invalid.
    """
    if not isinstance(spec, dict):
        return None
    raw_type = str(spec.get("type") or "flowchart").strip().lower().replace("-", "_").replace(" ", "_")
    alias_map = {
        "flow": "flowchart",
        "system_architecture": "architecture",
        "layered_architecture": "architecture",
        "block": "block_diagram",
        "data_flow": "dfd",
        "data_flow_diagram": "dfd",
        "er": "er_diagram",
        "entity_relationship": "er_diagram",
        "mindmap": "mind_map",
        "concept_map": "conceptual",
        "workflow": "process",
    }
    dtype = alias_map.get(raw_type, raw_type)
    renderer = RENDERERS.get(dtype, _render_flowchart)

    title = str(spec.get("title") or "").strip()
    if not title:
        return None

    out_path = temp_dir / f"diagram_{dtype}_{uuid.uuid4().hex[:8]}.png"
    try:
        dims = renderer(spec, out_path)
        if not dims or not out_path.exists() or out_path.stat().st_size < 2000:
            return None
        return {
            "kind": "diagram",
            "diagram_type": dtype,
            "path": str(out_path),
            "filename": out_path.name,
            "width": dims["width"],
            "height": dims["height"],
            "title": title,
            "caption": str(spec.get("caption") or f"Figure: {title}").strip(),
            "explanation": str(spec.get("explanation") or "").strip(),
        }
    except Exception:
        plt.close("all")
        return None
