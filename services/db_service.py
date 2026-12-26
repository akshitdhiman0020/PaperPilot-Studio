"""SQLite persistence service for Intelligent PDF Creator."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "documents.db"


def _connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    """Create database tables and safely migrate visual-generation columns if missing."""
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                topic TEXT NOT NULL,
                description TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                language TEXT NOT NULL,
                author TEXT NOT NULL DEFAULT '',
                institution TEXT NOT NULL DEFAULT '',
                depth TEXT NOT NULL DEFAULT 'Standard',
                include_toc INTEGER NOT NULL DEFAULT 1,
                include_images INTEGER NOT NULL DEFAULT 1,
                include_diagrams INTEGER NOT NULL DEFAULT 1,
                include_charts INTEGER NOT NULL DEFAULT 1,
                visual_density TEXT NOT NULL DEFAULT 'Medium',
                source TEXT NOT NULL DEFAULT 'fallback',
                fallback_reason TEXT NOT NULL DEFAULT '',
                model_used TEXT NOT NULL DEFAULT '',
                filename TEXT NOT NULL,
                page_count INTEGER NOT NULL DEFAULT 1,
                file_size_bytes INTEGER NOT NULL DEFAULT 0,
                content_json TEXT NOT NULL,
                visual_summary_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """
        )
        # Safe additive migration for pre-existing databases
        existing_cols = {row["name"] for row in conn.execute("PRAGMA table_info(documents)").fetchall()}
        migrations = {
            "include_images": "INTEGER NOT NULL DEFAULT 1",
            "include_diagrams": "INTEGER NOT NULL DEFAULT 1",
            "include_charts": "INTEGER NOT NULL DEFAULT 1",
            "visual_density": "TEXT NOT NULL DEFAULT 'Medium'",
            "visual_summary_json": "TEXT NOT NULL DEFAULT '{}'",
        }
        for col, col_def in migrations.items():
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE documents ADD COLUMN {col} {col_def}")
        conn.commit()


def _parse_visual_summary(raw_json: Any, doc_id: int) -> dict[str, Any]:
    default = {
        "asset_dir": "",
        "photos_count": 0,
        "diagrams_count": 0,
        "charts_count": 0,
        "tables_count": 0,
        "total_visuals": 0,
        "credits": [],
        "items": [],
    }
    if not raw_json:
        return default
    try:
        parsed = json.loads(raw_json) if isinstance(raw_json, str) else dict(raw_json)
    except (TypeError, json.JSONDecodeError, ValueError):
        return default
    if not isinstance(parsed, dict):
        return default
    summary = {**default, **parsed}
    items = []
    for item in summary.get("items") or []:
        if not isinstance(item, dict):
            continue
        item_copy = dict(item)
        fname = item_copy.get("asset_filename") or ""
        item_copy["preview_url"] = f"/api/documents/{doc_id}/visuals/{fname}" if fname else ""
        items.append(item_copy)
    summary["items"] = items
    return summary


def _row_to_dict(row: sqlite3.Row, include_content: bool = False) -> dict[str, Any]:
    keys = set(row.keys())
    vs_raw = row["visual_summary_json"] if "visual_summary_json" in keys else "{}"
    visual_summary = _parse_visual_summary(vs_raw, row["id"])

    data = {
        "id": row["id"],
        "title": row["title"],
        "topic": row["topic"],
        "description": row["description"],
        "doc_type": row["doc_type"],
        "language": row["language"],
        "author": row["author"],
        "institution": row["institution"],
        "depth": row["depth"],
        "include_toc": bool(row["include_toc"]),
        "include_images": bool(row["include_images"]) if "include_images" in keys else False,
        "include_diagrams": bool(row["include_diagrams"]) if "include_diagrams" in keys else False,
        "include_charts": bool(row["include_charts"]) if "include_charts" in keys else False,
        "visual_density": row["visual_density"] if "visual_density" in keys else "Medium",
        "visual_summary": visual_summary,
        "source": row["source"],
        "fallback_reason": row["fallback_reason"],
        "model_used": row["model_used"],
        "filename": row["filename"],
        "page_count": row["page_count"],
        "file_size_bytes": row["file_size_bytes"],
        "created_at": row["created_at"],
        "preview_url": f"/api/documents/{row['id']}/preview",
        "download_url": f"/api/documents/{row['id']}/download",
    }
    if include_content:
        try:
            data["content"] = json.loads(row["content_json"])
        except (TypeError, json.JSONDecodeError):
            data["content"] = {}
    return data


