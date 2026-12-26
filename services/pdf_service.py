"""ReportLab & Chromium PDF generation engine with photos, diagrams, charts, tables & Hindi support."""

from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime
from html import escape as html_escape
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    HRFlowable,
    Image as RLImage,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

from services.chart_service import generate_chart
from services.diagram_service import generate_diagram
from services.image_service import fetch_relevant_photo

# Executive White / Navy / Light-Blue Palette
NAVY = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
PRIMARY = colors.HexColor("#2563EB")
PRIMARY_DARK = colors.HexColor("#1D4ED8")
SKY = colors.HexColor("#0EA5E9")
SKY_SOFT = colors.HexColor("#EFF6FF")
SKY_TINT = colors.HexColor("#E0F2FE")
ROW_ALT = colors.HexColor("#F8FBFF")
BORDER_LIGHT = colors.HexColor("#CBD5E1")
BORDER_BLUE = colors.HexColor("#BFDBFE")
CALLOUT_BG = colors.HexColor("#F8FBFF")
EXAMPLE_BG = colors.HexColor("#F0F9FF")
TAKEAWAY_BG = colors.HexColor("#EFF6FF")
WHITE = colors.white

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "generated_pdfs"
ASSETS_ROOT = OUTPUT_DIR / "assets"

_REGISTERED_FONTS: dict[str, tuple[str, str]] = {}


