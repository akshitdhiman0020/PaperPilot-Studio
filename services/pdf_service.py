"""ReportLab PDF generation engine with cover page, TOC, headers/footers & Hindi support."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from html import escape as html_escape
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch, mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    HRFlowable,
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

# Brand palette — White & Light-Blue SaaS Executive Theme
NAVY = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
PRIMARY = colors.HexColor("#2563EB")
PRIMARY_DARK = colors.HexColor("#1D4ED8")
SKY = colors.HexColor("#0EA5E9")
SKY_SOFT = colors.HexColor("#EFF6FF")
SKY_TINT = colors.HexColor("#E0F2FE")
BORDER_LIGHT = colors.HexColor("#CBD5E1")
BORDER_BLUE = colors.HexColor("#BFDBFE")
CALLOUT_BG = colors.HexColor("#F8FBFF")
EXAMPLE_BG = colors.HexColor("#F0F9FF")
TAKEAWAY_BG = colors.HexColor("#EFF6FF")
WHITE = colors.white

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "generated_pdfs"

# Font registration state
_REGISTERED_FONTS: dict[str, tuple[str, str]] = {}


def _register_font_pair(language: str) -> tuple[str, str]:
    """
    Register and return (regular_font_name, bold_font_name) suitable for the language.
    Prefers Unicode TrueType fonts so English symbols and Hindi Devanagari render properly.
    """
    cache_key = "hindi" if language == "Hindi" else "latin"
    if cache_key in _REGISTERED_FONTS:
        return _REGISTERED_FONTS[cache_key]

    project_fonts = Path(__file__).resolve().parent.parent / "static" / "fonts"
    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

    if cache_key == "hindi":
        # Candidate Devanagari fonts (project bundled TTFs first, then system TTC/TTFs)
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
                    if reg_idx is not None:
                        pdfmetrics.registerFont(TTFont(reg_name, str(reg_path), subfontIndex=reg_idx))
                    else:
                        pdfmetrics.registerFont(TTFont(reg_name, str(reg_path)))
                    if bold_path.exists():
                        if bold_idx is not None:
                            pdfmetrics.registerFont(TTFont(bold_name, str(bold_path), subfontIndex=bold_idx))
                        else:
                            pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
                    else:
                        bold_name = reg_name
                    pdfmetrics.registerFontFamily(
                        reg_name, normal=reg_name, bold=bold_name, italic=reg_name, boldItalic=bold_name
                    )
                    _REGISTERED_FONTS[cache_key] = (reg_name, bold_name)
                    return reg_name, bold_name
                except Exception:
                    continue
        # Last resort fallback
        _REGISTERED_FONTS[cache_key] = ("Helvetica", "Helvetica-Bold")
        return "Helvetica", "Helvetica-Bold"

    # Latin / English Unicode-friendly font candidates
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
                pdfmetrics.registerFontFamily(
                    reg_name, normal=reg_name, bold=bold_name, italic=reg_name, boldItalic=bold_name
                )
                _REGISTERED_FONTS[cache_key] = (reg_name, bold_name)
                return reg_name, bold_name
            except Exception:
                continue

    _REGISTERED_FONTS[cache_key] = ("Helvetica", "Helvetica-Bold")
    return "Helvetica", "Helvetica-Bold"


def _safe(text: Any) -> str:
    """Escape XML special characters for safe ReportLab Paragraph rendering."""
    return escape(str(text or "")).replace("\n", "<br/>")


def _sanitize_slug(title: str, language: str = "English") -> str:
    slug = re.sub(r"[^\w\s-]", "", title, flags=re.UNICODE).strip()
    slug = re.sub(r"[-\s]+", "_", slug)
    slug = re.sub(r"[^A-Za-z0-9_-]", "", slug).strip("_-")
    if not slug:
        return "hindi_document" if language == "Hindi" else "intelligent_document"
    return slug[:48].strip("_-") or "intelligent_document"


def _find_chromium_binary() -> str | None:
    """Locate Microsoft Edge or Google Chrome for proper Devanagari OpenType shaping."""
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
    """Count pages in a compiled PDF safely by scanning page dictionary objects."""
    try:
        raw = pdf_path.read_bytes()
        matches = re.findall(rb"/Type\s*/Page\b(?!s)", raw)
        return max(1, len(matches))
    except OSError:
        return 1


def _build_hindi_html(meta: dict[str, Any], content: dict[str, Any], date_str: str) -> str:
    """Render an executive white & light-blue HTML document with proper Devanagari typography."""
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

    # Build TOC items
    toc_rows: list[str] = []
    sec_num = 1
    toc_rows.append(f'<div class="toc-l0"><span>{sec_num}. {html_escape(labels["intro"])}</span><span class="toc-tag">परिचय</span></div>')
    for sec in content.get("sections", []):
        sec_num += 1
        toc_rows.append(f'<div class="toc-l0"><span>{sec_num}. {html_escape(sec["heading"])}</span><span class="toc-tag">खंड {sec_num:02d}</span></div>')
        for sub_idx, sub in enumerate(sec.get("subsections", []), start=1):
            toc_rows.append(f'<div class="toc-l1">{sec_num}.{sub_idx} {html_escape(sub["subheading"])}</div>')
    sec_num += 1
    toc_rows.append(f'<div class="toc-l0"><span>{sec_num}. {html_escape(labels["conclusion"])}</span><span class="toc-tag">सारांश</span></div>')
    if content.get("references"):
        sec_num += 1
        toc_rows.append(f'<div class="toc-l0"><span>{sec_num}. {html_escape(labels["references"])}</span><span class="toc-tag">संदर्भ</span></div>')

    # Body sections
    body_parts: list[str] = []
    sec_num = 1
    body_parts.append(f'<h2>{sec_num}. {html_escape(labels["intro"])}</h2>')
    for idx, para in enumerate(content.get("introduction", [])):
        cls = "lead" if idx == 0 else "body"
        body_parts.append(f'<p class="{cls}">{html_escape(para)}</p>')

    for sec in content.get("sections", []):
        sec_num += 1
        body_parts.append(f'<div class="kicker">खंड {sec_num:02d}</div>')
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
                items = "".join(f"<li>{html_escape(kp)}</li>" for kp in kps)
                body_parts.append(f'<ul class="bullets">{items}</ul>')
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
        if sec.get("summary_note"):
            body_parts.append(
                f'<div class="summary-note"><strong>{html_escape(labels["note"])}</strong> {html_escape(sec["summary_note"])}</div>'
            )

    sec_num += 1
    body_parts.append(f'<h2>{sec_num}. {html_escape(labels["conclusion"])}</h2>')
    for para in content.get("conclusion", []):
        body_parts.append(f'<p class="body">{html_escape(para)}</p>')

    takeaways = content.get("key_takeaways", [])
    if takeaways:
        items = "".join(f"<li>{html_escape(tk)}</li>" for tk in takeaways)
        body_parts.append(
            f'<div class="takeaways-box">'
            f'<div class="callout-label">{html_escape(labels["takeaways"])}</div>'
            f'<ol>{items}</ol>'
            f'</div>'
        )

    refs = content.get("references", [])
    if refs:
        sec_num += 1
        body_parts.append(f'<h2>{sec_num}. {html_escape(labels["references"])}</h2>')
        items = "".join(
            f'<p class="ref-item"><strong>[{idx}]</strong>&nbsp;&nbsp;{html_escape(r)}</p>'
            for idx, r in enumerate(refs, start=1)
        )
        body_parts.append(items)

    toc_html = (
        f'<section class="toc-page">'
        f'<h1 class="toc-heading">{html_escape(labels["toc"])}</h1>'
        f'<div class="toc-rule"></div>'
        f'{"".join(toc_rows)}'
        f'</section>'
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
      content: "{title[:55]}";
      font-family: "Nirmala UI", "Segoe UI", sans-serif;
      font-size: 8.2pt;
      font-weight: 700;
      color: #0F172A;
      border-bottom: 0.8pt solid #BFDBFE;
      padding-bottom: 4pt;
      margin-bottom: 6pt;
    }}
    @top-right {{
      content: "{doc_type.upper()}";
      font-family: "Nirmala UI", "Segoe UI", sans-serif;
      font-size: 7.8pt;
      color: #2563EB;
      border-bottom: 0.8pt solid #BFDBFE;
      padding-bottom: 4pt;
      margin-bottom: 6pt;
    }}
    @bottom-left {{
      content: "Intelligent PDF Creator  •  AI-संचालित दस्तावेज़";
      font-family: "Nirmala UI", "Segoe UI", sans-serif;
      font-size: 7.8pt;
      color: #64748B;
      border-top: 0.6pt solid #CBD5E1;
      padding-top: 4pt;
    }}
    @bottom-right {{
      content: "पृष्ठ " counter(page) " / " counter(pages);
      font-family: "Nirmala UI", "Segoe UI", sans-serif;
      font-size: 8pt;
      font-weight: 700;
      color: #334155;
      border-top: 0.6pt solid #CBD5E1;
      padding-top: 4pt;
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
    color: #334155;
    font-size: 10pt;
    line-height: 1.62;
    background: #ffffff;
  }}
  /* Cover Page */
  .cover {{
    width: 210mm;
    height: 297mm;
    position: relative;
    overflow: hidden;
    page-break-after: always;
    background: #ffffff;
    display: flex;
    flex-direction: column;
  }}
  .cover-left-bar {{
    position: absolute; left: 0; top: 0; bottom: 0; width: 5.5mm; background: #2563EB;
  }}
  .cover-left-sky {{
    position: absolute; left: 5.5mm; top: 0; height: 118mm; width: 1.8mm; background: #0EA5E9;
  }}
  .cover-wash {{
    position: absolute; top: 0; left: 0; right: 0; height: 118mm; background: #F0F7FF; z-index: 0;
  }}
  .cover-circle-1 {{
    position: absolute; right: -28mm; top: -28mm; width: 95mm; height: 95mm; border-radius: 50%; background: #DCEEFF; z-index: 0;
  }}
  .cover-circle-2 {{
    position: absolute; right: -16mm; top: 38mm; width: 54mm; height: 54mm; border-radius: 50%; background: #CBE4FF; z-index: 0;
  }}
  .cover-inner {{
    position: relative;
    z-index: 1;
    padding: 36mm 18mm 28mm 22mm;
    flex: 1;
  }}
  .cover-badge {{
    display: inline-block;
    padding: 5pt 14pt;
    background: #E0F2FE;
    border: 0.8pt solid #BFDBFE;
    border-radius: 5pt;
    color: #1D4ED8;
    font-weight: 700;
    font-size: 9pt;
    letter-spacing: 0.04em;
    margin-bottom: 24pt;
  }}
  .cover-title {{
    font-size: 27pt;
    line-height: 1.32;
    font-weight: 700;
    color: #0F172A;
    margin: 0 0 12pt 0;
  }}
  .cover-subtitle {{
    font-size: 13pt;
    line-height: 1.5;
    color: #334155;
    margin: 0 0 18pt 0;
  }}
  .cover-accent {{
    width: 48mm; height: 3pt; background: #2563EB; border-radius: 2pt; margin-bottom: 22pt;
  }}
  .cover-topic {{
    background: #ffffff;
    border: 0.8pt solid #BFDBFE;
    border-left: 3.5pt solid #0EA5E9;
    padding: 12pt 14pt;
    margin-bottom: 22pt;
  }}
  .cover-exec {{
    background: #F8FBFF;
    border: 0.8pt solid #BFDBFE;
    border-left: 3.2pt solid #2563EB;
    padding: 12pt 14pt;
    margin-bottom: 30pt;
  }}
  .cover-meta {{
    width: 100%;
    border-collapse: collapse;
    background: #F8FBFF;
  }}
  .cover-meta td {{
    width: 50%;
    border: 0.6pt solid #BFDBFE;
    padding: 10pt 12pt;
    vertical-align: top;
  }}
  .meta-label {{ font-size: 7.5pt; font-weight: 700; color: #64748B; margin-bottom: 3pt; }}
  .meta-value {{ font-size: 9.8pt; font-weight: 700; color: #0F172A; }}
  .cover-footer {{
    position: relative; z-index: 1;
    height: 22mm;
    background: #F8FBFF;
    border-top: 0.8pt solid #BFDBFE;
    margin-left: 5.5mm;
    padding: 0 18mm 0 16mm;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 8pt;
    color: #64748B;
  }}
  .cover-footer strong {{ color: #475569; }}

  /* TOC */
  .toc-page {{ page-break-after: always; }}
  .toc-heading {{ font-size: 20pt; color: #0F172A; margin: 0 0 8pt 0; }}
  .toc-rule {{ height: 1.8pt; background: #2563EB; margin-bottom: 16pt; }}
  .toc-l0 {{
    display: flex; justify-content: space-between; align-items: baseline;
    font-size: 11pt; font-weight: 700; color: #0F172A;
    padding: 6pt 0 3pt 0;
    border-bottom: 0.6pt dotted #CBD5E1;
    margin-top: 6pt;
  }}
  .toc-tag {{ font-size: 8.2pt; font-weight: 600; color: #2563EB; }}
  .toc-l1 {{ font-size: 9.6pt; color: #475569; padding: 3pt 0 2pt 16pt; }}

  /* Body */
  .kicker {{ font-size: 8pt; font-weight: 700; color: #2563EB; margin-top: 14pt; letter-spacing: 0.04em; }}
  h2 {{
    font-size: 15.5pt;
    color: #0F172A;
    margin: 4pt 0 8pt 0;
    padding-bottom: 4pt;
    border-bottom: 1pt solid #BFDBFE;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 12pt;
    color: #1D4ED8;
    margin: 11pt 0 4pt 0;
    page-break-after: avoid;
  }}
  .lead {{ font-size: 10.3pt; color: #0F172A; margin: 0 0 8pt 0; }}
  .body {{ font-size: 10pt; color: #334155; margin: 0 0 7pt 0; }}
  .bullets {{ margin: 4pt 0 8pt 16pt; padding: 0; }}
  .bullets li {{ margin-bottom: 4pt; font-size: 9.7pt; color: #334155; }}
  .bullets li::marker {{ color: #2563EB; font-weight: 700; }}
  .example-box {{
    background: #F0F9FF;
    border: 0.6pt solid #BFDBFE;
    border-left: 3.2pt solid #0EA5E9;
    padding: 9pt 12pt;
    margin: 8pt 0 11pt 0;
    break-inside: avoid;
  }}
  .summary-note {{
    background: #EFF6FF;
    border: 0.6pt solid #BFDBFE;
    padding: 7pt 11pt;
    margin: 6pt 0 12pt 0;
    font-size: 9.3pt;
    color: #0F172A;
    break-inside: avoid;
  }}
  .takeaways-box {{
    background: #EFF6FF;
    border: 0.7pt solid #BFDBFE;
    border-left: 3.5pt solid #1D4ED8;
    padding: 11pt 13pt;
    margin: 10pt 0 14pt 0;
    break-inside: avoid;
  }}
  .takeaways-box ol {{ margin: 4pt 0 0 16pt; padding: 0; font-size: 9.6pt; color: #0F172A; }}
  .takeaways-box li {{ margin-bottom: 4pt; }}
  .callout-label {{ font-size: 8pt; font-weight: 700; color: #1D4ED8; margin-bottom: 3pt; }}
  .callout-title {{ font-size: 10pt; font-weight: 700; color: #0F172A; margin-bottom: 3pt; }}
  .callout-body {{ font-size: 9.5pt; color: #334155; }}
  .ref-item {{ font-size: 9.4pt; color: #334155; margin: 0 0 5pt 0; }}
</style>
</head>
<body>
  <section class="cover">
    <div class="cover-wash"></div>
    <div class="cover-circle-1"></div>
    <div class="cover-circle-2"></div>
    <div class="cover-left-bar"></div>
    <div class="cover-left-sky"></div>
    <div class="cover-inner">
      <div class="cover-badge">{doc_type}</div>
      <h1 class="cover-title">{title}</h1>
      <p class="cover-subtitle">{subtitle}</p>
      <div class="cover-accent"></div>
      <div class="cover-topic">
        <div class="callout-label">{html_escape(labels["topic"])}</div>
        <div style="font-size:10.5pt;color:#0F172A;">{topic}</div>
      </div>
      <div class="cover-exec">
        <div class="callout-label">{html_escape(labels["exec_summary"])}</div>
        <div class="callout-body">{exec_summary}</div>
      </div>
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
    <div class="cover-footer">
      <strong>INTELLIGENT PDF CREATOR</strong>
      <span>AI-संचालित व्यावसायिक दस्तावेज़</span>
    </div>
  </section>

  {toc_html}

  <main>
    {"".join(body_parts)}
  </main>
</body>
</html>"""


