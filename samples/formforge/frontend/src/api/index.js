// frontend/src/api/index.js

const API_BASE = "http://127.0.0.1:5001/api";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });

  if (!res.ok) {
    let detail = "";
    try {
      const data = await res.json();
      detail = data?.detail ? String(data.detail) : JSON.stringify(data);
    } catch {
      try {
        detail = await res.text();
      } catch {
        detail = res.statusText || "Request failed";
      }
    }
    throw new Error(`API error ${res.status}: ${detail}`);
  }

  // allow empty responses
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

/* ---------- FORMS ---------- */

// GET /api/forms/
export function listForms() {
  return request("/forms/");
}

// Back-compat alias (some pages import getForms)
export function getForms() {
  return listForms();
}

// GET /api/forms/{formId}
export function getForm(formId) {
  return request(`/forms/${formId}`);
}

// POST /api/forms/
export function createForm(input) {
  // allow createForm("My Form") or createForm({ title: "My Form" })
  const payload =
    typeof input === "string" ? { title: input } : (input || { title: "" });

  return request("/forms/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// PUT /api/forms/{formId}
export function updateForm(formId, data) {
  return request(`/forms/${formId}`, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

// DELETE /api/forms/{formId} (optional; only if backend supports)
export function deleteForm(formId) {
  return request(`/forms/${formId}`, { method: "DELETE" });
}

/* ---------- SUBMISSIONS ---------- */

// GET /api/forms/{formId}/submissions
export function listSubmissions(formId) {
  return request(`/forms/${formId}/submissions`);
}

// Back-compat alias used by SubmissionsPage
export function getFormSubmissions(formId) {
  return listSubmissions(formId);
}

// POST /api/forms/{formId}/submissions (admin/internal)
export function createSubmission(formId, answers) {
  return request(`/forms/${formId}/submissions`, {
    method: "POST",
    body: JSON.stringify({ answers }),
  });
}

/* ---------- PUBLIC FORMS ---------- */

// GET /api/forms/public/{formId}
export function getPublicForm(formId) {
  return request(`/forms/public/${formId}`);
}

// POST /api/forms/public/{formId}/submit
export function submitPublicForm(formId, answers) {
  return request(`/forms/public/${formId}/submit`, {
    method: "POST",
    body: JSON.stringify({ answers }),
  });
}

/* ---------- HEALTH ---------- */

// GET /api/health
export function apiHealth() {
  return request(`/health`);
}

export default {
  listForms,
  getForms,
  getForm,
  createForm,
  updateForm,
  deleteForm,
  listSubmissions,
  getFormSubmissions,
  createSubmission,
  getPublicForm,
  submitPublicForm,
  apiHealth,
};