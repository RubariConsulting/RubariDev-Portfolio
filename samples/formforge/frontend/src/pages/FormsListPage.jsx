// frontend/src/pages/FormsListPage.jsx
import React, { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getForms, createForm } from "../api";

function safeId(form) {
  return form?.id || form?._id || "";
}

function safeTitle(form) {
  return form?.title || "(Untitled form)";
}

function countFields(form) {
  if (Array.isArray(form?.fields)) return form.fields.length;
  if (typeof form?.fields_count === "number") return form.fields_count;
  return 0;
}

function FormsListPage() {
  const [forms, setForms] = useState([]);
  const [title, setTitle] = useState("");
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  async function load() {
    try {
      setLoading(true);
      const data = await getForms();
      const list = Array.isArray(data) ? data : data?.forms || [];
      setForms(Array.isArray(list) ? list : []);
      setError("");
    } catch (err) {
      setError(err?.message || "Failed to load forms");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  const normalizedForms = useMemo(() => {
    return (forms || [])
      .map((form) => {
        const id = safeId(form);
        return {
          id,
          title: safeTitle(form),
          fieldCount: countFields(form),
          // backend may add these later; keep placeholders
          updatedAt: form?.updated_at || form?.updatedAt || "",
          raw: form,
        };
      })
      .filter((f) => !!f.id);
  }, [forms]);

  const filteredForms = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return normalizedForms;

    return normalizedForms.filter((f) => {
      return (
        (f.title || "").toLowerCase().includes(needle) ||
        (f.id || "").toLowerCase().includes(needle)
      );
    });
  }, [normalizedForms, q]);

  async function handleCreate(e) {
    e.preventDefault();
    const trimmed = title.trim();
    if (!trimmed) return;

    try {
      setCreating(true);
      const created = await createForm(trimmed);
      setTitle("");
      await load();

      const createdId = created?.id || created?._id;
      if (createdId) navigate(`/forms/${createdId}`);
    } catch (err) {
      setError(err?.message || "Failed to create form");
    } finally {
      setCreating(false);
    }
  }

  function openForm(id) {
    if (!id) return;
    navigate(`/forms/${id}`);
  }

  return (
    <div className="page">
      <div className="page-head">
        <div className="page-title-row">
          <div>
            <h1>Forms</h1>
            <p className="subtitle">Create, edit, and share public links.</p>
          </div>

          <div className="page-actions">
            <Link className="btn secondary" to="/">
              Dashboard
            </Link>
            <button type="button" className="btn secondary" onClick={load}>
              Refresh
            </button>
          </div>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <section className="card">
        <div className="card-head">
          <h2>Create a new form</h2>
          <span className="muted">Create → jump into builder</span>
        </div>

        <form onSubmit={handleCreate} className="create-row">
          <input
            type="text"
            placeholder="Form title (e.g., Contact Us)"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
          <button
            type="submit"
            className="btn primary"
            disabled={creating || !title.trim()}
          >
            {creating ? "Creating..." : "Create"}
          </button>
        </form>

        <div className="helper-row">
          <div className="muted">Tip: create first, then add fields inside the builder.</div>
          <div className="muted">{normalizedForms.length} total</div>
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <h2>All forms</h2>
          <span className="muted">
            {loading ? "Loading…" : `${filteredForms.length} shown`}
          </span>
        </div>

        <div className="table-toolbar">
          <div className="table-search">
            <input
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search by title or ID…"
            />
          </div>

          <div className="table-toolbar-actions">
            <Link className="btn secondary" to="/submissions">
              Submissions
            </Link>
          </div>
        </div>

        {loading && <p className="muted">Loading…</p>}

        {!loading && filteredForms.length === 0 && (
          <div className="empty-state">
            <div className="empty-title">
              {normalizedForms.length === 0 ? "No forms yet" : "No matches"}
            </div>
            <div className="empty-subtitle">
              {normalizedForms.length === 0
                ? "Create one above to get started."
                : "Try a different search term."}
            </div>
          </div>
        )}

        {!loading && filteredForms.length > 0 && (
          <div className="data-table" role="table" aria-label="Forms table">
            <div className="table-row table-head" role="row">
              <div className="col-title" role="columnheader">
                Form
              </div>
              <div className="col-meta" role="columnheader">
                Fields
              </div>
              <div className="col-actions" role="columnheader">
                Actions
              </div>
            </div>

            {filteredForms.map((f) => (
              <div
                key={f.id}
                className="table-row table-body clickable"
                role="row"
                tabIndex={0}
                onClick={() => openForm(f.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") openForm(f.id);
                }}
              >
                <div className="col-title" role="cell">
                  <div className="row-title">{f.title}</div>
                  <div className="row-subtitle">
                    <span className="mono">ID: {f.id}</span>
                  </div>
                </div>

                <div className="col-meta" role="cell">
                  <span className="chip">
                    {f.fieldCount} field{f.fieldCount === 1 ? "" : "s"}
                  </span>
                </div>

                <div
                  className="col-actions"
                  role="cell"
                  onClick={(e) => e.stopPropagation()}
                >
                  <Link className="btn secondary" to={`/forms/${f.id}`}>
                    Open
                  </Link>
                  <Link className="btn secondary" to={`/submissions/${f.id}`}>
                    Submissions
                  </Link>
                  <Link className="linklike" to={`/forms/${f.id}/public`}>
                    Public link →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export default FormsListPage;