def _generate_hindi_pdf_shaped(
    meta: dict[str, Any],
    content: dict[str, Any],
    filepath: Path,
    date_str: str,
) -> bool:
    """
    Generate a perfectly shaped Devanagari Hindi PDF using headless Chromium/Edge
    when available (ReportLab alone does not perform OpenType HarfBuzz shaping for
    Devanagari matras and conjuncts). Returns True on success.
    """
    browser = _find_chromium_binary()
    if not browser:
        return False

    html_content = _build_hindi_html(meta, content, date_str)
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
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
            return proc.returncode == 0 and filepath.exists() and filepath.stat().st_size > 1500
        except Exception:
            return False


def _labels(language: str) -> dict[str, str]:
    if language == "Hindi":
        return {
            "toc": "विषय-सूची",
            "intro": "परिचय",
            "conclusion": "निष्कर्ष",
            "takeaways": "मुख्य निष्कर्ष एवं बिंदु",
            "references": "संदर्भ एवं पठन सामग्री",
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
            "footer_brand": "Intelligent PDF Creator • AI-संचालित दस्तावेज़",
            "page_of": "पृष्ठ {page} / {total}",
        }
    return {
        "toc": "Table of Contents",
        "intro": "Introduction",
        "conclusion": "Conclusion",
        "takeaways": "Key Takeaways",
        "references": "References & Further Reading",
        "exec_summary": "EXECUTIVE SUMMARY",
        "example": "EXAMPLE",
        "note": "Section Summary:",
        "author": "Author",
        "institution": "Institution",
        "doc_type": "Document Type",
        "language": "Language",
        "date": "Date",
        "reading_time": "Reading Time",
        "topic": "TOPIC FOCUS",
        "footer_brand": "Intelligent PDF Creator  •  Generated Document",
        "page_of": "Page {page} of {total}",
    }


