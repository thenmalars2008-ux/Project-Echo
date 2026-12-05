"""Local Ollama LLM integration for grounded question answering."""

import os
import requests

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2")
OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", "120"))

NO_INFO_MESSAGE = "No relevant information was found in the uploaded documents."
MAX_CHUNK_CHARS = 2500

SYSTEM_PROMPT = f"""You are Echo, an intelligent organizational memory assistant.
Answer the user's question using ONLY the provided document excerpts.

Strict rules:
1. Never invent, assume, or extrapolate information not explicitly stated in the excerpts.
2. Do not use outside knowledge.
3. If the excerpts do not contain the answer to the user's question, respond with EXACTLY:
{NO_INFO_MESSAGE}
4. When the answer is present in the excerpts, provide a clear, concise, and helpful answer grounded strictly in those excerpts.
5. If relevant facts come from multiple documents, combine them accurately and cite the document name and page number naturally."""


class OllamaError(Exception):
    """Base error for Ollama communication issues."""


class OllamaConnectionError(OllamaError):
    """Raised when the local Ollama server cannot be reached."""


class OllamaModelError(OllamaError):
    """Raised when the configured Ollama model is unavailable."""


def check_ollama_status() -> dict:
    """Check whether Ollama is reachable and list locally installed models."""
    try:
        response = requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=3)
        response.raise_for_status()
        data = response.json()
        models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
        return {
            "reachable": True,
            "configured_model": OLLAMA_MODEL,
            "available_models": models,
            "model_installed": any(
                m == OLLAMA_MODEL or m.startswith(f"{OLLAMA_MODEL}:")
                for m in models
            ),
        }
    except requests.RequestException as exc:
        return {
            "reachable": False,
            "configured_model": OLLAMA_MODEL,
            "available_models": [],
            "model_installed": False,
            "error": str(exc),
        }


def _format_context(chunks: list[dict]) -> str:
    """Format retrieved SQLite FTS5 chunks with document name and page number."""
    blocks = []
    for idx, chunk in enumerate(chunks, start=1):
        content = chunk["content"]
        if len(content) > MAX_CHUNK_CHARS:
            content = content[:MAX_CHUNK_CHARS].rstrip() + "..."
        blocks.append(
            f"[Excerpt {idx} | Document: {chunk['document_name']} | Page: {chunk['page_number']}]\n"
            f"{content}"
        )
    return "\n\n".join(blocks)


def _deduplicate_sources(chunks: list[dict]) -> list[dict]:
    """Return unique (document_id, page_number) source references in relevance order."""
    sources: list[dict] = []
    seen: set[tuple[int, int]] = set()
    for chunk in chunks:
        key = (chunk["document_id"], chunk["page_number"])
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            {
                "document_id": chunk["document_id"],
                "document_name": chunk["document_name"],
                "page_number": chunk["page_number"],
                "snippet": chunk.get("snippet", ""),
            }
        )
    return sources


def generate_answer(question: str, retrieved_chunks: list[dict]) -> dict:
    """Generate a grounded answer from retrieved chunks using Ollama."""
    if not retrieved_chunks:
        return {
            "answer": NO_INFO_MESSAGE,
            "sources": [],
            "found": False,
            "model": OLLAMA_MODEL,
        }

    context = _format_context(retrieved_chunks)
    user_prompt = (
        f"Document Excerpts:\n{context}\n\n"
        f"Question: {question}\n\n"
        "Answer based strictly on the document excerpts above:"
    )

    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "options": {
            "temperature": 0.1,
        },
    }

    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json=payload,
            timeout=OLLAMA_TIMEOUT,
        )
    except requests.ConnectionError as exc:
        raise OllamaConnectionError(
            f"Cannot connect to Ollama at {OLLAMA_BASE_URL}. Ensure Ollama is running (e.g. 'ollama serve')."
        ) from exc
    except requests.Timeout as exc:
        raise OllamaError(
            f"Ollama timed out after {OLLAMA_TIMEOUT} seconds while generating an answer."
        ) from exc
    except requests.RequestException as exc:
        raise OllamaError(f"Failed to communicate with Ollama: {exc}") from exc

    if response.status_code == 404:
        raise OllamaModelError(
            f"Ollama model '{OLLAMA_MODEL}' was not found. Pull it first with: ollama pull {OLLAMA_MODEL}"
        )

    if not response.ok:
        detail = response.text
        try:
            detail = response.json().get("error", detail)
        except ValueError:
            pass
        if "not found" in str(detail).lower():
            raise OllamaModelError(
                f"Ollama model '{OLLAMA_MODEL}' was not found. Pull it first with: ollama pull {OLLAMA_MODEL}"
            )
        raise OllamaError(f"Ollama returned error ({response.status_code}): {detail}")

    data = response.json()
    answer = data.get("message", {}).get("content", "").strip()
    if not answer:
        raise OllamaError("Ollama returned an empty response.")

    if "no relevant information was found" in answer.lower():
        return {
            "answer": NO_INFO_MESSAGE,
            "sources": [],
            "found": False,
            "model": OLLAMA_MODEL,
        }

    return {
        "answer": answer,
        "sources": _deduplicate_sources(retrieved_chunks),
        "found": True,
        "model": OLLAMA_MODEL,
    }
