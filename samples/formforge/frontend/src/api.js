// frontend/src/api.js

const API_BASE = "http://127.0.0.1:5001/api";

async function handleResponse(res) {
  if (!res.ok) {
    let detail;
    try {
      const data = await res.json();
      detail = data.detail || JSON.stringify(data);
    } catch {
      detail = res.statusText;
    }
    throw new Error(`API error ${res.status}: ${detail}`);
  }

  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

/* =========================
   FORMS
   Backend:
   - GET    /api/forms
   - POST   /api/forms
   - GET    /api/forms/{id}
   - PUT    /api/forms/{id}
   - DELETE /api/forms/{id}
========================= */

export async function listForms() {
  const res = await fetch(`${API_BASE}/forms`, { method: "GET" });
  return handleResponse(res);
}

export async function getForms() {
  return listForms();
}

export async function createForm(title) {
  const res = await fetch(`${API_BASE}/forms`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title }),
  });
  return handleResponse(res);
}

export async function getForm(formId) {
  const res = await fetch(`${API_BASE}/forms/${formId}`, { method: "GET" });
  return handleResponse(res);
}

export async function updateForm(formId, update) {
  const res = await fetch(`${API_BASE}/forms/${formId}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(update),
  });
  return handleResponse(res);
}

export async function deleteForm(formId) {
  const res = await fetch(`${API_BASE}/forms/${formId}`, { method: "DELETE" });
  return handleResponse(res);
}

/* =========================
   SUBMISSIONS (ADMIN)
   Backend:
   - GET  /api/forms/{id}/submissions
   - POST /api/forms/{id}/submissions
========================= */

export async function listSubmissions(formId) {
  const res = await fetch(`${API_BASE}/forms/${formId}/submissions`, { method: "GET" });
  return handleResponse(res);
}

export async function getFormSubmissions(formId) {
  return listSubmissions(formId);
}

export async function createSubmission(formId, answers) {
  const res = await fetch(`${API_BASE}/forms/${formId}/submissions`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ answers }),
  });
  return handleResponse(res);
}

/* =========================
   PUBLIC FORM
   Backend:
   - GET  /api/forms/public/{id}
   - POST /api/forms/public/{id}/submit
========================= */

export async function getPublicForm(formId) {
  const res = await fetch(`${API_BASE}/forms/public/${formId}`, { method: "GET" });
  return handleResponse(res);
}

export async function submitPublicForm(formId, answers) {
  const res = await fetch(`${API_BASE}/forms/public/${formId}/submit`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ answers }),
  });
  return handleResponse(res);
}

/* =========================
   HEALTH
========================= */

export async function apiHealth() {
  const res = await fetch(`${API_BASE}/health`, { method: "GET" });
  return handleResponse(res);
}