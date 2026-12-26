# Intelligent PDF Creator

A full-stack AI-powered document studio that transforms a title, topic, and short description into a **publication-ready, multi-page PDF** complete with a designer cover page, Table of Contents, structured sections, real-world examples, running headers/footers, and page numbers — in **English or Hindi**.

Built with **Python Flask**, **Google Gemini API**, **ReportLab**, **SQLite**, and a modern **white & light-blue SaaS** frontend.

---

## Features

- **Modern SaaS Landing Page & Dashboard** — White & light-blue responsive design with collapsible sidebar navigation (`Create PDF`, `Overview`, `Document Library`, `Quick Templates`).
- **Gemini AI Structured Content** — Generates organized JSON output (`Executive Summary`, `Introduction`, numbered `Headings` & `Subheadings`, `Key Points`, `Examples`, `Conclusion`, `Key Takeaways`, and `References`).
- **Smart Bilingual Fallback** — Seamlessly falls back to rich, topic-aware English or Hindi sample content if `GEMINI_API_KEY` is missing, rate-limited, or offline.
- **Professional ReportLab PDF Engine**:
  - Designer cover page with accent graphics, document type badge, executive summary, and metadata grid
  - Multi-pass Table of Contents with accurate page numbers (where appropriate / toggleable)
  - Numbered headings, subheadings, bullet lists, shaded Example boxes, and Key Takeaways card
  - Running headers & footers with `Page X of Y` (suppressed on cover page)
  - Unicode font auto-detection for **English and Hindi (Devanagari)**
- **Preview & Download** — Inline PDF viewer, Structured Content outline tab, one-click Download, Open in New Tab, **Generate Again**, and **Reset**.
- **Document Library (SQLite)** — Search, filter by type/language, preview past PDFs, view live KPI stats, and delete records cleanly.

---

## Project Structure

```text
intelligent-pdf-creator/
├── app.py                  # Flask server, page routes, REST API endpoints
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variable template
├── README.md               # Documentation & hackathon demo guide
├── services/
│   ├── __init__.py
│   ├── ai_service.py       # Google Gemini API + bilingual Smart Fallback
│   ├── pdf_service.py      # ReportLab PDF engine (Cover, TOC, styles, Hindi fonts)
│   └── db_service.py       # SQLite persistence & dashboard statistics
├── templates/
│   ├── base.html           # Shared HTML layout & Google Fonts
│   ├── index.html          # SaaS landing page
│   └── dashboard.html      # Main workspace & preview studio
├── static/
│   ├── css/styles.css      # White & light-blue design system
│   └── js/
│       ├── landing.js      # Landing page reveal & nav effects
│       └── dashboard.js    # Form validation, API flow, preview & library CRUD
├── generated_pdfs/         # Compiled PDF output folder
└── data/                   # SQLite database (auto-created as documents.db)
```

---

## Quick Start / Installation

### Using `uv` (recommended)
```powershell
cd intelligent-pdf-creator
uv venv --python 3.12 .venv
.venv\Scripts\activate
uv pip install -r requirements.txt
```

### Or using standard `pip`
```powershell
cd intelligent-pdf-creator
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Configure Environment Variables
Copy `.env.example` to `.env` and add your Gemini API key (optional — Smart Fallback works out of the box):
```powershell
copy .env.example .env
```
Edit `.env`:
```env
GEMINI_API_KEY=your_actual_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
HOST=127.0.0.1
PORT=5000
```

### Run the Application
```powershell
python app.py
```
Open **http://127.0.0.1:5000** in your browser.

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Landing page |
| `GET` | `/dashboard` | Main PDF Creator dashboard |
| `GET` | `/api/health` | Server health & Gemini mode status |
| `GET` | `/api/stats` | Live KPI counts & type distribution |
| `GET` | `/api/templates` | Pre-built English & Hindi demo presets |
| `GET` | `/api/documents` | List/filter documents (`?search=&doc_type=&language=`) |
| `POST` | `/api/documents/generate` | Generate structured content + compile PDF + save |
| `GET` | `/api/documents/<id>` | Get full document metadata & structured JSON |
| `GET` | `/api/documents/<id>/preview` | Stream PDF inline (`application/pdf`) |
| `GET` | `/api/documents/<id>/download` | Download PDF as file attachment |
| `DELETE` | `/api/documents/<id>` | Delete DB record and PDF file from disk |

---

## 3-Minute Hackathon Demo Script

1. **Open the Landing Page** (`/`): Highlight the clean white & light-blue SaaS design, live AI status badge, and floating PDF cover preview.
2. **Click "Open Studio"** (`/dashboard`): Show the sidebar workspace (`Create PDF`, `Overview`, `Document Library`, `Quick Templates`).
3. **Generate an English Technical Report**: Click **Auto-fill demo** (or open *Quick Templates* → *Artificial Intelligence in Modern Healthcare*), keep **Include Table of Contents** enabled, and click **Generate PDF**. Point out the 4-stage loading stepper.
4. **Inspect Both Preview Tabs**:
   - **PDF Preview**: Scroll through the executive cover page, auto-generated Table of Contents with page numbers, shaded Example boxes, Key Takeaways, running headers/footers, and `Page X of Y`.
   - **Structured Content**: Show the clean JSON outline view.
5. **Show Bilingual Hindi Generation**: Switch language to **हिंदी (Hindi)**, pick the *डिजिटल भारत* template, generate, and download the Hindi PDF.
6. **Demonstrate Actions**: Show **Generate Again**, **Download PDF**, **Document Library** search/filter, and **Overview** KPI charts.
7. **Highlight Reliability**: Explain the transparent **Smart Fallback** mode — even if conference Wi-Fi or API quota drops, the app keeps delivering polished, structured PDFs.