def _build_styles(reg_font: str, bold_font: str) -> dict[str, ParagraphStyle]:
    return {
        "toc_title": ParagraphStyle(
            "TOCTitle",
            fontName=bold_font,
            fontSize=20,
            leading=26,
            textColor=NAVY,
            spaceAfter=6,
        ),
        "toc_l0": ParagraphStyle(
            "TOCL0",
            fontName=bold_font,
            fontSize=11,
            leading=18,
            textColor=NAVY,
            leftIndent=0,
            spaceBefore=6,
            spaceAfter=2,
        ),
        "toc_l1": ParagraphStyle(
            "TOCL1",
            fontName=reg_font,
            fontSize=9.5,
            leading=15,
            textColor=SLATE,
            leftIndent=18,
            spaceBefore=1,
            spaceAfter=1,
        ),
        "h1": ParagraphStyle(
            "SectionH1",
            fontName=bold_font,
            fontSize=15.5,
            leading=21,
            textColor=NAVY,
            spaceBefore=16,
            spaceAfter=6,
            keepWithNext=True,
        ),
        "h1_kicker": ParagraphStyle(
            "SectionKicker",
            fontName=bold_font,
            fontSize=8,
            leading=11,
            textColor=PRIMARY,
            spaceBefore=10,
            spaceAfter=2,
            keepWithNext=True,
        ),
        "h2": ParagraphStyle(
            "SubheadingH2",
            fontName=bold_font,
            fontSize=12,
            leading=16.5,
            textColor=PRIMARY_DARK,
            spaceBefore=11,
            spaceAfter=4,
            keepWithNext=True,
        ),
        "body": ParagraphStyle(
            "BodyTextIPC",
            fontName=reg_font,
            fontSize=10,
            leading=15.5,
            textColor=SLATE,
            alignment=TA_LEFT,
            spaceAfter=7,
        ),
        "lead": ParagraphStyle(
            "LeadTextIPC",
            fontName=reg_font,
            fontSize=10.2,
            leading=16,
            textColor=NAVY,
            alignment=TA_LEFT,
            spaceAfter=8,
        ),
        "bullet": ParagraphStyle(
            "BulletIPC",
            fontName=reg_font,
            fontSize=9.7,
            leading=14.5,
            textColor=SLATE,
            leftIndent=14,
            firstLineIndent=-9,
            spaceAfter=4,
        ),
        "callout_label": ParagraphStyle(
            "CalloutLabel",
            fontName=bold_font,
            fontSize=8,
            leading=11,
            textColor=PRIMARY_DARK,
            spaceAfter=3,
        ),
        "callout_title": ParagraphStyle(
            "CalloutTitle",
            fontName=bold_font,
            fontSize=10,
            leading=14,
            textColor=NAVY,
            spaceAfter=3,
        ),
        "callout_body": ParagraphStyle(
            "CalloutBody",
            fontName=reg_font,
            fontSize=9.5,
            leading=14.2,
            textColor=SLATE,
        ),
        "summary_note": ParagraphStyle(
            "SummaryNote",
            fontName=reg_font,
            fontSize=9.3,
            leading=13.5,
            textColor=NAVY,
        ),
        "ref_item": ParagraphStyle(
            "RefItem",
            fontName=reg_font,
            fontSize=9.3,
            leading=13.8,
            textColor=SLATE,
            leftIndent=18,
            firstLineIndent=-18,
            spaceAfter=5,
        ),
        "cover_badge": ParagraphStyle(
            "CoverBadge",
            fontName=bold_font,
            fontSize=9,
            leading=12,
            textColor=PRIMARY_DARK,
            alignment=TA_CENTER,
        ),
        "cover_title": ParagraphStyle(
            "CoverTitle",
            fontName=bold_font,
            fontSize=27,
            leading=34,
            textColor=NAVY,
            alignment=TA_LEFT,
            spaceAfter=10,
        ),
        "cover_subtitle": ParagraphStyle(
            "CoverSubtitle",
            fontName=reg_font,
            fontSize=13,
            leading=19,
            textColor=SLATE,
            alignment=TA_LEFT,
            spaceAfter=12,
        ),
        "cover_topic_label": ParagraphStyle(
            "CoverTopicLabel",
            fontName=bold_font,
            fontSize=8,
            leading=11,
            textColor=PRIMARY,
            spaceAfter=3,
        ),
        "cover_topic_text": ParagraphStyle(
            "CoverTopicText",
            fontName=reg_font,
            fontSize=10.5,
            leading=15.5,
            textColor=NAVY,
        ),
        "meta_label": ParagraphStyle(
            "MetaLabel",
            fontName=bold_font,
            fontSize=7.5,
            leading=10,
            textColor=MUTED,
            spaceAfter=2,
        ),
        "meta_value": ParagraphStyle(
            "MetaValue",
            fontName=bold_font,
            fontSize=9.8,
            leading=13,
            textColor=NAVY,
        ),
    }