def _register_font_pair(language: str) -> tuple[str, str]:
    """Register and return (regular_font_name, bold_font_name) suitable for the language."""
    cache_key = "hindi" if language == "Hindi" else "latin"
    if cache_key in _REGISTERED_FONTS:
        return _REGISTERED_FONTS[cache_key]

    project_fonts = Path(__file__).resolve().parent.parent / "static" / "fonts"
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

    if cache_key == "hindi":
        candidates = [
            (project_fonts / "NotoSansDevanagari-Regular.ttf", project_fonts / "NotoSansDevanagari-Bold.ttf", None, None),
            (win_fonts / "Nirmala.ttc", win_fonts / "Nirmala.ttc", 0, 1),
            (win_fonts / "mangal.ttf", win_fonts / "mangalb.ttf", None, None),
            (Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
             Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"), None, None),
        ]
        for reg_path, bold_path, reg_idx, bold_idx in candidates:
            if reg_path.exists():
                reg_name = "IPC_Hindi"
                bold_name = "IPC_HindiBold"
                try:
                    pdfmetrics.registerFont(TTFont(reg_name, str(reg_path), **({"subfontIndex": reg_idx} if reg_idx is not None else {})))
                    if bold_path.exists():
                        pdfmetrics.registerFont(TTFont(bold_name, str(bold_path), **({"subfontIndex": bold_idx} if bold_idx is not None else {})))
                    else:
                        bold_name = reg_name
                    pdfmetrics.registerFontFamily(reg_name, normal=reg_name, bold=bold_name, italic=reg_name, boldItalic=bold_name)
                    _REGISTERED_FONTS[cache_key] = (reg_name, bold_name)
                    return reg_name, bold_name
                except Exception:
                    continue
        _REGISTERED_FONTS[cache_key] = ("Helvetica", "Helvetica-Bold")
        return "Helvetica", "Helvetica-Bold"

    latin_candidates = [
        (win_fonts / "segoeui.ttf", win_fonts / "segoeuib.ttf"),
        (win_fonts / "arial.ttf", win_fonts / "arialbd.ttf"),
        (Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
         Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
    ]
    for reg_path, bold_path in latin_candidates:
        if reg_path.exists() and bold_path.exists():
            reg_name = "IPC_Sans"
            bold_name = "IPC_SansBold"
            try:
                pdfmetrics.registerFont(TTFont(reg_name, str(reg_path)))
                pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
                pdfmetrics.registerFontFamily(reg_name, normal=reg_name, bold=bold_name, italic=reg_name, boldItalic=bold_name)
                _REGISTERED_FONTS[cache_key] = (reg_name, bold_name)
                return reg_name, bold_name
            except Exception:
                continue

    _REGISTERED_FONTS[cache_key] = ("Helvetica", "Helvetica-Bold")
    return "Helvetica", "Helvetica-Bold"


def _safe(text: Any) -> str:
    return escape(str(text or "")).replace("\n", "<br/>")


def _sanitize_slug(title: str, language: str = "English") -> str:
    slug = re.sub(r"[^\w\s-]", "", title, flags=re.UNICODE).strip()
    slug = re.sub(r"[-\s]+", "_", slug)
    slug = re.sub(r"[^A-Za-z0-9_-]", "", slug).strip("_-")
    if not slug:
        return "hindi_document" if language == "Hindi" else "paperpilot_document"
    return slug[:48].strip("_-") or "paperpilot_document"


def _find_chromium_binary() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        shutil.which("msedge"),
        shutil.which("chromium"),
        shutil.which("google-chrome"),
    ]
    for path in candidates:
        if path and Path(path).exists():
            return str(path)
    return None


def _count_pdf_pages(pdf_path: Path) -> int:
    try:
        raw = pdf_path.read_bytes()
        matches = re.findall(rb"/Type\s*/Page\b(?!s)", raw)
        return max(1, len(matches))
    except OSError:
        return 1


def _img_to_data_uri(path_str: str) -> str:
    p = Path(path_str)
    if not p.exists():
        return ""
    ext = p.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _persist_preview_asset(src_path: str, asset_dir_path: Path) -> str | None:
    """Copy a rendered visual asset into generated_pdfs/assets/<id>/ for dashboard preview."""
    src = Path(src_path)
    if not src.exists():
        return None
    asset_dir_path.mkdir(parents=True, exist_ok=True)
    dest = asset_dir_path / src.name
    shutil.copy2(src, dest)
    return dest.name


def _prepare_visual_assets(
    meta: dict[str, Any],
    content: dict[str, Any],
    temp_dir: Path,
    asset_dir_name: str,
    assets_root: Path = ASSETS_ROOT,
) -> tuple[dict[str, Any], dict[int, list[dict[str, Any]]], dict[str, Any]]:
    """
    Fetch photographs, render diagrams & charts into temp_dir, and persist preview copies.
    Returns (cover_photo_asset_or_None, section_assets_map, visual_summary_dict).
    """
    is_hindi = meta.get("language") == "Hindi"
    fig_word = "चित्र" if is_hindi else "Figure"
    tbl_word = "तालिका" if is_hindi else "Table"

    asset_dir_path = assets_root / asset_dir_name
    used_urls: set[str] = set()
    cover_asset: dict[str, Any] | None = None
    section_assets: dict[int, list[dict[str, Any]]] = {}
    summary_items: list[dict[str, Any]] = []
    credits: list[dict[str, str]] = []

    fig_counter = 0
    table_counter = 0
    photos_count = 0
    diagrams_count = 0
    charts_count = 0

    def _register_asset(asset: dict[str, Any], chapter_title: str) -> dict[str, Any]:
        nonlocal fig_counter, photos_count, diagrams_count, charts_count
        fig_counter += 1
        asset["figure_label"] = f"{fig_word} {fig_counter}"
        saved_name = _persist_preview_asset(asset["path"], asset_dir_path)
        asset["saved_filename"] = saved_name or ""

        if asset["kind"] == "photo":
            photos_count += 1
            credits.append(
                {
                    "figure": asset["figure_label"],
                    "title": asset.get("caption", ""),
                    "author": asset.get("author", "Unknown"),
                    "source": asset.get("source_name", "Wikimedia Commons"),
                    "license": asset.get("license", "Open License"),
                    "url": asset.get("source_url", ""),
                }
            )
        elif asset["kind"] == "diagram":
            diagrams_count += 1
        elif asset["kind"] == "chart":
            charts_count += 1

        summary_items.append(
            {
                "kind": asset["kind"],
                "subtype": asset.get("diagram_type") or asset.get("chart_type") or "photograph",
                "figure_label": asset["figure_label"],
                "chapter": chapter_title,
                "title": asset.get("title") or asset.get("caption") or asset["figure_label"],
                "caption": asset.get("caption", ""),
                "explanation": asset.get("explanation", ""),
                "credit": asset.get("credit", ""),
                "source_url": asset.get("source_url", ""),
                "asset_filename": saved_name or "",
                "is_illustrative": bool(asset.get("is_illustrative", False)),
            }
        )
        return asset

    # Optional cover photograph (kept separate from chapter figure numbering when used as hero banner)
    if meta.get("include_images", True) and content.get("cover_photo"):
        c_asset = fetch_relevant_photo(content["cover_photo"], temp_dir, used_urls=used_urls)
        if c_asset:
            c_asset["figure_label"] = "Cover"
            saved_name = _persist_preview_asset(c_asset["path"], asset_dir_path)
            c_asset["saved_filename"] = saved_name or ""
            cover_asset = c_asset
            photos_count += 1
            credits.append(
                {
                    "figure": "Cover",
                    "title": c_asset.get("caption", ""),
                    "author": c_asset.get("author", "Unknown"),
                    "source": c_asset.get("source_name", "Wikimedia Commons"),
                    "license": c_asset.get("license", "Open License"),
                    "url": c_asset.get("source_url", ""),
                }
            )
            summary_items.append(
                {
                    "kind": "photo",
                    "subtype": "cover",
                    "figure_label": "Cover",
                    "chapter": "Cover Page",
                    "title": c_asset.get("caption", "Cover Photo"),
                    "caption": c_asset.get("caption", ""),
                    "explanation": c_asset.get("explanation", ""),
                    "credit": c_asset.get("credit", ""),
                    "source_url": c_asset.get("source_url", ""),
                    "asset_filename": saved_name or "",
                    "is_illustrative": False,
                }
            )

    for idx, sec in enumerate(content.get("sections", [])):
        sec_title = sec.get("heading", f"Chapter {idx + 1}")
        items: list[dict[str, Any]] = []

        if meta.get("include_images", True) and sec.get("photo"):
            photo_asset = fetch_relevant_photo(sec["photo"], temp_dir, used_urls=used_urls)
            if photo_asset:
                items.append(_register_asset(photo_asset, sec_title))

        if meta.get("include_diagrams", True) and sec.get("diagram"):
            diag_asset = generate_diagram(sec["diagram"], temp_dir)
            if diag_asset:
                items.append(_register_asset(diag_asset, sec_title))

        if meta.get("include_charts", True) and sec.get("chart"):
            chart_asset = generate_chart(sec["chart"], temp_dir)
            if chart_asset:
                items.append(_register_asset(chart_asset, sec_title))

        if sec.get("table"):
            table_counter += 1
            tbl = sec["table"]
            items.append(
                {
                    "kind": "table",
                    "figure_label": f"{tbl_word} {table_counter}",
                    "table": tbl,
                }
            )
            summary_items.append(
                {
                    "kind": "table",
                    "subtype": "comparison_table",
                    "figure_label": f"{tbl_word} {table_counter}",
                    "chapter": sec_title,
                    "title": tbl.get("title", "Table"),
                    "caption": tbl.get("caption", ""),
                    "explanation": tbl.get("explanation", ""),
                    "credit": "",
                    "source_url": "",
                    "asset_filename": "",
                    "is_illustrative": False,
                }
            )

        section_assets[idx] = items

    visual_summary = {
        "asset_dir": asset_dir_name if (asset_dir_path.exists() and any(asset_dir_path.iterdir())) else "",
        "photos_count": photos_count,
        "diagrams_count": diagrams_count,
        "charts_count": charts_count,
        "tables_count": table_counter,
        "total_visuals": photos_count + diagrams_count + charts_count + table_counter,
        "credits": credits,
        "items": summary_items,
    }
    return cover_asset, section_assets, visual_summary


def _labels(language: str) -> dict[str, str]:
    if language == "Hindi":
        return {
            "toc": "विषय-सूची",
            "intro": "परिचय",
            "conclusion": "निष्कर्ष",
            "takeaways": "मुख्य निष्कर्ष एवं बिंदु",
            "references": "संदर्भ एवं पठन सामग्री",
            "credits": "चित्र स्रोत एवं आभार",
            "exec_summary": "कार्यकारी सारांश",
            "example": "उदाहरण",
            "note": "मुख्य सार:",
            "author": "लेखक / छात्र",
            "institution": "संस्थान",
            "doc_type": "दस्तावेज़ प्रकार",
            "language": "भाषा",
            "date": "दिनांक",
            "reading_time": "अनुमानित पठन समय",
            "topic": "विषय",
            "illustrative_note": "नोट: यह चार्ट शैक्षिक एवं उदाहरणात्मक मान दर्शाता है।",
            "footer_brand": "PaperPilot Studio  •  AI-संचालित दृश्य दस्तावेज़",
            "page_of": "पृष्ठ {page} / {total}",
        }
    return {
        "toc": "Table of Contents",
        "intro": "Introduction",
        "conclusion": "Conclusion",
        "takeaways": "Key Takeaways",
        "references": "References & Further Reading",
        "credits": "Image Credits & Visual Attributions",
        "exec_summary": "EXECUTIVE SUMMARY",
        "example": "EXAMPLE",
        "note": "Chapter Summary:",
        "author": "Author",
        "institution": "Institution",
        "doc_type": "Document Type",
        "language": "Language",
        "date": "Date",
        "reading_time": "Reading Time",
        "topic": "TOPIC FOCUS",
        "illustrative_note": "Note: Values shown are illustrative educational estimates.",
        "footer_brand": "PaperPilot Studio  •  AI Visual Document Engine",
        "page_of": "Page {page} of {total}",
    }


def _build_hindi_html(
    meta: dict[str, Any],
    content: dict[str, Any],
    date_str: str,
    cover_asset: dict[str, Any] | None,
    section_assets: dict[int, list[dict[str, Any]]],
    credits: list[dict[str, str]],
) -> str:
    """Render an executive HTML document with proper Devanagari shaping and embedded base64 visuals."""
    labels = _labels("Hindi")
    include_toc = bool(meta.get("include_toc", True))
    title = html_escape(meta["title"])
    subtitle = html_escape(content.get("subtitle", ""))
    topic = html_escape(meta["topic"])
    doc_type = html_escape(meta["doc_type"])
    exec_summary = html_escape(content.get("executive_summary", ""))
    author = html_escape(meta.get("author") or "—")
    institution = html_escape(meta.get("institution") or "—")
    reading_time = html_escape(content.get("estimated_reading_time") or "6–8 मिनट")

    cover_photo_html = ""
    if cover_asset and cover_asset.get("path"):
        uri = _img_to_data_uri(cover_asset["path"])
        if uri:
            cover_photo_html = (
                f'<div class="cover-photo-wrap">'
                f'<img src="{uri}" alt="Cover" />'
                f'<div class="cover-photo-credit">{html_escape(cover_asset.get("credit", ""))}</div>'
                f'</div>'
            )

    toc_rows: list[str] = []
    sec_num = 1
    toc_rows.append(f'<div class="toc-l0"><span>{sec_num}. {html_escape(labels["intro"])}</span><span class="toc-tag">परिचय</span></div>')
    for sec in content.get("sections", []):
        sec_num += 1
        toc_rows.append(f'<div class="toc-l0"><span>{sec_num}. {html_escape(sec["heading"])}</span><span class="toc-tag">अध्याय {sec_num:02d}</span></div>')
        for sub_idx, sub in enumerate(sec.get("subsections", []), start=1):
            toc_rows.append(f'<div class="toc-l1">{sec_num}.{sub_idx} {html_escape(sub["subheading"])}</div>')
    sec_num += 1
    toc_rows.append(f'<div class="toc-l0"><span>{sec_num}. {html_escape(labels["conclusion"])}</span><span class="toc-tag">सारांश</span></div>')
    if content.get("references"):
        sec_num += 1
        toc_rows.append(f'<div class="toc-l0"><span>{sec_num}. {html_escape(labels["references"])}</span><span class="toc-tag">संदर्भ</span></div>')
    if credits:
        sec_num += 1
        toc_rows.append(f'<div class="toc-l0"><span>{sec_num}. {html_escape(labels["credits"])}</span><span class="toc-tag">आभार</span></div>')

    body_parts: list[str] = []
    sec_num = 1
    body_parts.append(f'<h2>{sec_num}. {html_escape(labels["intro"])}</h2>')
    for idx, para in enumerate(content.get("introduction", [])):
        body_parts.append(f'<p class="{"lead" if idx == 0 else "body"}">{html_escape(para)}</p>')

    for idx, sec in enumerate(content.get("sections", [])):
        sec_num += 1
        body_parts.append(f'<div class="kicker">अध्याय {sec_num:02d}</div>')
        body_parts.append(f'<h2>{sec_num}. {html_escape(sec["heading"])}</h2>')
        if sec.get("overview"):
            body_parts.append(f'<p class="lead">{html_escape(sec["overview"])}</p>')

        for sub_idx, sub in enumerate(sec.get("subsections", []), start=1):
            body_parts.append('<div class="subsec">')
            body_parts.append(f'<h3>{sec_num}.{sub_idx} {html_escape(sub["subheading"])}</h3>')
            if sub.get("explanation"):
                body_parts.append(f'<p class="body">{html_escape(sub["explanation"])}</p>')
            kps = sub.get("key_points", [])
            if kps:
                body_parts.append(f'<ul class="bullets">{"".join(f"<li>{html_escape(kp)}</li>" for kp in kps)}</ul>')
            ex = sub.get("example")
            if isinstance(ex, dict) and ex.get("content"):
                body_parts.append(
                    f'<div class="example-box">'
                    f'<div class="callout-label">{html_escape(labels["example"])}</div>'
                    f'<div class="callout-title">{html_escape(ex.get("title", labels["example"]))}</div>'
                    f'<div class="callout-body">{html_escape(ex["content"])}</div>'
                    f'</div>'
                )
            body_parts.append("</div>")

        # Embed section visuals (photos, diagrams, charts, tables)
        for v in section_assets.get(idx, []):
            if v["kind"] == "table":
                tbl = v["table"]
                ths = "".join(f"<th>{html_escape(h)}</th>" for h in tbl["headers"])
                trs = "".join(
                    "<tr>" + "".join(f"<td>{html_escape(c)}</td>" for c in row) + "</tr>"
                    for row in tbl["rows"]
                )
                body_parts.append(
                    f'<div class="figure-card">'
                    f'<div class="table-card-title">{html_escape(v["figure_label"])}: {html_escape(tbl["title"])}</div>'
                    f'<table class="data-table"><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>'
                    f'<div class="fig-caption"><strong>{html_escape(v["figure_label"])}:</strong> {html_escape(tbl.get("caption") or tbl["title"])}</div>'
                    + (f'<div class="fig-explain">{html_escape(tbl["explanation"])}</div>' if tbl.get("explanation") else "")
                    + '</div>'
                )
            else:
                uri = _img_to_data_uri(v.get("path", ""))
                if not uri:
                    continue
                credit_line = (
                    f'<div class="fig-credit">स्रोत: {html_escape(v["credit"])}</div>'
                    if v.get("credit")
                    else (f'<div class="fig-credit">{html_escape(labels["illustrative_note"])}</div>' if v.get("is_illustrative") else "")
                )
                explain_html = f'<div class="fig-explain">{html_escape(v["explanation"])}</div>' if v.get("explanation") else ""
                body_parts.append(
                    f'<div class="figure-card">'
                    f'<img class="fig-img {v["kind"]}" src="{uri}" alt="{html_escape(v.get("caption", ""))}" />'
                    f'<div class="fig-caption"><strong>{html_escape(v["figure_label"])}:</strong> {html_escape(v.get("caption", ""))}</div>'
                    f'{explain_html}{credit_line}'
                    f'</div>'
                )

        if sec.get("summary_note"):
            body_parts.append(f'<div class="summary-note"><strong>{html_escape(labels["note"])}</strong> {html_escape(sec["summary_note"])}</div>')

    sec_num += 1
    body_parts.append(f'<h2>{sec_num}. {html_escape(labels["conclusion"])}</h2>')
    for para in content.get("conclusion", []):
        body_parts.append(f'<p class="body">{html_escape(para)}</p>')

    takeaways = content.get("key_takeaways", [])
    if takeaways:
        items = "".join(f"<li>{html_escape(tk)}</li>" for tk in takeaways)
        body_parts.append(
            f'<div class="takeaways-box"><div class="callout-label">{html_escape(labels["takeaways"])}</div><ol>{items}</ol></div>'
        )

    refs = content.get("references", [])
    if refs:
        sec_num += 1
        body_parts.append(f'<h2>{sec_num}. {html_escape(labels["references"])}</h2>')
        body_parts.append("".join(f'<p class="ref-item"><strong>[{i}]</strong>&nbsp;&nbsp;{html_escape(r)}</p>' for i, r in enumerate(refs, start=1)))

    if credits:
        sec_num += 1
        body_parts.append(f'<h2>{sec_num}. {html_escape(labels["credits"])}</h2>')
        body_parts.append(
            "".join(
                f'<p class="ref-item"><strong>{html_escape(c["figure"])}:</strong> {html_escape(c["title"])} — '
                f'{html_escape(c["author"])} ({html_escape(c["source"])}, {html_escape(c["license"])})</p>'
                for c in credits
            )
        )

    toc_html = (
        f'<section class="toc-page"><h1 class="toc-heading">{html_escape(labels["toc"])}</h1><div class="toc-rule"></div>{"".join(toc_rows)}</section>'
        if include_toc
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="hi">
<head>
<meta charset="UTF-8">
<style>
  @page {{
    size: A4;
    margin: 22mm 18mm 20mm 18mm;
    @top-left {{
      content: "{title[:52]}";
      font-family: "Nirmala UI", "Segoe UI", sans-serif;
      font-size: 8.2pt; font-weight: 700; color: #0F172A;
      border-bottom: 0.8pt solid #BFDBFE; padding-bottom: 4pt; margin-bottom: 6pt;
    }}
    @top-right {{
      content: "{doc_type.upper()}";
      font-family: "Nirmala UI", "Segoe UI", sans-serif;
      font-size: 7.8pt; color: #2563EB;
      border-bottom: 0.8pt solid #BFDBFE; padding-bottom: 4pt; margin-bottom: 6pt;
    }}
    @bottom-left {{
      content: "PaperPilot Studio  •  AI दृश्य दस्तावेज़";
      font-family: "Nirmala UI", "Segoe UI", sans-serif;
      font-size: 7.8pt; color: #64748B;
      border-top: 0.6pt solid #CBD5E1; padding-top: 4pt;
    }}
    @bottom-right {{
      content: "पृष्ठ " counter(page) " / " counter(pages);
      font-family: "Nirmala UI", "Segoe UI", sans-serif;
      font-size: 8pt; font-weight: 700; color: #334155;
      border-top: 0.6pt solid #CBD5E1; padding-top: 4pt;
    }}
  }}
  @page :first {{
    margin: 0;
    @top-left {{ content: none; border: none; }}
    @top-right {{ content: none; border: none; }}
    @bottom-left {{ content: none; border: none; }}
    @bottom-right {{ content: none; border: none; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Nirmala UI", "Noto Sans Devanagari", "Segoe UI", sans-serif;
    color: #334155; font-size: 9.8pt; line-height: 1.58; background: #ffffff;
  }}
  .cover {{
    width: 210mm; height: 297mm; position: relative; overflow: hidden;
    page-break-after: always; background: #ffffff; display: flex; flex-direction: column;
  }}
  .cover-left-bar {{ position: absolute; left: 0; top: 0; bottom: 0; width: 5.5mm; background: #0F172A; }}
  .cover-left-sky {{ position: absolute; left: 5.5mm; top: 0; height: 118mm; width: 2mm; background: #2563EB; }}
  .cover-wash {{ position: absolute; top: 0; left: 0; right: 0; height: 118mm; background: #EFF6FF; z-index: 0; }}
  .cover-circle-1 {{ position: absolute; right: -28mm; top: -28mm; width: 95mm; height: 95mm; border-radius: 50%; background: #DBEAFE; z-index: 0; }}
  .cover-circle-2 {{ position: absolute; right: -14mm; top: 40mm; width: 52mm; height: 52mm; border-radius: 50%; background: #E0F2FE; z-index: 0; }}
  .cover-inner {{ position: relative; z-index: 1; padding: 26mm 18mm 18mm 22mm; flex: 1; }}
  .cover-badge {{
    display: inline-block; padding: 5pt 14pt; background: #0F172A; border-radius: 5pt;
    color: #FFFFFF; font-weight: 700; font-size: 8.8pt; margin-bottom: 18pt;
  }}
  .cover-title {{ font-size: 25pt; line-height: 1.28; font-weight: 700; color: #0F172A; margin: 0 0 10pt 0; }}
  .cover-subtitle {{ font-size: 12.2pt; line-height: 1.48; color: #334155; margin: 0 0 14pt 0; }}
  .cover-accent {{ width: 48mm; height: 3pt; background: #2563EB; border-radius: 2pt; margin-bottom: 16pt; }}
  .cover-topic {{ background: #fff; border: 0.8pt solid #BFDBFE; border-left: 3.5pt solid #0EA5E9; padding: 10pt 13pt; margin-bottom: 14pt; }}
  .cover-photo-wrap {{ margin: 0 0 14pt 0; border: 0.8pt solid #BFDBFE; border-radius: 6pt; overflow: hidden; background: #fff; }}
  .cover-photo-wrap img {{ display: block; width: 100%; max-height: 60mm; object-fit: cover; }}
  .cover-photo-credit {{ font-size: 6.8pt; color: #64748B; padding: 3pt 8pt; background: #F8FBFF; text-align: right; }}
  .cover-exec {{ background: #F8FBFF; border: 0.8pt solid #BFDBFE; border-left: 3.2pt solid #2563EB; padding: 10pt 13pt; margin-bottom: 18pt; }}
  .cover-meta {{ width: 100%; border-collapse: collapse; background: #F8FBFF; }}
  .cover-meta td {{ width: 50%; border: 0.6pt solid #BFDBFE; padding: 8pt 11pt; vertical-align: top; }}
  .meta-label {{ font-size: 7.2pt; font-weight: 700; color: #64748B; margin-bottom: 2pt; }}
  .meta-value {{ font-size: 9.4pt; font-weight: 700; color: #0F172A; }}
  .cover-footer {{
    position: relative; z-index: 1; height: 20mm; background: #F8FBFF;
    border-top: 0.8pt solid #BFDBFE; margin-left: 5.5mm; padding: 0 18mm 0 16mm;
    display: flex; align-items: center; justify-content: space-between; font-size: 8pt; color: #64748B;
  }}
  .cover-footer strong {{ color: #0F172A; }}
  .toc-page {{ page-break-after: always; }}
  .toc-heading {{ font-size: 19pt; color: #0F172A; margin: 0 0 8pt 0; }}
  .toc-rule {{ height: 1.8pt; background: #2563EB; margin-bottom: 16pt; }}
  .toc-l0 {{ display: flex; justify-content: space-between; font-size: 10.6pt; font-weight: 700; color: #0F172A; padding: 6pt 0 3pt 0; border-bottom: 0.6pt dotted #CBD5E1; margin-top: 5pt; }}
  .toc-tag {{ font-size: 8pt; color: #2563EB; }}
  .toc-l1 {{ font-size: 9.2pt; color: #475569; padding: 2.5pt 0 2pt 16pt; }}
  .kicker {{ font-size: 7.8pt; font-weight: 700; color: #2563EB; margin-top: 14pt; }}
  h2 {{ font-size: 15pt; color: #0F172A; margin: 4pt 0 8pt 0; padding-bottom: 4pt; border-bottom: 1pt solid #BFDBFE; page-break-after: avoid; }}
  h3 {{ font-size: 11.6pt; color: #1D4ED8; margin: 10pt 0 4pt 0; page-break-after: avoid; }}
  .lead {{ font-size: 10pt; color: #0F172A; margin: 0 0 8pt 0; }}
  .body {{ font-size: 9.7pt; color: #334155; margin: 0 0 6.5pt 0; }}
  .bullets {{ margin: 4pt 0 7pt 16pt; padding: 0; }}
  .bullets li {{ margin-bottom: 3.5pt; font-size: 9.5pt; }}
  .example-box {{ background: #F0F9FF; border: 0.6pt solid #BFDBFE; border-left: 3.2pt solid #0EA5E9; padding: 8pt 11pt; margin: 7pt 0 10pt 0; break-inside: avoid; }}
  .figure-card {{
    background: #FFFFFF; border: 0.8pt solid #BFDBFE; border-radius: 5pt;
    padding: 8pt 10pt; margin: 10pt 0 12pt 0; break-inside: avoid; page-break-inside: avoid;
  }}
  .fig-img {{ display: block; margin: 0 auto 6pt auto; max-width: 100%; max-height: 92mm; object-fit: contain; border-radius: 3pt; }}
  .fig-img.photo {{ max-height: 80mm; }}
  .fig-caption {{ font-size: 8.8pt; color: #0F172A; margin-top: 4pt; }}
  .fig-explain {{ font-size: 8.2pt; color: #475569; margin-top: 2pt; background: #F8FBFF; padding: 4pt 7pt; border-left: 2pt solid #2563EB; }}
  .fig-credit {{ font-size: 7.2pt; color: #64748B; margin-top: 3pt; text-align: right; }}
  .table-card-title {{ font-size: 9.6pt; font-weight: 700; color: #0F172A; margin-bottom: 5pt; }}
  .data-table {{ width: 100%; border-collapse: collapse; font-size: 8.4pt; margin-bottom: 4pt; }}
  .data-table th {{ background: #0F172A; color: #FFFFFF; text-align: left; padding: 5.5pt 7pt; font-weight: 700; }}
  .data-table td {{ padding: 5pt 7pt; border-bottom: 0.5pt solid #CBD5E1; color: #334155; vertical-align: top; }}
  .data-table tr:nth-child(even) td {{ background: #F8FBFF; }}
  .summary-note {{ background: #EFF6FF; border: 0.6pt solid #BFDBFE; padding: 7pt 10pt; margin: 6pt 0 11pt 0; font-size: 9.1pt; color: #0F172A; break-inside: avoid; }}
  .takeaways-box {{ background: #EFF6FF; border: 0.7pt solid #BFDBFE; border-left: 3.5pt solid #0F172A; padding: 10pt 12pt; margin: 10pt 0 14pt 0; break-inside: avoid; }}
  .takeaways-box ol {{ margin: 4pt 0 0 16pt; padding: 0; font-size: 9.4pt; color: #0F172A; }}
  .callout-label {{ font-size: 7.8pt; font-weight: 700; color: #1D4ED8; margin-bottom: 2.5pt; }}
  .callout-title {{ font-size: 9.7pt; font-weight: 700; color: #0F172A; margin-bottom: 2pt; }}
  .callout-body {{ font-size: 9.2pt; color: #334155; }}
  .ref-item {{ font-size: 8.9pt; color: #334155; margin: 0 0 4.5pt 0; }}
</style>
</head>
<body>
  <section class="cover">
    <div class="cover-wash"></div><div class="cover-circle-1"></div><div class="cover-circle-2"></div>
    <div class="cover-left-bar"></div><div class="cover-left-sky"></div>
    <div class="cover-inner">
      <div class="cover-badge">{doc_type}</div>
      <h1 class="cover-title">{title}</h1>
      <p class="cover-subtitle">{subtitle}</p>
      <div class="cover-accent"></div>
      <div class="cover-topic"><div class="callout-label">{html_escape(labels["topic"])}</div><div style="font-size:10.2pt;color:#0F172A;">{topic}</div></div>
      {cover_photo_html}
      <div class="cover-exec"><div class="callout-label">{html_escape(labels["exec_summary"])}</div><div class="callout-body">{exec_summary}</div></div>
      <table class="cover-meta">
        <tr>
          <td><div class="meta-label">{html_escape(labels["author"])}</div><div class="meta-value">{author}</div></td>
          <td><div class="meta-label">{html_escape(labels["institution"])}</div><div class="meta-value">{institution}</div></td>
        </tr>
        <tr>
          <td><div class="meta-label">{html_escape(labels["doc_type"])}</div><div class="meta-value">{doc_type}</div></td>
          <td><div class="meta-label">{html_escape(labels["language"])}</div><div class="meta-value">Hindi (हिंदी)</div></td>
        </tr>
        <tr>
          <td><div class="meta-label">{html_escape(labels["date"])}</div><div class="meta-value">{html_escape(date_str)}</div></td>
          <td><div class="meta-label">{html_escape(labels["reading_time"])}</div><div class="meta-value">{reading_time}</div></td>
        </tr>
      </table>
    </div>
    <div class="cover-footer"><strong>PAPERPILOT STUDIO</strong><span>AI-संचालित दृश्य दस्तावेज़</span></div>
  </section>
  {toc_html}
  <main>{"".join(body_parts)}</main>
</body>
</html>"""


def _generate_hindi_pdf_shaped(
    meta: dict[str, Any],
    content: dict[str, Any],
    filepath: Path,
    date_str: str,
    cover_asset: dict[str, Any] | None,
    section_assets: dict[int, list[dict[str, Any]]],
    credits: list[dict[str, str]],
) -> bool:
    browser = _find_chromium_binary()
    if not browser:
        return False

    html_content = _build_hindi_html(meta, content, date_str, cover_asset, section_assets, credits)
    with tempfile.TemporaryDirectory() as tmp_dir:
        html_path = Path(tmp_dir) / "doc.html"
        profile_dir = Path(tmp_dir) / "profile"
        html_path.write_text(html_content, encoding="utf-8")
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-first-run",
            "--disable-extensions",
            f"--user-data-dir={profile_dir}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={filepath}",
            html_path.as_uri(),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            return proc.returncode == 0 and filepath.exists() and filepath.stat().st_size > 1500
        except Exception:
            return False


def _build_styles(reg_font: str, bold_font: str) -> dict[str, ParagraphStyle]:
    return {
        "toc_title": ParagraphStyle("TOCTitle", fontName=bold_font, fontSize=20, leading=26, textColor=NAVY, spaceAfter=6),
        "toc_l0": ParagraphStyle("TOCL0", fontName=bold_font, fontSize=11, leading=18, textColor=NAVY, spaceBefore=6, spaceAfter=2),
        "toc_l1": ParagraphStyle("TOCL1", fontName=reg_font, fontSize=9.4, leading=14.5, textColor=SLATE, leftIndent=18, spaceBefore=1, spaceAfter=1),
        "h1": ParagraphStyle("SectionH1", fontName=bold_font, fontSize=15.5, leading=21, textColor=NAVY, spaceBefore=12, spaceAfter=5, keepWithNext=True),
        "h1_kicker": ParagraphStyle("SectionKicker", fontName=bold_font, fontSize=8, leading=11, textColor=PRIMARY, spaceBefore=8, spaceAfter=2, keepWithNext=True),
        "h2": ParagraphStyle("SubheadingH2", fontName=bold_font, fontSize=11.8, leading=16, textColor=PRIMARY_DARK, spaceBefore=10, spaceAfter=4, keepWithNext=True),
        "body": ParagraphStyle("BodyIPC", fontName=reg_font, fontSize=9.8, leading=15, textColor=SLATE, alignment=TA_LEFT, spaceAfter=6.5),
        "lead": ParagraphStyle("LeadIPC", fontName=reg_font, fontSize=10.1, leading=15.6, textColor=NAVY, alignment=TA_LEFT, spaceAfter=7.5),
        "bullet": ParagraphStyle("BulletIPC", fontName=reg_font, fontSize=9.5, leading=14, textColor=SLATE, leftIndent=14, firstLineIndent=-9, spaceAfter=3.6),
        "callout_label": ParagraphStyle("CalloutLabel", fontName=bold_font, fontSize=7.8, leading=10.5, textColor=PRIMARY_DARK, spaceAfter=2.5),
        "callout_title": ParagraphStyle("CalloutTitle", fontName=bold_font, fontSize=9.8, leading=13.5, textColor=NAVY, spaceAfter=2.5),
        "callout_body": ParagraphStyle("CalloutBody", fontName=reg_font, fontSize=9.3, leading=13.8, textColor=SLATE),
        "fig_caption": ParagraphStyle("FigCaption", fontName=reg_font, fontSize=8.7, leading=12.5, textColor=NAVY, spaceBefore=4, spaceAfter=2),
        "fig_explain": ParagraphStyle("FigExplain", fontName=reg_font, fontSize=8.2, leading=11.8, textColor=SLATE),
        "fig_credit": ParagraphStyle("FigCredit", fontName=reg_font, fontSize=7.1, leading=10, textColor=MUTED, alignment=TA_LEFT, spaceBefore=2),
        "table_header": ParagraphStyle("TblHdr", fontName=bold_font, fontSize=8.4, leading=11.5, textColor=WHITE),
        "table_cell": ParagraphStyle("TblCell", fontName=reg_font, fontSize=8.3, leading=11.5, textColor=SLATE),
        "summary_note": ParagraphStyle("SummaryNote", fontName=reg_font, fontSize=9.1, leading=13.2, textColor=NAVY),
        "ref_item": ParagraphStyle("RefItem", fontName=reg_font, fontSize=8.9, leading=13.2, textColor=SLATE, leftIndent=16, firstLineIndent=-16, spaceAfter=4.5),
        "cover_badge": ParagraphStyle("CoverBadge", fontName=bold_font, fontSize=8.8, leading=11.5, textColor=WHITE, alignment=TA_CENTER),
        "cover_title": ParagraphStyle("CoverTitle", fontName=bold_font, fontSize=25, leading=31, textColor=NAVY, alignment=TA_LEFT, spaceAfter=8),
        "cover_subtitle": ParagraphStyle("CoverSubtitle", fontName=reg_font, fontSize=12.2, leading=17.5, textColor=SLATE, alignment=TA_LEFT, spaceAfter=10),
        "cover_topic_label": ParagraphStyle("CoverTopicLabel", fontName=bold_font, fontSize=7.6, leading=10, textColor=PRIMARY, spaceAfter=2.5),
        "cover_topic_text": ParagraphStyle("CoverTopicText", fontName=reg_font, fontSize=10.1, leading=14.5, textColor=NAVY),
        "meta_label": ParagraphStyle("MetaLabel", fontName=bold_font, fontSize=7.2, leading=9.5, textColor=MUTED, spaceAfter=1.8),
        "meta_value": ParagraphStyle("MetaValue", fontName=bold_font, fontSize=9.4, leading=12.5, textColor=NAVY),
    }


def _make_numbered_canvas(meta: dict[str, Any], reg_font: str, bold_font: str, labels: dict[str, str]):
    class NumberedCanvas(canvas.Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states: list[dict[str, Any]] = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self._draw_chrome(total_pages)
                super().showPage()
            super().save()

        def _draw_chrome(self, total_pages: int):
            if self._pageNumber == 1:
                return
            width, height = A4
            self.saveState()
            margin_x = 18 * mm

            self.setFillColor(NAVY)
            self.rect(0, height - 3.2 * mm, width, 3.2 * mm, stroke=0, fill=1)
            self.setFillColor(PRIMARY)
            self.rect(0, height - 4.0 * mm, width, 0.8 * mm, stroke=0, fill=1)

            header_title = meta["title"][:54] + ("..." if len(meta["title"]) > 54 else "")
            self.setFont(bold_font, 8.2)
            self.setFillColor(NAVY)
            self.drawString(margin_x, height - 13 * mm, header_title)

            self.setFont(reg_font, 7.6)
            self.setFillColor(PRIMARY)
            self.drawRightString(width - margin_x, height - 13 * mm, meta["doc_type"].upper())

            self.setStrokeColor(BORDER_BLUE)
            self.setLineWidth(0.75)
            self.line(margin_x, height - 16 * mm, width - margin_x, height - 16 * mm)

            self.setStrokeColor(BORDER_LIGHT)
            self.setLineWidth(0.6)
            self.line(margin_x, 15.5 * mm, width - margin_x, 15.5 * mm)

            self.setFont(reg_font, 7.6)
            self.setFillColor(MUTED)
            self.drawString(margin_x, 10.5 * mm, labels["footer_brand"])
            self.setFont(bold_font, 8.0)
            self.setFillColor(SLATE)
            self.drawRightString(width - margin_x, 10.5 * mm, labels["page_of"].format(page=self._pageNumber, total=total_pages))
            self.restoreState()

    return NumberedCanvas


def _draw_cover_background(c: canvas.Canvas, doc: BaseDocTemplate):
    width, height = A4
    c.saveState()
    c.setFillColor(WHITE)
    c.rect(0, 0, width, height, stroke=0, fill=1)
    c.setFillColor(SKY_SOFT)
    c.rect(0, height - 118 * mm, width, 118 * mm, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#DBEAFE"))
    c.circle(width - 18 * mm, height - 18 * mm, 50 * mm, stroke=0, fill=1)
    c.setFillColor(SKY_TINT)
    c.circle(width - 4 * mm, height - 62 * mm, 26 * mm, stroke=0, fill=1)
    c.setFillColor(NAVY)
    c.rect(0, 0, 5.5 * mm, height, stroke=0, fill=1)
    c.setFillColor(PRIMARY)
    c.rect(5.5 * mm, height - 118 * mm, 2.0 * mm, 118 * mm, stroke=0, fill=1)
    c.setFillColor(ROW_ALT)
    c.rect(5.5 * mm, 0, width - 5.5 * mm, 20 * mm, stroke=0, fill=1)
    c.setStrokeColor(BORDER_BLUE)
    c.setLineWidth(0.8)
    c.line(18 * mm, 20 * mm, width - 18 * mm, 20 * mm)
    c.setFillColor(NAVY)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(18 * mm, 9.5 * mm, "PAPERPILOT STUDIO")
    c.setFillColor(MUTED)
    c.setFont("Helvetica", 7.8)
    c.drawRightString(width - 18 * mm, 9.5 * mm, "AI-Powered Visual Document Generation")
    c.restoreState()


class _BookmarkDocTemplate(BaseDocTemplate):
    def __init__(self, filename: str, **kwargs):
        super().__init__(filename, **kwargs)
        self.page_count = 0

    def afterFlowable(self, flowable):
        level = getattr(flowable, "_toc_level", None)
        toc_text = getattr(flowable, "_toc_text", None)
        if level is not None and toc_text:
            key = getattr(flowable, "_toc_key", f"bm_{abs(hash(toc_text))}_{self.page}")
            self.canv.bookmarkPage(key)
            self.notify("TOCEntry", (level, toc_text, self.page, key))

    def handle_pageEnd(self):
        self.page_count = max(self.page_count, self.page)
        super().handle_pageEnd()


def _tag_toc(paragraph: Paragraph, level: int, display_text: str, key: str) -> Paragraph:
    paragraph._toc_level = level  # type: ignore[attr-defined]
    paragraph._toc_text = display_text  # type: ignore[attr-defined]
    paragraph._toc_key = key  # type: ignore[attr-defined]
    return paragraph


def _build_callout_box(title: str, body: str, label: str, styles: dict[str, ParagraphStyle], bg_color: colors.Color, accent_color: colors.Color, content_width: float) -> Table:
    inner: list[Any] = [Paragraph(_safe(label), styles["callout_label"])]
    if title:
        inner.append(Paragraph(_safe(title), styles["callout_title"]))
    inner.append(Paragraph(_safe(body), styles["callout_body"]))
    tbl = Table([[inner]], colWidths=[content_width])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), bg_color),
                ("LINEBEFORE", (0, 0), (0, -1), 3.2, accent_color),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER_BLUE),
                ("LEFTPADDING", (0, 0), (-1, -1), 11),
                ("RIGHTPADDING", (0, 0), (-1, -1), 11),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    return tbl


def _scaled_rl_image(path_str: str, max_w: float, max_h: float) -> RLImage | None:
    p = Path(path_str)
    if not p.exists():
        return None
    try:
        from PIL import Image as PILImage
        with PILImage.open(p) as im:
            iw, ih = im.width, im.height
        if iw <= 0 or ih <= 0:
            return None
        scale = min(max_w / iw, max_h / ih)
        return RLImage(str(p), width=iw * scale, height=ih * scale)
    except Exception:
        return None


def _build_figure_card(asset: dict[str, Any], styles: dict[str, ParagraphStyle], labels: dict[str, str], content_width: float) -> KeepTogether | None:
    """Wrap an embedded photograph, diagram, or chart with caption, explanation & attribution."""
    inner_w = content_width - 18
    max_h = 74 * mm if asset["kind"] == "photo" else (98 * mm if asset["kind"] == "diagram" else 84 * mm)
    rl_img = _scaled_rl_image(asset.get("path", ""), max_w=inner_w, max_h=max_h)
    if rl_img is None:
        return None
    rl_img.hAlign = "CENTER"

    items: list[Any] = [rl_img]
    caption_text = f"<b>{_safe(asset['figure_label'])}:</b> {_safe(asset.get('caption', ''))}"
    items.append(Paragraph(caption_text, styles["fig_caption"]))

    if asset.get("explanation"):
        explain_tbl = Table([[Paragraph(_safe(asset["explanation"]), styles["fig_explain"])]], colWidths=[inner_w])
        explain_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), ROW_ALT),
                    ("LINEBEFORE", (0, 0), (0, -1), 2.2, PRIMARY),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        items.append(Spacer(1, 1.5 * mm))
        items.append(explain_tbl)

    if asset.get("credit"):
        items.append(Paragraph(f"Source: {_safe(asset['credit'])}", styles["fig_credit"]))
    elif asset.get("is_illustrative"):
        items.append(Paragraph(_safe(labels["illustrative_note"]), styles["fig_credit"]))

    card = Table([[items]], colWidths=[content_width])
    card.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                ("BOX", (0, 0), (-1, -1), 0.75, BORDER_BLUE),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ]
        )
    )
    return KeepTogether([Spacer(1, 3 * mm), card, Spacer(1, 4 * mm)])


def _build_data_table_card(figure_label: str, tbl_spec: dict[str, Any], styles: dict[str, ParagraphStyle], content_width: float) -> KeepTogether:
    headers = tbl_spec.get("headers") or []
    rows = tbl_spec.get("rows") or []
    col_w = content_width / max(1, len(headers))

    data = [[Paragraph(_safe(h), styles["table_header"]) for h in headers]]
    for row in rows:
        data.append([Paragraph(_safe(c), styles["table_cell"]) for c in row])

    data_tbl = Table(data, colWidths=[col_w] * len(headers), repeatRows=1)
    ts = [
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("GRID", (0, 0), (-1, -1), 0.45, BORDER_LIGHT),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
    ]
    for r_idx in range(1, len(data)):
        if r_idx % 2 == 0:
            ts.append(("BACKGROUND", (0, r_idx), (-1, r_idx), ROW_ALT))
    data_tbl.setStyle(TableStyle(ts))

    elems: list[Any] = [
        Paragraph(f"<b>{_safe(figure_label)}: {_safe(tbl_spec.get('title', 'Table'))}</b>", styles["callout_title"]),
        Spacer(1, 1.5 * mm),
        data_tbl,
    ]
    if tbl_spec.get("caption"):
        elems.append(Paragraph(f"<b>{_safe(figure_label)}:</b> {_safe(tbl_spec['caption'])}", styles["fig_caption"]))
    if tbl_spec.get("explanation"):
        elems.append(Paragraph(_safe(tbl_spec["explanation"]), styles["fig_explain"]))
    return KeepTogether([Spacer(1, 3 * mm), *elems, Spacer(1, 4 * mm)])


def generate_pdf(
    meta: dict[str, Any],
    content: dict[str, Any],
    output_dir: Path = OUTPUT_DIR,
) -> dict[str, Any]:
    """
    Generate a visually rich, publication-grade PDF (photos, diagrams, charts, tables, TOC).
    Temporary download/render folders are always cleaned up after compilation.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    language = meta.get("language", "English")
    reg_font, bold_font = _register_font_pair(language)
    labels = _labels(language)
    styles = _build_styles(reg_font, bold_font)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = _sanitize_slug(meta["title"], language)
    filename = f"{slug}_{timestamp}.pdf"
    filepath = output_dir / filename
    date_str = datetime.now().strftime("%B %d, %Y")
    asset_dir_name = f"{slug}_{timestamp}_{uuid.uuid4().hex[:6]}"

    with tempfile.TemporaryDirectory(prefix="paperpilot_assets_") as tmp_dir_str:
        temp_dir = Path(tmp_dir_str)
        cover_asset, section_assets, visual_summary = _prepare_visual_assets(
            meta,
            content,
            temp_dir=temp_dir,
            asset_dir_name=asset_dir_name,
            assets_root=output_dir / "assets",
        )

        # For Hindi (Devanagari), use OpenType-shaped rendering via headless Edge/Chrome
        if language == "Hindi" and _generate_hindi_pdf_shaped(
            meta, content, filepath, date_str, cover_asset, section_assets, visual_summary["credits"]
        ):
            file_size = filepath.stat().st_size if filepath.exists() else 0
            return {
                "filename": filename,
                "filepath": str(filepath),
                "page_count": _count_pdf_pages(filepath),
                "file_size_bytes": file_size,
                "visual_summary": visual_summary,
            }

        width, height = A4
        margin_x = 18 * mm
        content_width = width - 2 * margin_x

        doc = _BookmarkDocTemplate(
            str(filepath),
            pagesize=A4,
            title=meta["title"],
            author=meta.get("author") or "PaperPilot Studio",
            subject=meta["topic"],
            creator="PaperPilot Studio",
        )

        cover_frame = Frame(
            margin_x + 4 * mm, 24 * mm, content_width - 4 * mm, height - 44 * mm,
            leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="cover_frame",
        )
        body_frame = Frame(
            margin_x, 20 * mm, content_width, height - 41 * mm,
            leftPadding=0, rightPadding=0, topPadding=2 * mm, bottomPadding=0, id="body_frame",
        )
        doc.addPageTemplates(
            [
                PageTemplate(id="Cover", frames=[cover_frame], onPage=_draw_cover_background),
                PageTemplate(id="Content", frames=[body_frame]),
            ]
        )

        story: list[Any] = []
        include_toc = bool(meta.get("include_toc", True))

        # ── COVER PAGE ──────────────────────────────────────────
        story.append(Spacer(1, 10 * mm))
        badge_tbl = Table(
            [[Paragraph(_safe(meta["doc_type"].upper()), styles["cover_badge"])]],
            colWidths=[min(190, max(108, len(meta["doc_type"]) * 8.5 + 36))],
        )
        badge_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), NAVY),
                    ("ROUNDEDCORNERS", [4, 4, 4, 4]),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 11),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 11),
                ]
            )
        )
        badge_tbl.hAlign = "LEFT"
        story.append(badge_tbl)
        story.append(Spacer(1, 7 * mm))

        story.append(Paragraph(_safe(meta["title"]), styles["cover_title"]))
        story.append(Paragraph(_safe(content.get("subtitle", "")), styles["cover_subtitle"]))
        story.append(HRFlowable(width="28%", thickness=2.8, color=PRIMARY, spaceAfter=10, hAlign="LEFT"))

        topic_card = Table(
            [[[Paragraph(_safe(labels["topic"]), styles["cover_topic_label"]), Paragraph(_safe(meta["topic"]), styles["cover_topic_text"])]]],
            colWidths=[content_width - 4 * mm],
        )
        topic_card.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                    ("BOX", (0, 0), (-1, -1), 0.75, BORDER_BLUE),
                    ("LINEBEFORE", (0, 0), (0, -1), 3.4, SKY),
                    ("LEFTPADDING", (0, 0), (-1, -1), 12),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(topic_card)
        story.append(Spacer(1, 6 * mm))

        # Cover photograph if retrieved
        if cover_asset and cover_asset.get("path"):
            cover_img = _scaled_rl_image(cover_asset["path"], max_w=content_width - 8 * mm, max_h=56 * mm)
            if cover_img is not None:
                cover_img.hAlign = "CENTER"
                hero_card = Table(
                    [[[cover_img, Paragraph(_safe(cover_asset.get("credit", "")), styles["fig_credit"])]]],
                    colWidths=[content_width - 4 * mm],
                )
                hero_card.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                            ("BOX", (0, 0), (-1, -1), 0.75, BORDER_BLUE),
                            ("LEFTPADDING", (0, 0), (-1, -1), 6),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                            ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ]
                    )
                )
                story.append(hero_card)
                story.append(Spacer(1, 6 * mm))

        exec_box = _build_callout_box(
            title="",
            body=content.get("executive_summary", ""),
            label=labels["exec_summary"],
            styles=styles,
            bg_color=CALLOUT_BG,
            accent_color=PRIMARY,
            content_width=content_width - 4 * mm,
        )
        story.append(exec_box)
        story.append(Spacer(1, 7 * mm))

        author_val = meta.get("author") or ("—" if language == "Hindi" else "Prepared with PaperPilot AI")
        institution_val = meta.get("institution") or ("—" if language == "Hindi" else "PaperPilot Studio")
        reading_val = content.get("estimated_reading_time") or "6–8 min read"

        meta_rows = [
            [
                [Paragraph(_safe(labels["author"].upper()), styles["meta_label"]), Paragraph(_safe(author_val), styles["meta_value"])],
                [Paragraph(_safe(labels["institution"].upper()), styles["meta_label"]), Paragraph(_safe(institution_val), styles["meta_value"])],
            ],
            [
                [Paragraph(_safe(labels["doc_type"].upper()), styles["meta_label"]), Paragraph(_safe(meta["doc_type"]), styles["meta_value"])],
                [Paragraph(_safe(labels["language"].upper()), styles["meta_label"]), Paragraph(_safe(language), styles["meta_value"])],
            ],
            [
                [Paragraph(_safe(labels["date"].upper()), styles["meta_label"]), Paragraph(_safe(date_str), styles["meta_value"])],
                [Paragraph(_safe(labels["reading_time"].upper()), styles["meta_label"]), Paragraph(_safe(reading_val), styles["meta_value"])],
            ],
        ]
        meta_tbl = Table(meta_rows, colWidths=[(content_width - 4 * mm) / 2] * 2)
        meta_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), ROW_ALT),
                    ("GRID", (0, 0), (-1, -1), 0.6, BORDER_BLUE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 11),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 11),
                    ("TOPPADDING", (0, 0), (-1, -1), 7.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7.5),
                ]
            )
        )
        story.append(meta_tbl)

        story.append(NextPageTemplate("Content"))
        story.append(PageBreak())

        # ── TABLE OF CONTENTS ───────────────────────────────────
        if include_toc:
            story.append(Paragraph(_safe(labels["toc"]), styles["toc_title"]))
            story.append(HRFlowable(width="100%", thickness=1.5, color=PRIMARY, spaceAfter=10))
            toc = TableOfContents()
            toc.levelStyles = [styles["toc_l0"], styles["toc_l1"]]
            toc.dotsMinLevel = 0
            story.append(toc)
            story.append(PageBreak())

        # ── 1. INTRODUCTION ─────────────────────────────────────
        section_num = 1
        intro_title = f"{section_num}. {labels['intro']}"
        story.append(_tag_toc(Paragraph(_safe(intro_title), styles["h1"]), 0, intro_title, "sec_intro"))
        story.append(HRFlowable(width="100%", thickness=1.0, color=BORDER_BLUE, spaceAfter=8))
        for p_idx, para in enumerate(content.get("introduction", [])):
            story.append(Paragraph(_safe(para), styles["lead"] if p_idx == 0 else styles["body"]))

        # ── MAIN CHAPTERS ───────────────────────────────────────
        for s_idx, sec in enumerate(content.get("sections", [])):
            section_num += 1
            heading_text = f"{section_num}. {sec['heading']}"
            kicker_text = f"CHAPTER {section_num:02d}" if language == "English" else f"अध्याय {section_num:02d}"
            story.append(Spacer(1, 2.5 * mm))
            story.append(Paragraph(_safe(kicker_text), styles["h1_kicker"]))
            story.append(_tag_toc(Paragraph(_safe(heading_text), styles["h1"]), 0, heading_text, f"sec_{section_num}"))
            story.append(HRFlowable(width="100%", thickness=1.0, color=BORDER_BLUE, spaceAfter=7))

            if sec.get("overview"):
                story.append(Paragraph(_safe(sec["overview"]), styles["lead"]))

            for sub_idx, sub in enumerate(sec.get("subsections", []), start=1):
                sub_title = f"{section_num}.{sub_idx} {sub['subheading']}"
                story.append(_tag_toc(Paragraph(_safe(sub_title), styles["h2"]), 1, sub_title, f"sec_{section_num}_{sub_idx}"))
                if sub.get("explanation"):
                    story.append(Paragraph(_safe(sub["explanation"]), styles["body"]))
                for kp in sub.get("key_points", []):
                    story.append(Paragraph(f"<font color='#2563EB'><b>&#8226;</b></font>&nbsp;&nbsp;{_safe(kp)}", styles["bullet"]))

                example = sub.get("example")
                if isinstance(example, dict) and example.get("content"):
                    story.append(Spacer(1, 2 * mm))
                    ex_box = _build_callout_box(
                        title=example.get("title", labels["example"]),
                        body=example["content"],
                        label=labels["example"],
                        styles=styles,
                        bg_color=EXAMPLE_BG,
                        accent_color=SKY,
                        content_width=content_width,
                    )
                    story.append(KeepTogether([ex_box, Spacer(1, 3 * mm)]))
                else:
                    story.append(Spacer(1, 1.5 * mm))

            # Embedded chapter visuals (photos, diagrams, charts, tables)
            for asset in section_assets.get(s_idx, []):
                if asset["kind"] == "table":
                    story.append(_build_data_table_card(asset["figure_label"], asset["table"], styles, content_width))
                else:
                    card = _build_figure_card(asset, styles, labels, content_width)
                    if card is not None:
                        story.append(card)

            if sec.get("summary_note"):
                note_tbl = Table(
                    [[Paragraph(f"<b>{_safe(labels['note'])}</b> {_safe(sec['summary_note'])}", styles["summary_note"])]],
                    colWidths=[content_width],
                )
                note_tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, -1), SKY_SOFT),
                            ("BOX", (0, 0), (-1, -1), 0.5, BORDER_BLUE),
                            ("LEFTPADDING", (0, 0), (-1, -1), 10),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                            ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ]
                    )
                )
                story.append(KeepTogether([Spacer(1, 1.5 * mm), note_tbl, Spacer(1, 3 * mm)]))

        # ── CONCLUSION ──────────────────────────────────────────
        section_num += 1
        concl_title = f"{section_num}. {labels['conclusion']}"
        story.append(Spacer(1, 3 * mm))
        story.append(_tag_toc(Paragraph(_safe(concl_title), styles["h1"]), 0, concl_title, "sec_conclusion"))
        story.append(HRFlowable(width="100%", thickness=1.0, color=BORDER_BLUE, spaceAfter=7))
        for para in content.get("conclusion", []):
            story.append(Paragraph(_safe(para), styles["body"]))

        takeaways = content.get("key_takeaways", [])
        if takeaways:
            tk_items: list[Any] = [Paragraph(_safe(labels["takeaways"].upper()), styles["callout_label"])]
            for i, item in enumerate(takeaways, start=1):
                tk_items.append(Paragraph(f"<font color='#1D4ED8'><b>{i}.</b></font>&nbsp;&nbsp;{_safe(item)}", styles["callout_body"]))
                tk_items.append(Spacer(1, 1.5 * mm))
            tk_tbl = Table([[tk_items]], colWidths=[content_width])
            tk_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, -1), TAKEAWAY_BG),
                        ("LINEBEFORE", (0, 0), (0, -1), 3.5, NAVY),
                        ("BOX", (0, 0), (-1, -1), 0.7, BORDER_BLUE),
                        ("LEFTPADDING", (0, 0), (-1, -1), 12),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                        ("TOPPADDING", (0, 0), (-1, -1), 9),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                    ]
                )
            )
            story.append(KeepTogether([Spacer(1, 2.5 * mm), tk_tbl, Spacer(1, 3.5 * mm)]))

        # ── REFERENCES ──────────────────────────────────────────
        refs = content.get("references", [])
        if refs:
            section_num += 1
            ref_title = f"{section_num}. {labels['references']}"
            story.append(_tag_toc(Paragraph(_safe(ref_title), styles["h1"]), 0, ref_title, "sec_refs"))
            story.append(HRFlowable(width="100%", thickness=0.8, color=BORDER_LIGHT, spaceAfter=6))
            for i, ref in enumerate(refs, start=1):
                story.append(Paragraph(f"<b>[{i}]</b>&nbsp;&nbsp;{_safe(ref)}", styles["ref_item"]))

        # ── IMAGE CREDITS & ATTRIBUTIONS ────────────────────────
        credits = visual_summary["credits"]
        if credits:
            section_num += 1
            cred_title = f"{section_num}. {labels['credits']}"
            story.append(_tag_toc(Paragraph(_safe(cred_title), styles["h1"]), 0, cred_title, "sec_credits"))
            story.append(HRFlowable(width="100%", thickness=0.8, color=BORDER_LIGHT, spaceAfter=6))
            for c in credits:
                line = f"<b>{_safe(c['figure'])}:</b> {_safe(c['title'])} — {_safe(c['author'])} ({_safe(c['source'])}, {_safe(c['license'])})"
                if c.get("url"):
                    line += f"<br/><font size='7.4' color='#64748B'>{_safe(c['url'])}</font>"
                story.append(Paragraph(line, styles["ref_item"]))

        numbered_canvas_cls = _make_numbered_canvas(meta, reg_font, bold_font, labels)
        if include_toc:
            doc.multiBuild(story, canvasmaker=numbered_canvas_cls)
        else:
            doc.build(story, canvasmaker=numbered_canvas_cls)

        file_size = filepath.stat().st_size if filepath.exists() else 0
        return {
            "filename": filename,
            "filepath": str(filepath),
            "page_count": max(1, doc.page_count),
            "file_size_bytes": file_size,
            "visual_summary": visual_summary,
        }