def create_document(record: dict[str, Any], db_path: Path = DB_PATH) -> dict[str, Any]:
    """Insert a newly generated document record and return it."""
    created_at = datetime.now(timezone.utc).isoformat()
    visual_summary = record.get("visual_summary") or {}
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO documents (
                title, topic, description, doc_type, language, author, institution,
                depth, include_toc, include_images, include_diagrams, include_charts,
                visual_density, source, fallback_reason, model_used,
                filename, page_count, file_size_bytes, content_json,
                visual_summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["title"],
                record["topic"],
                record["description"],
                record["doc_type"],
                record["language"],
                record.get("author", ""),
                record.get("institution", ""),
                record.get("depth", "Standard"),
                1 if record.get("include_toc", True) else 0,
                1 if record.get("include_images", True) else 0,
                1 if record.get("include_diagrams", True) else 0,
                1 if record.get("include_charts", True) else 0,
                record.get("visual_density", "Medium"),
                record.get("source", "fallback"),
                record.get("fallback_reason", ""),
                record.get("model_used", ""),
                record["filename"],
                int(record.get("page_count", 1)),
                int(record.get("file_size_bytes", 0)),
                json.dumps(record["content"], ensure_ascii=False),
                json.dumps(visual_summary, ensure_ascii=False),
                created_at,
            ),
        )
        conn.commit()
        doc_id = cursor.lastrowid
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    return _row_to_dict(row, include_content=True)


def list_documents(
    search: str = "",
    doc_type: str = "",
    language: str = "",
    limit: int = 100,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    """Return documents matching optional search and filter parameters."""
    clauses: list[str] = []
    params: list[Any] = []

    if search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(title LIKE ? OR topic LIKE ? OR description LIKE ?)")
        params.extend([like, like, like])
    if doc_type.strip() and doc_type.strip().lower() != "all":
        clauses.append("doc_type = ?")
        params.append(doc_type.strip())
    if language.strip() and language.strip().lower() != "all":
        clauses.append("language = ?")
        params.append(language.strip())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(limit, 500)))

    with _connect(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM documents {where_sql} ORDER BY id DESC LIMIT ?",
            params,
        ).fetchall()
    return [_row_to_dict(row, include_content=False) for row in rows]


def get_document(doc_id: int, include_content: bool = True, db_path: Path = DB_PATH) -> Optional[dict[str, Any]]:
    """Return a single document record by ID, or None if not found."""
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if row is None:
        return None
    return _row_to_dict(row, include_content=include_content)


def delete_document(doc_id: int, db_path: Path = DB_PATH) -> Optional[dict[str, Any]]:
    """Delete a document record by ID and return the deleted record metadata."""
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if row is None:
            return None
        record = _row_to_dict(row, include_content=False)
        conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        conn.commit()
    return record


def get_stats(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Compute aggregate dashboard KPIs from the database."""
    with _connect(db_path) as conn:
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total_documents,
                COALESCE(SUM(page_count), 0) AS total_pages,
                COALESCE(SUM(file_size_bytes), 0) AS total_bytes,
                SUM(CASE WHEN source = 'gemini' THEN 1 ELSE 0 END) AS ai_generated,
                SUM(CASE WHEN source = 'fallback' THEN 1 ELSE 0 END) AS fallback_generated,
                SUM(CASE WHEN language = 'English' THEN 1 ELSE 0 END) AS english_count,
                SUM(CASE WHEN language = 'Hindi' THEN 1 ELSE 0 END) AS hindi_count
            FROM documents
            """
        ).fetchone()
        type_rows = conn.execute(
            """
            SELECT doc_type, COUNT(*) AS count
            FROM documents
            GROUP BY doc_type
            ORDER BY count DESC
            """
        ).fetchall()
        vs_rows = conn.execute("SELECT visual_summary_json FROM documents").fetchall()

    total_photos = 0
    total_diagrams = 0
    total_charts = 0
    total_tables = 0
    for r in vs_rows:
        try:
            vs = json.loads(r["visual_summary_json"] or "{}")
            total_photos += int(vs.get("photos_count", 0))
            total_diagrams += int(vs.get("diagrams_count", 0))
            total_charts += int(vs.get("charts_count", 0))
            total_tables += int(vs.get("tables_count", 0))
        except Exception:
            continue

    return {
        "total_documents": int(totals["total_documents"] or 0),
        "total_pages": int(totals["total_pages"] or 0),
        "total_bytes": int(totals["total_bytes"] or 0),
        "ai_generated": int(totals["ai_generated"] or 0),
        "fallback_generated": int(totals["fallback_generated"] or 0),
        "english_count": int(totals["english_count"] or 0),
        "hindi_count": int(totals["hindi_count"] or 0),
        "total_photos": total_photos,
        "total_diagrams": total_diagrams,
        "total_charts": total_charts,
        "total_tables": total_tables,
        "by_type": [{"doc_type": r["doc_type"], "count": int(r["count"])} for r in type_rows],
    }