def _make_numbered_canvas(meta: dict[str, Any], reg_font: str, bold_font: str, labels: dict[str, str]):
    """Build a two-pass canvas class that prints crisp headers, footers & 'Page X of Y'."""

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
            page_num = self._pageNumber
            width, height = A4

            if page_num == 1:
                # Subtle executive cover decoration only (no header/footer)
                return

            self.saveState()
            margin_x = 18 * mm

            # Top accent rule
            self.setFillColor(PRIMARY)
            self.rect(0, height - 3.5 * mm, width, 3.5 * mm, stroke=0, fill=1)

            # Running header text
            header_title = meta["title"]
            if len(header_title) > 58:
                header_title = header_title[:55] + "..."
            self.setFont(bold_font, 8.2)
            self.setFillColor(NAVY)
            self.drawString(margin_x, height - 13 * mm, header_title)

            self.setFont(reg_font, 7.8)
            self.setFillColor(PRIMARY)
            self.drawRightString(width - margin_x, height - 13 * mm, meta["doc_type"].upper())

            # Header divider line
            self.setStrokeColor(BORDER_BLUE)
            self.setLineWidth(0.75)
            self.line(margin_x, height - 16 * mm, width - margin_x, height - 16 * mm)

            # Footer divider line
            self.setStrokeColor(BORDER_LIGHT)
            self.setLineWidth(0.6)
            self.line(margin_x, 15.5 * mm, width - margin_x, 15.5 * mm)

            # Footer left & right
            self.setFont(reg_font, 7.8)
            self.setFillColor(MUTED)
            self.drawString(margin_x, 10.5 * mm, labels["footer_brand"])

            page_label = labels["page_of"].format(page=page_num, total=total_pages)
            self.setFont(bold_font, 8)
            self.setFillColor(SLATE)
            self.drawRightString(width - margin_x, 10.5 * mm, page_label)
            self.restoreState()

    return NumberedCanvas


