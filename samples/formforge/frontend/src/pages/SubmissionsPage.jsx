// frontend/src/pages/SubmissionsPage.jsx
import React, { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { getForms, getForm, getFormSubmissions } from "../api";

function safeId(x) {
  return x?.id || x?._id || "";
}

function safeTitle(x) {
  return x?.title || "(Untitled form)";
}

function prettyTime(ts) {
  if (!ts) return "Unknown time";
  try {
    return new Date(ts).toLocaleString();
  } catch {
    return "Unknown time";
  }
}

function SubmissionsPage() {
  const { formId } = useParams();
  const navigate = useNavigate();

  const [forms, setForms] = useState([]);
  const [selectedFormId, setSelectedFormId] = useState(formId || "");

  const [form, setForm] = useState(null);
  const [submissions, setSubmissions] = useState([]);

  const [expandedId, setExpandedId] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadingSubs, setLoadingSubs] = useState(false);
  const [error, setError] = useState("");

  // Load forms for picker
  useEffect(() => {
    async function loadForms() {
      try {
        setLoading(true);
        setError("");
        const data = await getForms();
        const list = Array.isArray(data) ? data : data?.forms || [];
        setForms(Array.isArray(list) ? list : []);
      } catch (err) {
        setError(err?.message || "Failed to load forms");
      } finally {
        setLoading(false);
      }
    }
    loadForms();
  }, []);

  const normalizedForms = useMemo(() => {
    return (forms || [])
      .map((f) => ({
        id: safeId(f),
        title: safeTitle(f),
        fieldsCount: Array.isArray(f?.fields) ? f.fields.length : (f?.fields_count ?? 0),
      }))
      .filter((f) => !!f.id);
  }, [forms]);

  // keep selected in sync with route param
  useEffect(() => {
    if (formId) setSelectedFormId(formId);
  }, [formId]);

  // Load selected form + submissions
  useEffect(() => {
    async function loadSubmissions(activeFormId) {
      if (!activeFormId) {
        setForm(null);
        setSubmissions([]);
        setExpandedId("");
        return;
      }

      try {
        setLoadingSubs(true);
        setError("");

        const formData = await getForm(activeFormId);
        setForm(formData);

        const subs = await getFormSubmissions(activeFormId);
        setSubmissions(Array.isArray(subs) ? subs : []);
        setExpandedId("");
      } catch (err) {
        setError(err?.message || "Failed to load submissions");
      } finally {
        setLoadingSubs(false);
      }
    }

    loadSubmissions(selectedFormId);
  }, [selectedFormId]);

  function onPickForm(id) {
    setSelectedFormId(id);
    if (id) navigate(`/submissions/${id}`);
    else navigate(`/submissions`);
  }

  const selectedMeta = useMemo(() => {
    return normalizedForms.find((f) => f.id === selectedFormId) || null;
  }, [normalizedForms, selectedFormId]);

  const normalizedSubs = useMemo(() => {
    return (submissions || []).map((sub) => {
      const id = safeId(sub);
      const createdAt = sub?.created_at || sub?.createdAt || "";
      const answers = sub?.answers || {};
      const answerCount =
        answers && typeof answers === "object" ? Object.keys(answers).length : 0;

      return {
        id: id || createdAt || Math.random().toString(36).slice(2),
        createdAt,
        createdLabel: prettyTime(createdAt),
        answers,
        answerCount,
        raw: sub,
      };
    });
  }, [submissions]);

  if (loading) {
    return (
      <div className="page">
        <p className="muted">Loading…</p>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-head">
        <div className="page-title-row">
          <div>
            <h1>Submissions</h1>
            <p className="subtitle">Pick a form and view responses.</p>
          </div>
          <div className="page-actions">
            <Link className="btn secondary" to="/forms">
              Manage forms
            </Link>
          </div>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div className="split">
        {/* LEFT PANEL */}
        <section className="card split-left">
          <div className="card-head">
            <h2>Forms</h2>
            <span className="muted">{normalizedForms.length} total</span>
          </div>

          {normalizedForms.length === 0 ? (
            <div className="empty-state">
              <div className="empty-title">No forms yet</div>
              <div className="empty-subtitle">Create a form first, then collect submissions.</div>
              <div style={{ marginTop: 10 }}>
                <Link className="btn primary" to="/forms">
                  Go to Forms
                </Link>
              </div>
            </div>
          ) : (
            <div className="picker">
              <div className="picker-row">
                <label className="muted" htmlFor="formPicker" style={{ minWidth: 70 }}>
                  Select
                </label>
                <select
                  id="formPicker"
                  value={selectedFormId}
                  onChange={(e) => onPickForm(e.target.value)}
                  style={{ flex: 1 }}
                >
                  <option value="">— Choose a form —</option>
                  {normalizedForms.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.title}
                    </option>
                  ))}
                </select>
              </div>

              {/* quick list (churchops vibe) */}
              <div className="picker-list" style={{ marginTop: 12 }}>
                {normalizedForms.slice(0, 8).map((f) => {
                  const active = f.id === selectedFormId;
                  return (
                    <button
                      key={f.id}
                      type="button"
                      className={`picker-item ${active ? "active" : ""}`}
                      onClick={() => onPickForm(f.id)}
                      title={f.title}
                    >
                      <div className="picker-item-main">
                        <div className="picker-item-title">{f.title}</div>
                        <div className="picker-item-meta">
                          <span className="chip">{f.fieldsCount} fields</span>
                        </div>
                      </div>
                      <div className="picker-item-arrow">→</div>
                    </button>
                  );
                })}
              </div>

              <div style={{ marginTop: 12 }}>
                <button type="button" className="btn secondary" onClick={() => onPickForm("")}>
                  Clear selection
                </button>
              </div>
            </div>
          )}
        </section>

        {/* RIGHT PANEL */}
        <section className="card split-right">
          <div className="card-head">
            <div>
              <h2>{selectedFormId ? (form?.title || "(Untitled form)") : "Responses"}</h2>
              <div className="muted" style={{ marginTop: 4 }}>
                {selectedFormId
                  ? "Review submissions for the selected form."
                  : "Select a form on the left to view submissions."}
              </div>
            </div>

            {selectedFormId && (
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <span className="chip">{normalizedSubs.length} responses</span>
                <Link className="btn secondary" to={`/forms/${selectedFormId}`}>
                  Open builder
                </Link>
                <Link className="btn secondary" to={`/forms/${selectedFormId}/public`}>
                  Public form
                </Link>
              </div>
            )}
          </div>

          {!selectedFormId && (
            <div className="empty-state">
              <div className="empty-title">No form selected</div>
              <div className="empty-subtitle">Choose a form on the left to view responses.</div>
            </div>
          )}

          {selectedFormId && loadingSubs && <p className="muted">Loading submissions…</p>}

          {selectedFormId && !loadingSubs && normalizedSubs.length === 0 && (
            <div className="empty-state">
              <div className="empty-title">No responses yet</div>
              <div className="empty-subtitle">
                Share the public link to start collecting submissions.
              </div>
              <div style={{ marginTop: 10 }}>
                <Link className="linklike" to={`/forms/${selectedFormId}/public`}>
                  Open public form →
                </Link>
              </div>
            </div>
          )}

          {selectedFormId && !loadingSubs && normalizedSubs.length > 0 && (
            <div className="data-table" role="table" aria-label="Submissions table">
              <div className="table-row table-head" role="row">
                <div className="col-title" role="columnheader">
                  Submitted
                </div>
                <div className="col-meta" role="columnheader">
                  Answers
                </div>
                <div className="col-actions" role="columnheader">
                  Actions
                </div>
              </div>

              {normalizedSubs.map((s) => {
                const isOpen = expandedId === s.id;
                return (
                  <div key={s.id} className="table-block">
                    <div
                      className="table-row table-body clickable"
                      role="row"
                      tabIndex={0}
                      onClick={() => setExpandedId(isOpen ? "" : s.id)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") setExpandedId(isOpen ? "" : s.id);
                      }}
                    >
                      <div className="col-title" role="cell">
                        <div className="row-title">{s.createdLabel}</div>
                        <div className="row-subtitle">
                          <span className="mono">ID: {s.id}</span>
                        </div>
                      </div>

                      <div className="col-meta" role="cell">
                        <span className="chip">{s.answerCount} answers</span>
                      </div>

                      <div className="col-actions" role="cell" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          className="btn secondary"
                          onClick={() => setExpandedId(isOpen ? "" : s.id)}
                        >
                          {isOpen ? "Hide" : "View"}
                        </button>
                        <button
                          type="button"
                          className="btn secondary"
                          onClick={() => {
                            const txt = JSON.stringify(s.answers, null, 2);
                            navigator.clipboard?.writeText(txt);
                          }}
                        >
                          Copy JSON
                        </button>
                      </div>
                    </div>

                    {isOpen && (
                      <div className="table-expand">
                        <pre className="submission-answers">
                          {JSON.stringify(s.answers, null, 2)}
                        </pre>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

export default SubmissionsPage;