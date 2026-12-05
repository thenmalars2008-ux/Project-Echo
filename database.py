"""SQLite database and FTS5 full-text search helpers for Project Echo."""

import os
import re
import sqlite3
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("ECHO_DB_PATH", os.path.join(BASE_DIR, "echo.db"))

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "both", "by", "can", "could",
    "did", "do", "does", "document", "documents", "explain", "file", "files",
    "for", "from", "give", "had", "has", "have", "how", "i", "in", "info",
    "information", "is", "it", "its", "me", "of", "on", "or", "our", "please",
    "say", "says", "show", "tell", "that", "the", "their", "them", "there",
    "these", "they", "this", "those", "to", "uploaded", "us", "was", "we",
    "were", "what", "when", "where", "which", "who", "why", "will", "with",
    "would", "you", "your",
}


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Create a SQLite connection with row access by column name."""
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: str | None = None) -> None:
    """Initialize required tables and the FTS5 search index."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                extracted_text TEXT NOT NULL,
                page_count INTEGER NOT NULL DEFAULT 1,
                upload_date TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS document_pages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                page_number INTEGER NOT NULL,
                content TEXT NOT NULL,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS document_pages_fts USING fts5(
                document_id UNINDEXED,
                document_name,
                page_number UNINDEXED,
                content
            )
            """
        )
        conn.commit()


def save_document(
    name: str,
    file_path: str,
    extracted_text: str,
    pages: list[tuple[int, str]],
    page_count: int,
    db_path: str | None = None,
) -> dict:
    """Save a processed document, its pages, and its FTS5 search entries."""
    upload_date = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO documents (name, file_path, extracted_text, page_count, upload_date)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, file_path, extracted_text, page_count, upload_date),
        )
        doc_id = cursor.lastrowid

        for page_number, page_content in pages:
            conn.execute(
                """
                INSERT INTO document_pages (document_id, page_number, content)
                VALUES (?, ?, ?)
                """,
                (doc_id, page_number, page_content),
            )
            conn.execute(
                """
                INSERT INTO document_pages_fts (document_id, document_name, page_number, content)
                VALUES (?, ?, ?, ?)
                """,
                (doc_id, name, page_number, page_content),
            )

        conn.commit()

    return {
        "id": doc_id,
        "name": name,
        "page_count": page_count,
        "upload_date": upload_date,
    }


def list_documents(db_path: str | None = None) -> list[dict]:
    """Return metadata for all uploaded documents, newest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, name, page_count, upload_date
            FROM documents
            ORDER BY id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_document(doc_id: int, db_path: str | None = None) -> dict | None:
    """Fetch a single document record by ID."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, name, file_path, extracted_text, page_count, upload_date
            FROM documents
            WHERE id = ?
            """,
            (doc_id,),
        ).fetchone()
    return dict(row) if row else None


def delete_document(doc_id: int, db_path: str | None = None) -> str | None:
    """Delete a document and its FTS5 entries; return its stored file_path or None."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT file_path FROM documents WHERE id = ?",
            (doc_id,),
        ).fetchone()
        if not row:
            return None

        file_path = row["file_path"]
        conn.execute(
            "DELETE FROM document_pages_fts WHERE document_id = ?",
            (doc_id,),
        )
        conn.execute(
            "DELETE FROM document_pages WHERE document_id = ?",
            (doc_id,),
        )
        conn.execute(
            "DELETE FROM documents WHERE id = ?",
            (doc_id,),
        )
        conn.commit()
    return file_path


def extract_search_keywords(query: str) -> list[str]:
    """Extract clean, deduplicated keywords from a natural-language query."""
    tokens = re.findall(r"[a-zA-Z0-9]+", query.lower())
    keywords: list[str] = []
    seen: set[str] = set()

    for token in tokens:
        if len(token) < 2 and not token.isdigit():
            continue
        if token in STOPWORDS or token in seen:
            continue
        seen.add(token)
        keywords.append(token)

    if not keywords:
        for token in tokens:
            if len(token) >= 2 and token not in seen:
                seen.add(token)
                keywords.append(token)

    return keywords


def _build_snippet(content: str, keywords: list[str], max_length: int = 240) -> str:
    """Create a short excerpt centered around the first keyword match."""
    clean = " ".join(content.split())
    if len(clean) <= max_length:
        return clean

    lower_clean = clean.lower()
    first_pos = -1
    for kw in keywords:
        pos = lower_clean.find(kw)
        if pos != -1 and (first_pos == -1 or pos < first_pos):
            first_pos = pos

    if first_pos == -1:
        return clean[:max_length].rstrip() + "..."

    start = max(0, first_pos - max_length // 3)
    end = min(len(clean), start + max_length)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(clean) else ""
    return f"{prefix}{clean[start:end].strip()}{suffix}"


def search_documents(query: str, limit: int = 6, db_path: str | None = None) -> list[dict]:
    """Search document pages via SQLite FTS5 and balance results across documents."""
    keywords = extract_search_keywords(query)
    if not keywords:
        return []

    fts_query = " OR ".join(f'"{kw}"' for kw in keywords)
    candidate_limit = max(limit * 4, 20)

    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                CAST(document_id AS INTEGER) AS document_id,
                document_name,
                CAST(page_number AS INTEGER) AS page_number,
                content,
                bm25(document_pages_fts) AS rank
            FROM document_pages_fts
            WHERE document_pages_fts MATCH ?
            ORDER BY rank ASC
            LIMIT ?
            """,
            (fts_query, candidate_limit),
        ).fetchall()

    if not rows:
        return []

    # Group best matches by document so multi-document questions receive coverage from each matching file.
    candidates = []
    for row in rows:
        content = row["content"]
        lower_text = f"{row['document_name']} {content}".lower()
        keyword_hits = sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}\b", lower_text))
        candidates.append(
            {
                "document_id": row["document_id"],
                "document_name": row["document_name"],
                "page_number": row["page_number"],
                "content": content,
                "snippet": _build_snippet(content, keywords),
                "keyword_hits": keyword_hits,
                "rank": row["rank"],
            }
        )

    candidates.sort(key=lambda item: (-item["keyword_hits"], item["rank"]))

    selected: list[dict] = []
    seen_pages: set[tuple[int, int]] = set()
    seen_docs: set[int] = set()

    # First pass: take the strongest page from each distinct matching document.
    for item in candidates:
        doc_id = item["document_id"]
        key = (doc_id, item["page_number"])
        if doc_id not in seen_docs and key not in seen_pages:
            selected.append(item)
            seen_docs.add(doc_id)
            seen_pages.add(key)
            if len(selected) >= limit:
                return selected

    # Second pass: fill remaining slots with next highest-scoring pages.
    for item in candidates:
        key = (item["document_id"], item["page_number"])
        if key not in seen_pages:
            selected.append(item)
            seen_pages.add(key)
            if len(selected) >= limit:
                break

    return selected