def _draw_cover_background(c: canvas.Canvas, doc: BaseDocTemplate):
    """Draw a sleek white & light-blue executive cover background."""
    width, height = A4
    c.saveState()

    # Pure white base
    c.setFillColor(WHITE)
    c.rect(0, 0, width, height, stroke=0, fill=1)

    # Top light-blue geometric wash band
    c.setFillColor(colors.HexColor("#F0F7FF"))
    c.rect(0, height - 118 * mm, width, 118 * mm, stroke=0, fill=1)

    # Soft decorative circles (modern SaaS feel)
    c.setFillColor(colors.HexColor("#DCEEFF"))
    c.circle(width - 18 * mm, height - 18 * mm, 52 * mm, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#CBE4FF"))
    c.circle(width - 4 * mm, height - 62 * mm, 28 * mm, stroke=0, fill=1)

    # Left vertical brand accent bar
    c.setFillColor(PRIMARY)
    c.rect(0, 0, 5.5 * mm, height, stroke=0, fill=1)
    c.setFillColor(SKY)
    c.rect(5.5 * mm, height - 118 * mm, 1.8 * mm, 118 * mm, stroke=0, fill=1)

    # Bottom subtle band
    c.setFillColor(colors.HexColor("#F8FBFF"))
    c.rect(5.5 * mm, 0, width - 5.5 * mm, 22 * mm, stroke=0, fill=1)
    c.setStrokeColor(BORDER_BLUE)
    c.setLineWidth(0.8)
    c.line(18 * mm, 22 * mm, width - 18 * mm, 22 * mm)

    c.setFillColor(MUTED)
    c.setFont("Helvetica-Bold", 8)
    c.drawString(18 * mm, 10.5 * mm, "INTELLIGENT PDF CREATOR")
    c.setFont("Helvetica", 8)
    c.drawRightString(width - 18 * mm, 10.5 * mm, "AI-Structured Professional Document")

    c.restoreState()


class _BookmarkDocTemplate(BaseDocTemplate):
    """BaseDocTemplate subclass that captures Heading flowables into the Table of Contents."""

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


def _build_callout_box(
    title: str,
    body: str,
    label: str,
    styles: dict[str, ParagraphStyle],
    bg_color: colors.Color,
    accent_color: colors.Color,
    content_width: float,
) -> Table:
    inner = [
        Paragraph(_safe(label), styles["callout_label"]),
        Paragraph(_safe(title), styles["callout_title"]),
        Paragraph(_safe(body), styles["callout_body"]),
    ]
    tbl = Table([[inner]], colWidths=[content_width])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), bg_color),
                ("LINEBEFORE", (0, 0), (0, -1), 3.2, accent_color),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER_BLUE),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    return tbl


