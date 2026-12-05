"""Flask application for Project Echo MVP."""

import os
import uuid
from flask import Flask, jsonify, render_template, request
from werkzeug.utils import secure_filename

import ai_engine
import database
import document_processor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
MAX_CONTENT_LENGTH = 25 * 1024 * 1024  # 25 MB upload limit

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
database.init_db()


@app.route("/")
def index():
    """Render the Project Echo dashboard."""
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def health():
    """Return backend and Ollama connectivity status."""
    ollama_status = ai_engine.check_ollama_status()
    return jsonify({"status": "ok", "ollama": ollama_status}), 200


@app.route("/api/documents", methods=["GET"])
def get_documents():
    """List all uploaded documents."""
    docs = database.list_documents()
    return jsonify({"documents": docs}), 200


@app.route("/api/documents/upload", methods=["POST"])
def upload_document():
    """Upload, extract text from, and index a PDF or TXT document."""
    if "file" not in request.files:
        return jsonify({"error": "No file part in the request."}), 400

    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"error": "No file selected."}), 400

    original_name = os.path.basename(file.filename).strip()
    if not document_processor.is_allowed_file(original_name):
        return jsonify({"error": "Only PDF (.pdf) and text (.txt) files are supported."}), 400

    safe_name = secure_filename(original_name) or "document"
    stored_filename = f"{uuid.uuid4().hex}_{safe_name}"
    file_path = os.path.join(app.config["UPLOAD_FOLDER"], stored_filename)

    try:
        file.save(file_path)
        full_text, pages, page_count = document_processor.process_document(file_path)
        doc_record = database.save_document(
            name=original_name,
            file_path=file_path,
            extracted_text=full_text,
            pages=pages,
            page_count=page_count,
        )
        return jsonify({"message": "Document uploaded and indexed.", "document": doc_record}), 201
    except ValueError as exc:
        if os.path.exists(file_path):
            os.remove(file_path)
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        if os.path.exists(file_path):
            os.remove(file_path)
        return jsonify({"error": f"Failed to process document: {exc}"}), 500


@app.route("/api/documents/<int:doc_id>", methods=["DELETE"])
def remove_document(doc_id: int):
    """Delete an uploaded document from the database, FTS index, and disk."""
    file_path = database.delete_document(doc_id)
    if file_path is None:
        return jsonify({"error": "Document not found."}), 404

    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass

    return jsonify({"message": "Document deleted.", "id": doc_id}), 200


@app.route("/api/documents/search", methods=["GET"])
def search_document_content():
    """Retrieve relevant document chunks using SQLite FTS5."""
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify({"error": "Query parameter 'q' is required."}), 400

    try:
        limit = int(request.args.get("limit", 6))
    except ValueError:
        limit = 6

    results = database.search_documents(query, limit=max(1, min(limit, 20)))
    return jsonify({"query": query, "results": results}), 200


@app.route("/api/ask", methods=["POST"])
def ask_question():
    """Search uploaded documents and answer the user's question via Ollama."""
    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()

    if not question:
        return jsonify({"error": "Please enter a question."}), 400

    if not database.list_documents():
        return jsonify(
            {
                "answer": "Please upload at least one PDF or TXT document before asking a question.",
                "sources": [],
                "found": False,
            }
        ), 200

    retrieved_chunks = database.search_documents(question, limit=6)
    if not retrieved_chunks:
        return jsonify(
            {
                "answer": ai_engine.NO_INFO_MESSAGE,
                "sources": [],
                "found": False,
            }
        ), 200

    try:
        result = ai_engine.generate_answer(question, retrieved_chunks)
        return jsonify(result), 200
    except ai_engine.OllamaConnectionError as exc:
        return jsonify({"error": str(exc)}), 503
    except ai_engine.OllamaModelError as exc:
        return jsonify({"error": str(exc)}), 404
    except ai_engine.OllamaError as exc:
        return jsonify({"error": str(exc)}), 502


@app.errorhandler(413)
def file_too_large(_error):
    return jsonify({"error": "File is too large. Maximum allowed size is 25 MB."}), 413


if __name__ == "__main__":
    host = os.environ.get("FLASK_HOST", "127.0.0.1")
    port = int(os.environ.get("FLASK_PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host=host, port=port, debug=debug)
