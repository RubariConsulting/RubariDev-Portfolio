import React, { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { getPublicForm, submitPublicForm } from "../api";

function applyTheme(mode) {
  const root = document.documentElement;

  if (mode === "light") {
    root.style.setProperty("--bg", "#f6f7fb");
    root.style.setProperty("--bg-elevated", "#ffffff");
    root.style.setProperty("--bg-elevated-soft", "#f3f4f6");
    root.style.setProperty("--border-subtle", "rgba(15, 23, 42, 0.18)");
    root.style.setProperty("--text-main", "#0b1220");
    root.style.setProperty("--text-muted", "rgba(15, 23, 42, 0.62)");
    root.style.setProperty("--danger-soft", "rgba(239, 68, 68, 0.12)");
  } else {
    root.style.setProperty("--bg", "#05070b");
    root.style.setProperty("--bg-elevated", "#111827");
    root.style.setProperty("--bg-elevated-soft", "#0b1220");
    root.style.setProperty("--border-subtle", "rgba(148, 163, 184, 0.35)");
    root.style.setProperty("--text-main", "#e5e7eb");
    root.style.setProperty("--text-muted", "#9ca3af");
    root.style.setProperty("--danger-soft", "rgba(239, 68, 68, 0.2)");
  }

  try {
    localStorage.setItem("ff_theme", mode);
  } catch {}
}

function getSavedTheme() {
  try {
    return localStorage.getItem("ff_theme") || "dark";
  } catch {
    return "dark";
  }
}

function PublicFormPage() {
  const { formId } = useParams();

  const [form, setForm] = useState(null);
  const [answers, setAnswers] = useState({});
  const [touched, setTouched] = useState({});

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const [error, setError] = useState("");
  const [submitted, setSubmitted] = useState(false);

  const [theme, setTheme] = useState(getSavedTheme());

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  useEffect(() => {
    async function load() {
      try {
        setLoading(true);
        setError("");
        const data = await getPublicForm(formId);
        setForm(data);
        setAnswers({});
        setTouched({});
        setSubmitted(false);
      } catch (err) {
        setError(err?.message || "Failed to load form");
      } finally {
        setLoading(false);
      }
    }

    if (formId) load();
    else {
      setError("Missing form id in URL.");
      setLoading(false);
    }
  }, [formId]);

  const fields = useMemo(
    () => (Array.isArray(form?.fields) ? form.fields : []),
    [form]
  );

  function setFieldValue(field, value, checked) {
    setAnswers((prev) => ({
      ...prev,
      [field.id]: field.type === "checkbox" ? !!checked : value,
    }));
  }

  function markTouched(fieldId) {
    setTouched((prev) => ({ ...prev, [fieldId]: true }));
  }

  function isMissingRequired(field) {
    if (!field?.required) return false;
    const v = answers[field.id];
    if (field.type === "checkbox") return !v;
    return v === undefined || v === null || String(v).trim() === "";
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (!form) return;

    const touchedAll = {};
    fields.forEach((f) => (touchedAll[f.id] = true));
    setTouched(touchedAll);

    const missing = fields.filter((f) => isMissingRequired(f));
    if (missing.length > 0) {
      setError("Please fill in all required fields before submitting.");
      return;
    }

    try {
      setSubmitting(true);
      setError("");
      await submitPublicForm(formId, answers);
      setSubmitted(true);
    } catch (err) {
      setError(err?.message || "Failed to submit form");
    } finally {
      setSubmitting(false);
    }
  }

  function resetForAnother() {
    setAnswers({});
    setTouched({});
    setError("");
    setSubmitted(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  if (loading) {
    return (
      <div className="page">
        <p>Loading…</p>
      </div>
    );
  }

  if (error && !form) {
    return (
      <div className="page">
        <div className="card">
          <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
            <h1 style={{ marginBottom: 0 }}>Form unavailable</h1>
            <button
              type="button"
              className="btn secondary"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            >
              {theme === "dark" ? "Light mode" : "Dark mode"}
            </button>
          </div>
          <p className="error" style={{ marginTop: 12 }}>{error}</p>
        </div>
      </div>
    );
  }

  if (submitted) {
    return (
      <div className="page">
        <div className="card" style={{ maxWidth: 760, margin: "0 auto" }}>
          <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
            <h1 style={{ marginBottom: 0 }}>Thank you!</h1>
            <button
              type="button"
              className="btn secondary"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            >
              {theme === "dark" ? "Light mode" : "Dark mode"}
            </button>
          </div>

          <p style={{ marginTop: 10 }} className="muted">Your response has been recorded.</p>

          <div className="actions">
            <button type="button" onClick={resetForAnother}>
              Submit another response
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="card" style={{ maxWidth: 760, margin: "0 auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "flex-start" }}>
          <div>
            <div className="brand" style={{ marginBottom: 6 }}>
              <span className="brand-mark">FormForge</span>
              <span className="brand-tag">Public</span>
            </div>
            <h1 style={{ marginBottom: 6 }}>{form?.title || "Form"}</h1>
            <p className="subtitle" style={{ marginBottom: 0 }}>
              Fill out the form below and click Submit.
            </p>
          </div>

          <button
            type="button"
            className="btn secondary"
            onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            title="Toggle light/dark"
          >
            {theme === "dark" ? "Light mode" : "Dark mode"}
          </button>
        </div>

        {error && <div className="error-banner" style={{ marginTop: 14 }}>{error}</div>}

        <form onSubmit={handleSubmit} className="public-form" style={{ marginTop: 16 }}>
          {fields.map((field) => {
            const value = answers[field.id] ?? "";
            const missing = touched[field.id] && isMissingRequired(field);

            return (
              <div
                key={field.id}
                className={`form-row ${missing ? "field-error" : ""}`}
                style={{
                  padding: 12,
                  borderRadius: 14,
                  border: missing
                    ? "1px solid rgba(239, 68, 68, 0.55)"
                    : "1px solid var(--border-subtle)",
                  background: "rgba(15, 23, 42, 0.35)",
                }}
              >
                <label className="form-label" htmlFor={`fld_${field.id}`} style={{ display: "block", marginBottom: 6 }}>
                  <span style={{ fontWeight: 600 }}>
                    {field.label} {field.required && <span className="required">*</span>}
                  </span>
                </label>

                {field.type === "textarea" && (
                  <textarea
                    id={`fld_${field.id}`}
                    value={value}
                    onBlur={() => markTouched(field.id)}
                    onChange={(e) => setFieldValue(field, e.target.value, e.target.checked)}
                    style={{ width: "100%" }}
                    placeholder="Type your answer…"
                  />
                )}

                {field.type === "number" && (
                  <input
                    id={`fld_${field.id}`}
                    type="number"
                    value={value}
                    onBlur={() => markTouched(field.id)}
                    onChange={(e) => setFieldValue(field, e.target.value, e.target.checked)}
                    style={{ width: "100%" }}
                    placeholder="0"
                  />
                )}

                {field.type === "email" && (
                  <input
                    id={`fld_${field.id}`}
                    type="email"
                    value={value}
                    onBlur={() => markTouched(field.id)}
                    onChange={(e) => setFieldValue(field, e.target.value, e.target.checked)}
                    style={{ width: "100%" }}
                    placeholder="name@example.com"
                  />
                )}

                {field.type === "date" && (
                  <input
                    id={`fld_${field.id}`}
                    type="date"
                    value={value}
                    onBlur={() => markTouched(field.id)}
                    onChange={(e) => setFieldValue(field, e.target.value, e.target.checked)}
                    style={{ width: "100%" }}
                  />
                )}

                {field.type === "dropdown" && (
                  <select
                    id={`fld_${field.id}`}
                    value={value}
                    onBlur={() => markTouched(field.id)}
                    onChange={(e) => setFieldValue(field, e.target.value, e.target.checked)}
                    style={{ width: "100%" }}
                  >
                    <option value="">— Select —</option>
                    {(Array.isArray(field.options) ? field.options : []).map((opt) => (
                      <option key={String(opt)} value={String(opt)}>
                        {String(opt)}
                      </option>
                    ))}
                  </select>
                )}

                {field.type === "checkbox" && (
                  <div className="checkbox-row" style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <input
                      id={`fld_${field.id}`}
                      type="checkbox"
                      checked={!!answers[field.id]}
                      onBlur={() => markTouched(field.id)}
                      onChange={(e) => setFieldValue(field, e.target.value, e.target.checked)}
                    />
                    <span className="muted">Yes</span>
                  </div>
                )}

                {(!field.type || field.type === "text") && (
                  <input
                    id={`fld_${field.id}`}
                    type="text"
                    value={value}
                    onBlur={() => markTouched(field.id)}
                    onChange={(e) => setFieldValue(field, e.target.value, e.target.checked)}
                    style={{ width: "100%" }}
                    placeholder="Type your answer…"
                  />
                )}

                {missing && <div className="field-help" style={{ marginTop: 6 }}>This field is required.</div>}
              </div>
            );
          })}

          <div className="actions" style={{ display: "flex", justifyContent: "flex-end", marginTop: 14 }}>
            <button type="submit" disabled={submitting}>
              {submitting ? "Submitting..." : "Submit"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export default PublicFormPage;