// frontend/src/pages/FormBuilderPage.jsx
import React, { useEffect, useMemo, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { getForm, updateForm } from "../api";

/* -----------------------------
   Helpers
------------------------------*/
function uid() {
  return `fld_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

function parseOptions(raw) {
  return (raw || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function optionsToString(opts) {
  if (!Array.isArray(opts)) return "";
  return opts.join(", ");
}

function normalizeField(f) {
  const base = {
    id: String(f?.id || uid()),
    label: String(f?.label || "Untitled field"),
    type: String(f?.type || "text"),
    required: !!f?.required,
  };

  if (base.type === "dropdown") {
    const options = Array.isArray(f?.options) ? f.options.map(String) : [];
    return { ...base, options };
  }

  return base;
}

/* -----------------------------
   Field palette
------------------------------*/
const FIELD_TYPES = [
  { type: "text", label: "Short text" },
  { type: "textarea", label: "Long text" },
  { type: "email", label: "Email" },
  { type: "number", label: "Number" },
  { type: "date", label: "Date" },
  { type: "checkbox", label: "Checkbox" },
  { type: "dropdown", label: "Dropdown" },
];

function typeLabel(t) {
  const found = FIELD_TYPES.find((x) => x.type === t);
  return found ? found.label : t;
}

/* -----------------------------
   Page
------------------------------*/
function FormBuilderPage() {
  const { formId } = useParams();

  const [form, setForm] = useState(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState(""); // UI-only for now

  const [fields, setFields] = useState([]);
  const [selectedId, setSelectedId] = useState("");

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    async function load() {
      try {
        setLoading(true);
        setError("");
        setNotice("");

        const data = await getForm(formId);
        setForm(data);

        setTitle(data?.title || "");
        setDescription(data?.description || "");

        const loaded = Array.isArray(data?.fields) ? data.fields : [];
        const normalized = loaded.map(normalizeField);
        setFields(normalized);

        setSelectedId(normalized[0]?.id || "");
      } catch (err) {
        setError(err?.message || "Failed to load form");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [formId]);

  const publicUrl = useMemo(() => `/forms/${formId}/public`, [formId]);

  const selectedField = useMemo(() => {
    return fields.find((f) => f.id === selectedId) || null;
  }, [fields, selectedId]);

  function setField(fieldId, patch) {
    setFields((prev) => prev.map((f) => (f.id === fieldId ? { ...f, ...patch } : f)));
    setNotice("");
  }

  function addField(type) {
    const newField = normalizeField({
      id: uid(),
      label: "New field",
      type,
      required: false,
      options: type === "dropdown" ? ["Option 1", "Option 2"] : undefined,
    });

    setFields((prev) => [...prev, newField]);
    setSelectedId(newField.id);
    setNotice("");
  }

  function deleteField(fieldId) {
    setFields((prev) => {
      const next = prev.filter((f) => f.id !== fieldId);

      // keep selection stable
      setSelectedId((cur) => {
        if (cur !== fieldId) return cur;
        return next[0]?.id || "";
      });

      return next;
    });
    setNotice("");
  }

  function moveField(fieldId, dir) {
    setFields((prev) => {
      const idx = prev.findIndex((f) => f.id === fieldId);
      if (idx < 0) return prev;

      const nextIdx = dir === "up" ? idx - 1 : idx + 1;
      if (nextIdx < 0 || nextIdx >= prev.length) return prev;

      const copy = [...prev];
      const tmp = copy[idx];
      copy[idx] = copy[nextIdx];
      copy[nextIdx] = tmp;
      return copy;
    });
    setNotice("");
  }

  async function handleSave() {
    try {
      setSaving(true);
      setError("");
      setNotice("");

      const normalizedFields = fields.map((f) => {
        const nf = normalizeField(f);
        if (nf.type === "dropdown") {
          return { ...nf, options: Array.isArray(nf.options) ? nf.options : [] };
        }
        // ensure we don’t keep options on non-dropdown fields
        const { options, ...rest } = nf;
        return rest;
      });

      await updateForm(formId, {
        title: title.trim(),
        fields: normalizedFields,
      });

      setForm((prev) => ({
        ...(prev || {}),
        title: title.trim(),
        description,
        fields: normalizedFields,
      }));
      setFields(normalizedFields);
      setNotice("Saved.");
    } catch (err) {
      setError(err?.message || "Failed to save form");
    } finally {
      setSaving(false);
    }
  }

  function copyPublicLink() {
    const full = `${window.location.origin}${publicUrl}`;
    navigator.clipboard?.writeText(full);
    setNotice("Public link copied.");
    window.setTimeout(() => setNotice(""), 1200);
  }

  if (loading) {
    return (
      <div className="page">
        <p className="muted">Loading…</p>
      </div>
    );
  }

  if (!form) {
    return (
      <div className="page">
        <div className="error-banner">Form not found.</div>
        <p>
          <Link to="/forms">← Back to Forms</Link>
        </p>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="breadcrumb">
        <Link to="/forms">← Back to Forms</Link>
      </div>

      <div className="page-head">
        <div className="page-title-row">
          <div>
            <h1>Form Builder</h1>
            <p className="subtitle">Build fields, preview, publish.</p>
          </div>

          <div className="page-actions">
            <Link className="btn secondary" to={`/submissions/${formId}`}>
              View submissions
            </Link>
            <Link className="btn secondary" to={publicUrl}>
              Open public form
            </Link>
          </div>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {notice && <div className="notice-banner">{notice}</div>}

      {/* Sticky save bar (ChurchOps feel) */}
      <div
        className="card"
        style={{
          position: "sticky",
          top: 72,
          zIndex: 5,
          padding: "0.9rem 1rem",
        }}
      >
        <div className="form-row" style={{ justifyContent: "space-between" }}>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            <span className="chip">{fields.length} fields</span>
            <code style={{ padding: "0.35rem 0.55rem", borderRadius: 10, overflow: "auto" }}>
              {publicUrl}
            </code>
            <button type="button" className="btn secondary" onClick={copyPublicLink}>
              Copy link
            </button>
          </div>

          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button type="button" className="btn secondary" onClick={() => setNotice("")}>
              Clear notice
            </button>
            <button type="button" className="btn primary" onClick={handleSave} disabled={saving}>
              {saving ? "Saving..." : "Save changes"}
            </button>
          </div>
        </div>
      </div>

      {/* --- Main builder grid --- */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "260px 1fr 320px",
          gap: 16,
          alignItems: "start",
        }}
      >
        {/* LEFT: Palette */}
        <section className="card" style={{ position: "sticky", top: 150 }}>
          <div className="card-head">
            <h2>Add fields</h2>
            <span className="muted">{fields.length}</span>
          </div>

          <div style={{ display: "grid", gap: 8 }}>
            {FIELD_TYPES.map((ft) => (
              <button
                key={ft.type}
                type="button"
                className="btn secondary"
                onClick={() => addField(ft.type)}
                style={{ textAlign: "left", width: "100%", borderRadius: 12 }}
              >
                + {ft.label}
              </button>
            ))}
          </div>

          <div style={{ marginTop: 14, paddingTop: 14, borderTop: "1px solid var(--border)" }}>
            <div className="muted">Tip</div>
            <div style={{ marginTop: 6 }} className="field-meta">
              Keep forms simple. The best forms feel “short”.
            </div>
          </div>
        </section>

        {/* CENTER: Preview canvas */}
        <section className="card">
          <div className="card-head">
            <h2>Preview</h2>
            <span className="muted">Click a field to edit</span>
          </div>

          <div style={{ display: "grid", gap: 12 }}>
            <div className="form-row">
              <label style={{ minWidth: 90 }}>Title</label>
              <input
                type="text"
                value={title}
                placeholder="Untitled form"
                onChange={(e) => {
                  setTitle(e.target.value);
                  setNotice("");
                }}
                style={{ flex: 1 }}
              />
            </div>

            <div className="form-row">
              <label style={{ minWidth: 90 }}>Description</label>
              <input
                type="text"
                value={description}
                placeholder="Optional (UI only for now)"
                onChange={(e) => {
                  setDescription(e.target.value);
                  setNotice("");
                }}
                style={{ flex: 1 }}
              />
            </div>
          </div>

          <div style={{ marginTop: 16, display: "grid", gap: 10 }}>
            {fields.length === 0 && (
              <div className="empty-state">
                <div className="empty-title">No fields yet</div>
                <div className="empty-subtitle">Add a field from the left panel.</div>
              </div>
            )}

            {fields.map((f, idx) => {
              const isSelected = f.id === selectedId;

              return (
                <div
                  key={f.id}
                  onClick={() => setSelectedId(f.id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") setSelectedId(f.id);
                  }}
                  style={{
                    borderRadius: 14,
                    border: isSelected ? "1px solid rgba(34, 197, 94, 0.65)" : "1px solid var(--border)",
                    background: "var(--surface-2)",
                    padding: 12,
                    cursor: "pointer",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 700, letterSpacing: "-0.01em" }}>
                        {f.label} {f.required ? <span className="required">*</span> : null}
                      </div>
                      <div className="field-meta">
                        {typeLabel(f.type)} · Field {idx + 1}
                        {f.type === "dropdown" ? ` · ${(f.options || []).length} options` : ""}
                      </div>
                    </div>

                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <button
                        type="button"
                        className="btn secondary"
                        onClick={(e) => {
                          e.stopPropagation();
                          moveField(f.id, "up");
                        }}
                        disabled={idx === 0}
                        title="Move up"
                      >
                        ↑
                      </button>
                      <button
                        type="button"
                        className="btn secondary"
                        onClick={(e) => {
                          e.stopPropagation();
                          moveField(f.id, "down");
                        }}
                        disabled={idx === fields.length - 1}
                        title="Move down"
                      >
                        ↓
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger"
                        onClick={(e) => {
                          e.stopPropagation();
                          deleteField(f.id);
                        }}
                        title="Delete"
                      >
                        Delete
                      </button>
                    </div>
                  </div>

                  {/* Minimal input preview */}
                  <div style={{ marginTop: 10 }}>
                    {f.type === "textarea" && <textarea disabled placeholder="Long text…" style={{ width: "100%" }} />}
                    {f.type === "number" && <input disabled type="number" placeholder="0" style={{ width: "100%" }} />}
                    {f.type === "email" && (
                      <input disabled type="email" placeholder="name@example.com" style={{ width: "100%" }} />
                    )}
                    {f.type === "date" && <input disabled type="date" style={{ width: "100%" }} />}
                    {f.type === "checkbox" && (
                      <div className="checkbox-row">
                        <input disabled type="checkbox" />
                        <span>Yes</span>
                      </div>
                    )}
                    {f.type === "dropdown" && (
                      <select disabled style={{ width: "100%" }}>
                        <option>— Select —</option>
                        {(Array.isArray(f.options) ? f.options : []).slice(0, 6).map((opt) => (
                          <option key={String(opt)}>{String(opt)}</option>
                        ))}
                      </select>
                    )}
                    {(!f.type || f.type === "text") && (
                      <input disabled type="text" placeholder="Short text…" style={{ width: "100%" }} />
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          <div className="actions" style={{ marginTop: 14 }}>
            <Link className="btn secondary" to={publicUrl}>
              Preview as respondent
            </Link>
          </div>
        </section>

        {/* RIGHT: Settings */}
        <section className="card" style={{ position: "sticky", top: 150 }}>
          <div className="card-head">
            <h2>Field settings</h2>
            <span className="muted">{selectedField ? "Editing" : "None"}</span>
          </div>

          {!selectedField && <p className="muted">Select a field in the preview to edit it.</p>}

          {selectedField && (
            <div style={{ display: "grid", gap: 10 }}>
              <div className="field-meta">
                Type: <span style={{ fontWeight: 700 }}>{typeLabel(selectedField.type)}</span>
              </div>

              <div style={{ display: "grid", gap: 6 }}>
                <label className="muted" htmlFor="ff_label">
                  Label
                </label>
                <input
                  id="ff_label"
                  type="text"
                  value={selectedField.label}
                  onChange={(e) => setField(selectedField.id, { label: e.target.value })}
                />
              </div>

              <div style={{ display: "grid", gap: 6 }}>
                <label className="muted" htmlFor="ff_type">
                  Field type
                </label>
                <select
                  id="ff_type"
                  value={selectedField.type}
                  onChange={(e) => {
                    const nextType = e.target.value;

                    if (nextType === "dropdown") {
                      setField(selectedField.id, {
                        type: "dropdown",
                        options: Array.isArray(selectedField.options) && selectedField.options.length
                          ? selectedField.options
                          : ["Option 1"],
                      });
                    } else {
                      const { options, ...rest } = selectedField;
                      setField(selectedField.id, { ...rest, type: nextType });
                    }
                  }}
                >
                  {FIELD_TYPES.map((ft) => (
                    <option key={ft.type} value={ft.type}>
                      {ft.label}
                    </option>
                  ))}
                </select>
              </div>

              <label className="checkbox" style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <input
                  type="checkbox"
                  checked={!!selectedField.required}
                  onChange={(e) => setField(selectedField.id, { required: e.target.checked })}
                />
                Required
              </label>

              {selectedField.type === "dropdown" && (
                <div style={{ display: "grid", gap: 6 }}>
                  <label className="muted" htmlFor="ff_opts">
                    Dropdown options (comma-separated)
                  </label>
                  <input
                    id="ff_opts"
                    type="text"
                    value={optionsToString(selectedField.options)}
                    onChange={(e) => setField(selectedField.id, { options: parseOptions(e.target.value) })}
                    placeholder="Yes, No, Maybe"
                  />
                  <div className="field-meta">Best range: 3–7 options.</div>
                </div>
              )}

              <div style={{ display: "flex", gap: 10, marginTop: 6, flexWrap: "wrap" }}>
                <button type="button" className="btn primary" onClick={handleSave} disabled={saving}>
                  {saving ? "Saving..." : "Save"}
                </button>
                <button type="button" className="btn btn-danger" onClick={() => deleteField(selectedField.id)}>
                  Delete field
                </button>
              </div>
            </div>
          )}
        </section>
      </div>

      {/* Small screen safety */}
      <div className="muted" style={{ marginTop: 12 }}>
        Tip: If the 3-column layout feels tight, widen the browser or zoom out slightly.
      </div>
    </div>
  );
}

export default FormBuilderPage;