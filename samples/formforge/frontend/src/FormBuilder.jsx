// frontend/src/FormBuilder.jsx
import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { getForm, saveForm } from "./api.js";

export default function FormBuilder() {
  const { id } = useParams();
  const navigate = useNavigate();

  const [form, setForm] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [newLabel, setNewLabel] = useState("");

  useEffect(() => {
    async function load() {
      try {
        setLoading(true);
        const data = await getForm(id);
        // Ensure fields array exists
        if (!Array.isArray(data.fields)) {
          data.fields = [];
        }
        setForm(data);
        setError("");
      } catch (err) {
        setError(err.message || "Failed to load form");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [id]);

  function addField() {
    if (!newLabel.trim() || !form) return;

    const fieldId = `fld_${Date.now()}`;

    const newField = {
      id: fieldId,
      label: newLabel.trim(),
      type: "text", // simple text field
      required: false,
    };

    setForm({
      ...form,
      fields: [...form.fields, newField],
    });
    setNewLabel("");
  }

  async function handleSave() {
    if (!form) return;
    try {
      setSaving(true);
      await saveForm(id, form);
      setError("");
      alert("Form saved");
    } catch (err) {
      setError(err.message || "Failed to save form");
    } finally {
      setSaving(false);
    }
  }

  if (loading) {
    return (
      <div className="page">
        <p>Loading form…</p>
      </div>
    );
  }

  if (!form) {
    return (
      <div className="page">
        <p>Form not found.</p>
        <button onClick={() => navigate("/")}>Back to list</button>
      </div>
    );
  }

  return (
    <div className="page">
      <button className="link-button" onClick={() => navigate("/")}>
        ← Back to forms
      </button>

      <h1>Editing: {form.title || "(Untitled form)"}</h1>

      <section className="card">
        <h2>Fields</h2>

        {form.fields.length === 0 && <p>No fields yet. Add one below.</p>}

        <ul className="fields-list">
          {form.fields.map((field) => (
            <li key={field.id} className="field-item">
              <div className="field-label">{field.label}</div>
              <div className="field-meta">
                <code>{field.type}</code>
              </div>
            </li>
          ))}
        </ul>

        <div className="form-row">
          <input
            type="text"
            placeholder="New field label"
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
          />
          <button onClick={addField}>Add field</button>
        </div>

        <div className="actions-row">
          <button onClick={handleSave} disabled={saving}>
            {saving ? "Saving…" : "Save form"}
          </button>
        </div>
      </section>

      {error && <div className="error-banner">{error}</div>}
    </div>
  );
}