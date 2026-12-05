const fileInput = document.getElementById("fileInput");
const uploadBtn = document.getElementById("uploadBtn");
const uploadFeedback = document.getElementById("uploadFeedback");
const documentList = document.getElementById("documentList");
const emptyLibraryState = document.getElementById("emptyLibraryState");

const askForm = document.getElementById("askForm");
const questionInput = document.getElementById("questionInput");
const sendBtn = document.getElementById("sendBtn");
const chatMessages = document.getElementById("chatMessages");

const ollamaStatus = document.getElementById("ollamaStatus");
const ollamaStatusText = document.getElementById("ollamaStatusText");

function showFeedback(message, type = "success") {
  uploadFeedback.textContent = message;
  uploadFeedback.className = `feedback-banner ${type}`;
}

function clearFeedback() {
  uploadFeedback.textContent = "";
  uploadFeedback.className = "feedback-banner hidden";
}

function formatUploadDate(utcDateStr) {
  if (!utcDateStr) return "Unknown date";
  const isoCandidate = utcDateStr.replace(" UTC", "Z").replace(" ", "T");
  const parsed = new Date(isoCandidate);
  if (Number.isNaN(parsed.getTime())) {
    return utcDateStr;
  }
  return parsed.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

async function checkHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    const ollama = data.ollama || {};

    if (ollama.reachable && ollama.model_installed) {
      ollamaStatus.className = "status-pill online";
      ollamaStatusText.textContent = `Ollama ready (${ollama.configured_model})`;
    } else if (ollama.reachable) {
      ollamaStatus.className = "status-pill warning";
      ollamaStatusText.textContent = `Model missing: ${ollama.configured_model}`;
    } else {
      ollamaStatus.className = "status-pill offline";
      ollamaStatusText.textContent = "Ollama offline";
    }
  } catch {
    ollamaStatus.className = "status-pill offline";
    ollamaStatusText.textContent = "Backend unreachable";
  }
}

async function loadDocuments() {
  try {
    const res = await fetch("/api/documents");
    const data = await res.json();
    renderDocuments(data.documents || []);
  } catch {
    showFeedback("Failed to load uploaded documents.", "error");
  }
}

function renderDocuments(documents) {
  documentList.innerHTML = "";

  if (!documents.length) {
    emptyLibraryState.classList.remove("hidden");
    return;
  }

  emptyLibraryState.classList.add("hidden");

  documents.forEach((doc) => {
    const li = document.createElement("li");
    li.className = "document-item";

    const info = document.createElement("div");
    info.className = "document-info";

    const nameEl = document.createElement("div");
    nameEl.className = "document-name";
    nameEl.textContent = doc.name;

    const metaEl = document.createElement("div");
    metaEl.className = "document-meta";
    const pageLabel = doc.page_count === 1 ? "1 page" : `${doc.page_count} pages`;
    metaEl.textContent = `Uploaded ${formatUploadDate(doc.upload_date)} • ${pageLabel}`;

    info.appendChild(nameEl);
    info.appendChild(metaEl);

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "btn btn-delete";
    deleteBtn.textContent = "Delete";
    deleteBtn.addEventListener("click", () => handleDelete(doc.id, doc.name, deleteBtn));

    li.appendChild(info);
    li.appendChild(deleteBtn);
    documentList.appendChild(li);
  });
}

async function handleUpload(file) {
  if (!file) return;
  clearFeedback();

  const formData = new FormData();
  formData.append("file", file);

  uploadBtn.disabled = true;
  uploadBtn.textContent = "Uploading...";

  try {
    const res = await fetch("/api/documents/upload", {
      method: "POST",
      body: formData,
    });
    const data = await res.json();

    if (!res.ok) {
      showFeedback(data.error || "Upload failed.", "error");
      return;
    }

    showFeedback(`Uploaded "${data.document.name}" successfully.`, "success");
    await loadDocuments();
  } catch {
    showFeedback("Network error while uploading document.", "error");
  } finally {
    uploadBtn.disabled = false;
    uploadBtn.textContent = "Upload Document";
    fileInput.value = "";
  }
}

async function handleDelete(docId, docName, buttonEl) {
  clearFeedback();
  buttonEl.disabled = true;
  buttonEl.textContent = "Deleting...";

  try {
    const res = await fetch(`/api/documents/${docId}`, {
      method: "DELETE",
    });
    const data = await res.json();

    if (!res.ok) {
      showFeedback(data.error || "Failed to delete document.", "error");
      buttonEl.disabled = false;
      buttonEl.textContent = "Delete";
      return;
    }

    showFeedback(`Deleted "${docName}".`, "success");
    await loadDocuments();
  } catch {
    showFeedback("Network error while deleting document.", "error");
    buttonEl.disabled = false;
    buttonEl.textContent = "Delete";
  }
}

function appendMessage(role, text, sources = [], isError = false) {
  const wrapper = document.createElement("div");
  wrapper.className = `message message-${role}${isError ? " message-error" : ""}`;

  const label = document.createElement("div");
  label.className = "message-label";
  label.textContent = role === "user" ? "You" : "Echo";

  const bubble = document.createElement("div");
  bubble.className = "message-bubble";
  bubble.textContent = text;

  if (sources && sources.length > 0) {
    const sourcesBox = document.createElement("div");
    sourcesBox.className = "sources-box";

    const sourcesTitle = document.createElement("div");
    sourcesTitle.className = "sources-title";
    sourcesTitle.textContent = "Sources";

    const sourcesList = document.createElement("div");
    sourcesList.className = "sources-list";

    sources.forEach((src) => {
      const tag = document.createElement("span");
      tag.className = "source-tag";
      tag.textContent = `${src.document_name} — Page ${src.page_number}`;
      if (src.snippet) {
        tag.title = src.snippet;
      }
      sourcesList.appendChild(tag);
    });

    sourcesBox.appendChild(sourcesTitle);
    sourcesBox.appendChild(sourcesList);
    bubble.appendChild(sourcesBox);
  }

  wrapper.appendChild(label);
  wrapper.appendChild(bubble);
  chatMessages.appendChild(wrapper);
  chatMessages.scrollTop = chatMessages.scrollHeight;
  return wrapper;
}

uploadBtn.addEventListener("click", () => {
  fileInput.click();
});

fileInput.addEventListener("change", () => {
  if (fileInput.files.length > 0) {
    handleUpload(fileInput.files[0]);
  }
});

askForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question) return;

  appendMessage("user", question);
  questionInput.value = "";
  questionInput.disabled = true;
  sendBtn.disabled = true;
  sendBtn.textContent = "Thinking...";

  const loadingMsg = appendMessage("assistant", "Searching documents and generating answer...");

  try {
    const res = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const data = await res.json();
    loadingMsg.remove();

    if (!res.ok) {
      appendMessage("assistant", data.error || "Unable to answer question.", [], true);
    } else {
      appendMessage("assistant", data.answer, data.sources || [], false);
    }
  } catch {
    loadingMsg.remove();
    appendMessage("assistant", "Network error while contacting the server.", [], true);
  } finally {
    questionInput.disabled = false;
    sendBtn.disabled = false;
    sendBtn.textContent = "Send";
    questionInput.focus();
  }
});

document.addEventListener("DOMContentLoaded", () => {
  checkHealth();
  loadDocuments();
});
