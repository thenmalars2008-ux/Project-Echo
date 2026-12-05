"""Document text extraction for PDF (PyMuPDF) and TXT files."""

import os
import re

import pymupdf  # PyMuPDF

ALLOWED_EXTENSIONS = {"pdf", "txt"}


def is_allowed_file(filename: str) -> bool:
    """Return True if the filename has a supported extension (.pdf or .txt)."""
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    return ext in ALLOWED_EXTENSIONS


def _clean_text(text: str) -> str:
    """Normalize line breaks and strip excessive whitespace."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def extract_text_from_pdf(file_path: str) -> tuple[str, list[tuple[int, str]], int]:
    """Extract text page-by-page from a PDF file using PyMuPDF."""
    pages: list[tuple[int, str]] = []
    with pymupdf.open(file_path) as pdf:
        if pdf.is_encrypted:
            raise ValueError("Encrypted PDF files are not supported.")

        total_pages = len(pdf)
        for page_index, page in enumerate(pdf, start=1):
            page_text = _clean_text(page.get_text("text"))
            if page_text:
                pages.append((page_index, page_text))

    if not pages:
        raise ValueError(
            "No readable text was found in this PDF. Scanned image-only PDFs are not supported."
        )

    full_text = "\n\n".join(
        f"--- Page {page_num} ---\n{text}" for page_num, text in pages
    )
    return full_text, pages, total_pages


def extract_text_from_txt(file_path: str) -> tuple[str, list[tuple[int, str]], int]:
    """Extract text from a plain-text (.txt) file."""
    with open(file_path, "rb") as f:
        raw = f.read()

    decoded = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            decoded = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if decoded is None:
        raise ValueError("Unable to decode the uploaded text file.")

    cleaned = _clean_text(decoded)
    if not cleaned:
        raise ValueError("The uploaded text file is empty.")

    return cleaned, [(1, cleaned)], 1


def process_document(file_path: str) -> tuple[str, list[tuple[int, str]], int]:
    """Extract text and page segments from a PDF or TXT file."""
    _, ext = os.path.splitext(file_path)
    ext = ext.lower()
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)
    if ext == ".txt":
        return extract_text_from_txt(file_path)
    raise ValueError("Unsupported file type. Please upload a PDF or TXT file.")
