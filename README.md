# PROJECT ECHO

**Your Organization's Intelligent Memory.**

Project Echo is a simple, local-first MVP that lets you upload organizational PDF and TXT documents, index their contents in SQLite using Full-Text Search (FTS5), and ask natural-language questions answered by a locally running Ollama LLM with document name and page number citations.

---

## Features

- **Document Library**: Upload `.pdf` and `.txt` files, view uploaded documents with upload dates, and delete documents (immediately removing them from the search index).
- **Grounded AI Question Answering (Ask Echo)**: Searches indexed document pages with SQLite FTS5 and passes relevant excerpts to a local Ollama model.
- **Source Citations**: Displays the original document name and page number for every answer.
- **No Hallucinations**: If no relevant information exists in the uploaded documents, Echo informs you instead of inventing answers.
- **100% Free & Local**: Runs completely on your machine using Flask, SQLite, PyMuPDF, and Ollama.

---

## Project Structure

```text
project-echo/
├── app.py                  # Flask server and REST API endpoints
├── database.py             # SQLite + FTS5 storage and full-text search
├── document_processor.py   # PDF (PyMuPDF) and TXT text extraction
├── ai_engine.py            # Local Ollama chat integration
├── requirements.txt        # Python dependencies
├── uploads/                # Uploaded source files
├── templates/
│   └── index.html          # Dashboard HTML
├── static/
│   ├── style.css           # Dark navy theme and responsive layout
│   └── script.js           # Frontend API calls and chat UI
└── README.md
```

---

## 1. Required Python Installation

- Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/).
- Verify your installation in a terminal:

```bash
python --version
```

---

## 2. Dependency Installation

1. Open a terminal in the `project-echo` directory:

```bash
cd project-echo
```

2. Create and activate a virtual environment:

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

3. Install the required packages:

```bash
pip install -r requirements.txt
```

---

## 3. Ollama Installation and Model Setup

1. Download and install **Ollama** from [ollama.com](https://ollama.com/download).
2. Pull a local open-source LLM (for example, `llama3.2` or `mistral`):

```bash
ollama pull llama3.2
```

3. Ensure the Ollama service is running:

```bash
ollama serve
```

> **Note:** On Windows and macOS, the Ollama desktop app usually starts this background service automatically.

### Configuring the Model

By default, Project Echo uses `llama3.2` at `http://localhost:11434`. You can override either setting using environment variables before starting Flask:

**Windows (PowerShell):**
```powershell
$env:OLLAMA_MODEL = "mistral"
$env:OLLAMA_BASE_URL = "http://localhost:11434"
```

**macOS / Linux:**
```bash
export OLLAMA_MODEL="mistral"
export OLLAMA_BASE_URL="http://localhost:11434"
```

---

## 4. Starting the Flask Application

With your virtual environment activated and Ollama running, start the server:

```bash
python app.py
```

Open your browser and go to:

```text
http://127.0.0.1:5000
```

---

## 5. How to Use the Application

1. **Upload Documents**: In the **Document Library** panel, click **Upload Document** and select a `.pdf` or `.txt` file.
2. **Verify Library**: The file appears in the list with its name, upload date, and page count.
3. **Ask Questions**: Type a question in the **Ask Echo** chat input and click **Send**.
4. **Review Sources**: Echo displays an answer grounded in your documents along with source tags showing the exact document name and page number.
5. **Delete Documents**: Click **Delete** next to any document to remove it from both the library and the SQLite FTS5 search index.

---

## API Endpoints

- `GET /api/health` — Check backend and local Ollama status.
- `GET /api/documents` — List uploaded documents.
- `POST /api/documents/upload` — Upload and index a PDF or TXT file (`multipart/form-data`, field `file`).
- `DELETE /api/documents/<id>` — Delete a document and its FTS5 index entries.
- `GET /api/documents/search?q=<query>` — Retrieve matching document chunks via SQLite FTS5.
- `POST /api/ask` — Ask a question (`{"question": "..."}`) and receive a grounded AI answer with sources.
