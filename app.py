"""Flask backend for Intelligent PDF Creator."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, send_file

from services.ai_service import (
    DEMO_TEMPLATES,
    VALID_DEPTHS,
    VALID_DOC_TYPES,
    VALID_LANGUAGES,
    VALID_VISUAL_DENSITIES,
    generate_structured_content,
    get_gemini_status,
)
from services.db_service import (
    create_document,
    delete_document,
    get_document,
    get_stats,
    init_db,
    list_documents,
)
from services.pdf_service import ASSETS_ROOT, OUTPUT_DIR, generate_pdf

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-intelligent-pdf-creator-key")
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024  # 2 MB JSON payload limit

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    init_db()

    # ── Page Routes ─────────────────────────────────────────────
    @app.route("/")
    def landing():
        return render_template(
            "index.html",
            ai_status=get_gemini_status(),
            templates=DEMO_TEMPLATES[:4],
        )

    @app.route("/dashboard")
    def dashboard():
        return render_template(
            "dashboard.html",
            ai_status=get_gemini_status(),
            doc_types=VALID_DOC_TYPES,
            languages=VALID_LANGUAGES,
            depths=VALID_DEPTHS,
            visual_densities=VALID_VISUAL_DENSITIES,
            templates=DEMO_TEMPLATES,
        )

    # ── API Routes ──────────────────────────────────────────────
    @app.route("/api/health", methods=["GET"])
    def api_health():
        return jsonify(
            {
                "status": "ok",
                "app": "Intelligent PDF Creator",
                "gemini": get_gemini_status(),
            }
        )

    @app.route("/api/stats", methods=["GET"])
    def api_stats():
        stats = get_stats()
        stats["gemini"] = get_gemini_status()
        return jsonify(stats)

    @app.route("/api/templates", methods=["GET"])
    def api_templates():
        return jsonify({"templates": DEMO_TEMPLATES})

    @app.route("/api/documents", methods=["GET"])
    def api_list_documents():
        search = request.args.get("search", "")
        doc_type = request.args.get("doc_type", "")
        language = request.args.get("language", "")
        docs = list_documents(search=search, doc_type=doc_type, language=language)
        return jsonify({"documents": docs, "count": len(docs)})

    @app.route("/api/documents/generate", methods=["POST"])
    def api_generate_document():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Invalid JSON request body."}), 400

        title = str(payload.get("title", "")).strip()
        topic = str(payload.get("topic", "")).strip()
        description = str(payload.get("description", "")).strip()
        doc_type = str(payload.get("doc_type", "Report")).strip()
        language = str(payload.get("language", "English")).strip()
        author = str(payload.get("author", "")).strip()
        institution = str(payload.get("institution", "")).strip()
        depth = str(payload.get("depth", "Standard")).strip()
        include_toc_raw = payload.get("include_toc", None)
        include_images = bool(payload.get("include_images", True))
        include_diagrams = bool(payload.get("include_diagrams", True))
        include_charts = bool(payload.get("include_charts", True))
        visual_density = str(payload.get("visual_density", "Medium")).strip()
        if visual_density not in VALID_VISUAL_DENSITIES:
            visual_density = "Medium"

        errors: dict[str, str] = {}
        if len(title) < 3:
            errors["title"] = "Please enter a document title (at least 3 characters)."
        if len(topic) < 3:
            errors["topic"] = "Please enter a clear topic (at least 3 characters)."
        if len(description) < 12:
            errors["description"] = "Please provide a brief description (at least 12 characters)."
        if doc_type not in VALID_DOC_TYPES:
            errors["doc_type"] = f"Document type must be one of: {', '.join(VALID_DOC_TYPES)}."
        if language not in VALID_LANGUAGES:
            errors["language"] = f"Language must be one of: {', '.join(VALID_LANGUAGES)}."
        if depth not in VALID_DEPTHS:
            depth = "Standard"

        if errors:
            return jsonify({"error": "Please fix the highlighted fields.", "fields": errors}), 400

        if include_toc_raw is None:
            include_toc = doc_type in {"Report", "Project Report", "Study Material"}
        else:
            include_toc = bool(include_toc_raw)

        params = {
            "title": title[:160],
            "topic": topic[:220],
            "description": description[:2000],
            "doc_type": doc_type,
            "language": language,
            "author": author[:100],
            "institution": institution[:120],
            "depth": depth,
            "include_toc": include_toc,
            "include_images": include_images,
            "include_diagrams": include_diagrams,
            "include_charts": include_charts,
            "visual_density": visual_density,
        }

        try:
            ai_result = generate_structured_content(params)
            pdf_meta = generate_pdf(params, ai_result["content"], output_dir=OUTPUT_DIR)
            record = create_document(
                {
                    **params,
                    "source": ai_result["source"],
                    "model_used": ai_result["model_used"],
                    "fallback_reason": ai_result["fallback_reason"],
                    "filename": pdf_meta["filename"],
                    "page_count": pdf_meta["page_count"],
                    "file_size_bytes": pdf_meta["file_size_bytes"],
                    "content": ai_result["content"],
                    "visual_summary": pdf_meta.get("visual_summary", {}),
                }
            )
            return jsonify({"document": record}), 201
        except Exception as exc:
            app.logger.exception("PDF generation failed")
            return jsonify({"error": f"Failed to generate PDF: {str(exc)}"}), 500

    @app.route("/api/documents/<int:doc_id>", methods=["GET"])
    def api_get_document(doc_id: int):
        doc = get_document(doc_id, include_content=True)
        if not doc:
            return jsonify({"error": "Document not found."}), 404
        return jsonify({"document": doc})

    def _resolve_pdf_path(filename: str) -> Path | None:
        safe_name = os.path.basename(filename)
        if safe_name != filename:
            return None
        path = (OUTPUT_DIR / safe_name).resolve()
        try:
            path.relative_to(OUTPUT_DIR.resolve())
        except ValueError:
            return None
        return path if path.exists() else None

    @app.route("/api/documents/<int:doc_id>/preview", methods=["GET"])
    def api_preview_document(doc_id: int):
        doc = get_document(doc_id, include_content=False)
        if not doc:
            return jsonify({"error": "Document not found."}), 404
        pdf_path = _resolve_pdf_path(doc["filename"])
        if not pdf_path:
            return jsonify({"error": "PDF file is missing from disk."}), 404
        return send_file(
            pdf_path,
            mimetype="application/pdf",
            as_attachment=False,
            download_name=doc["filename"],
        )

    @app.route("/api/documents/<int:doc_id>/download", methods=["GET"])
    def api_download_document(doc_id: int):
        doc = get_document(doc_id, include_content=False)
        if not doc:
            return jsonify({"error": "Document not found."}), 404
        pdf_path = _resolve_pdf_path(doc["filename"])
        if not pdf_path:
            return jsonify({"error": "PDF file is missing from disk."}), 404
        return send_file(
            pdf_path,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=doc["filename"],
        )

    @app.route("/api/documents/<int:doc_id>/visuals/<asset_name>", methods=["GET"])
    def api_document_visual(doc_id: int, asset_name: str):
        doc = get_document(doc_id, include_content=False)
        if not doc:
            return jsonify({"error": "Document not found."}), 404
        asset_dir = (doc.get("visual_summary") or {}).get("asset_dir") or ""
        safe_dir = os.path.basename(asset_dir)
        safe_file = os.path.basename(asset_name)
        if not safe_dir or safe_dir != asset_dir or safe_file != asset_name:
            return jsonify({"error": "Invalid visual asset reference."}), 400
        asset_path = (ASSETS_ROOT / safe_dir / safe_file).resolve()
        try:
            asset_path.relative_to(ASSETS_ROOT.resolve())
        except ValueError:
            return jsonify({"error": "Invalid visual asset path."}), 400
        if not asset_path.exists():
            return jsonify({"error": "Visual asset not found."}), 404
        mime = "image/jpeg" if asset_path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
        return send_file(asset_path, mimetype=mime, as_attachment=False)

    @app.route("/api/documents/<int:doc_id>", methods=["DELETE"])
    def api_delete_document(doc_id: int):
        deleted = delete_document(doc_id)
        if not deleted:
            return jsonify({"error": "Document not found."}), 404
        pdf_path = _resolve_pdf_path(deleted["filename"])
        if pdf_path:
            try:
                pdf_path.unlink()
            except OSError:
                pass
        asset_dir = (deleted.get("visual_summary") or {}).get("asset_dir") or ""
        if asset_dir and os.path.basename(asset_dir) == asset_dir:
            target_dir = (ASSETS_ROOT / asset_dir).resolve()
            try:
                target_dir.relative_to(ASSETS_ROOT.resolve())
                if target_dir.exists():
                    shutil.rmtree(target_dir, ignore_errors=True)
            except ValueError:
                pass
        return jsonify({"deleted": True, "id": doc_id})

    # ── Error Handlers ──────────────────────────────────────────
    @app.errorhandler(404)
    def handle_404(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "API endpoint not found."}), 404
        return render_template("index.html", ai_status=get_gemini_status(), templates=DEMO_TEMPLATES[:4]), 404

    @app.errorhandler(500)
    def handle_500(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error occurred."}), 500
        return "Internal Server Error", 500

    return app


app = create_app()


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "true").lower() in {"1", "true", "yes"}
    print(f"\n  Intelligent PDF Creator running at: http://{host}:{port}\n")
    app.run(host=host, port=port, debug=debug)