def generate_pdf(
    meta: dict[str, Any],
    content: dict[str, Any],
    output_dir: Path = OUTPUT_DIR,
) -> dict[str, Any]:
    """
    Generate a professionally styled PDF document and return file metadata.

    Returns:
        dict with keys: filename, filepath, page_count, file_size_bytes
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

    # For Hindi (Devanagari), use OpenType-shaped rendering via headless Edge/Chrome when available
    if language == "Hindi" and _generate_hindi_pdf_shaped(meta, content, filepath, date_str):
        file_size = filepath.stat().st_size if filepath.exists() else 0
        return {
            "filename": filename,
            "filepath": str(filepath),
            "page_count": _count_pdf_pages(filepath),
            "file_size_bytes": file_size,
        }

    width, height = A4
    margin_x = 18 * mm
    content_width = width - 2 * margin_x

    doc = _BookmarkDocTemplate(
        str(filepath),
        pagesize=A4,
        title=meta["title"],
        author=meta.get("author") or "Intelligent PDF Creator",
        subject=meta["topic"],
        creator="Intelligent PDF Creator",
    )

    cover_frame = Frame(
        margin_x + 4 * mm,
        28 * mm,
        content_width - 4 * mm,
        height - 54 * mm,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="cover_frame",
    )
    body_frame = Frame(
        margin_x,
        21 * mm,
        content_width,
        height - 43 * mm,
        leftPadding=0,
        rightPadding=0,
        topPadding=2 * mm,
        bottomPadding=0,
        id="body_frame",
    )

    doc.addPageTemplates(
        [
            PageTemplate(id="Cover", frames=[cover_frame], onPage=_draw_cover_background),
            PageTemplate(id="Content", frames=[body_frame]),
        ]
    )

    story: list[Any] = []
    date_str = datetime.now().strftime("%B %d, %Y")
    include_toc = bool(meta.get("include_toc", True))

    # ── COVER PAGE ──────────────────────────────────────────────
    story.append(Spacer(1, 16 * mm))

    badge_tbl = Table(
        [[Paragraph(_safe(meta["doc_type"].upper()), styles["cover_badge"])]],
        colWidths=[min(185, max(108, len(meta["doc_type"]) * 8.5 + 36))],
    )
    badge_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SKY_TINT),
                ("BOX", (0, 0), (-1, -1), 0.75, BORDER_BLUE),
                ("ROUNDEDCORNERS", [4, 4, 4, 4]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    badge_tbl.hAlign = "LEFT"
    story.append(badge_tbl)
    story.append(Spacer(1, 10 * mm))

    story.append(Paragraph(_safe(meta["title"]), styles["cover_title"]))
    story.append(Paragraph(_safe(content.get("subtitle", "")), styles["cover_subtitle"]))
    story.append(Spacer(1, 3 * mm))
    story.append(HRFlowable(width="28%", thickness=2.8, color=PRIMARY, spaceAfter=14, hAlign="LEFT"))

    # Topic highlight card
    topic_card = Table(
        [
            [
                [
                    Paragraph(_safe(labels["topic"]), styles["cover_topic_label"]),
                    Paragraph(_safe(meta["topic"]), styles["cover_topic_text"]),
                ]
            ]
        ],
        colWidths=[content_width - 4 * mm],
    )
    topic_card.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), WHITE),
                ("BOX", (0, 0), (-1, -1), 0.8, BORDER_BLUE),
                ("LINEBEFORE", (0, 0), (0, -1), 3.5, SKY),
                ("LEFTPADDING", (0, 0), (-1, -1), 13),
                ("RIGHTPADDING", (0, 0), (-1, -1), 13),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.append(topic_card)
    story.append(Spacer(1, 14 * mm))

    # Executive Summary box on cover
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
    story.append(Spacer(1, 20 * mm))

    # Metadata grid
    author_val = meta.get("author") or ("—" if language == "Hindi" else "Prepared with AI Assistance")
    institution_val = meta.get("institution") or ("—" if language == "Hindi" else "Intelligent PDF Studio")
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
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FBFF")),
                ("GRID", (0, 0), (-1, -1), 0.6, BORDER_BLUE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story.append(meta_tbl)

    story.append(NextPageTemplate("Content"))
    story.append(PageBreak())

    # ── TABLE OF CONTENTS (Optional) ────────────────────────────
    if include_toc:
        story.append(Paragraph(_safe(labels["toc"]), styles["toc_title"]))
        story.append(HRFlowable(width="100%", thickness=1.5, color=PRIMARY, spaceAfter=10))
        toc = TableOfContents()
        toc.levelStyles = [styles["toc_l0"], styles["toc_l1"]]
        toc.dotsMinLevel = 0
        story.append(toc)
        story.append(PageBreak())

    # ── 1. INTRODUCTION ─────────────────────────────────────────
    section_num = 1
    intro_title = f"{section_num}. {labels['intro']}"
    intro_p = _tag_toc(Paragraph(_safe(intro_title), styles["h1"]), 0, intro_title, "sec_intro")
    story.append(intro_p)
    story.append(HRFlowable(width="100%", thickness=1.0, color=BORDER_BLUE, spaceAfter=8))

    for p_idx, para in enumerate(content.get("introduction", [])):
        story.append(Paragraph(_safe(para), styles["lead"] if p_idx == 0 else styles["body"]))

    # ── MAIN CONTENT SECTIONS ───────────────────────────────────
    for sec in content.get("sections", []):
        section_num += 1
        heading_text = f"{section_num}. {sec['heading']}"
        kicker_text = f"SECTION {section_num:02d}" if language == "English" else f"खंड {section_num:02d}"
        story.append(Spacer(1, 3 * mm))
        story.append(Paragraph(_safe(kicker_text), styles["h1_kicker"]))
        sec_p = _tag_toc(
            Paragraph(_safe(heading_text), styles["h1"]),
            0,
            heading_text,
            f"sec_{section_num}",
        )
        story.append(sec_p)
        story.append(HRFlowable(width="100%", thickness=1.0, color=BORDER_BLUE, spaceAfter=7))

        if sec.get("overview"):
            story.append(Paragraph(_safe(sec["overview"]), styles["lead"]))

        for sub_idx, sub in enumerate(sec.get("subsections", []), start=1):
            sub_title = f"{section_num}.{sub_idx} {sub['subheading']}"
            sub_p = _tag_toc(
                Paragraph(_safe(sub_title), styles["h2"]),
                1,
                sub_title,
                f"sec_{section_num}_{sub_idx}",
            )
            story.append(sub_p)

            if sub.get("explanation"):
                story.append(Paragraph(_safe(sub["explanation"]), styles["body"]))

            for kp in sub.get("key_points", []):
                bullet_html = f"<font color='#2563EB'><b>&#8226;</b></font>&nbsp;&nbsp;{_safe(kp)}"
                story.append(Paragraph(bullet_html, styles["bullet"]))

            example = sub.get("example")
            if isinstance(example, dict) and example.get("content"):
                story.append(Spacer(1, 2.5 * mm))
                ex_box = _build_callout_box(
                    title=example.get("title", labels["example"]),
                    body=example["content"],
                    label=labels["example"],
                    styles=styles,
                    bg_color=EXAMPLE_BG,
                    accent_color=SKY,
                    content_width=content_width,
                )
                story.append(KeepTogether([ex_box, Spacer(1, 3.5 * mm)]))
            else:
                story.append(Spacer(1, 2 * mm))

        if sec.get("summary_note"):
            note_tbl = Table(
                [
                    [
                        Paragraph(
                            f"<b>{_safe(labels['note'])}</b> {_safe(sec['summary_note'])}",
                            styles["summary_note"],
                        )
                    ]
                ],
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

    # ── CONCLUSION ──────────────────────────────────────────────
    section_num += 1
    concl_title = f"{section_num}. {labels['conclusion']}"
    concl_p = _tag_toc(Paragraph(_safe(concl_title), styles["h1"]), 0, concl_title, "sec_conclusion")
    story.append(Spacer(1, 3 * mm))
    story.append(concl_p)
    story.append(HRFlowable(width="100%", thickness=1.0, color=BORDER_BLUE, spaceAfter=8))

    for para in content.get("conclusion", []):
        story.append(Paragraph(_safe(para), styles["body"]))

    # Key Takeaways box
    takeaways = content.get("key_takeaways", [])
    if takeaways:
        tk_items: list[Any] = [Paragraph(_safe(labels["takeaways"].upper()), styles["callout_label"])]
        for idx, item in enumerate(takeaways, start=1):
            tk_items.append(
                Paragraph(
                    f"<font color='#1D4ED8'><b>{idx}.</b></font>&nbsp;&nbsp;{_safe(item)}",
                    styles["callout_body"],
                )
            )
            tk_items.append(Spacer(1, 1.8 * mm))
        tk_tbl = Table([[tk_items]], colWidths=[content_width])
        tk_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), TAKEAWAY_BG),
                    ("LINEBEFORE", (0, 0), (0, -1), 3.5, PRIMARY_DARK),
                    ("BOX", (0, 0), (-1, -1), 0.7, BORDER_BLUE),
                    ("LEFTPADDING", (0, 0), (-1, -1), 13),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 13),
                    ("TOPPADDING", (0, 0), (-1, -1), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(KeepTogether([Spacer(1, 3 * mm), tk_tbl, Spacer(1, 4 * mm)]))

    # ── REFERENCES ──────────────────────────────────────────────
    refs = content.get("references", [])
    if refs:
        section_num += 1
        ref_title = f"{section_num}. {labels['references']}"
        ref_p = _tag_toc(Paragraph(_safe(ref_title), styles["h1"]), 0, ref_title, "sec_refs")
        story.append(ref_p)
        story.append(HRFlowable(width="100%", thickness=0.8, color=BORDER_LIGHT, spaceAfter=7))
        for idx, ref in enumerate(refs, start=1):
            story.append(Paragraph(f"<b>[{idx}]</b>&nbsp;&nbsp;{_safe(ref)}", styles["ref_item"]))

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
    }
