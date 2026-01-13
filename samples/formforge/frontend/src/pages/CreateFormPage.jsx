// frontend/src/pages/CreateFormPage.jsx
import React, { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { createForm } from "../api";

export default function CreateFormPage() {
  const navigate = useNavigate();

  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");

  const options = useMemo(
    () => [
      {
        id: "scratch",
        title: "Start from scratch",
        desc: "A blank form. Add fields as you go.",
        enabled: true,
        cta: "Create",
      },
      {
        id: "template",
        title: "Use template",
        desc: "Pick from a small set of curated templates.",
        enabled: false,
        cta: "Coming soon",
        badge: "Soon",
      },
      {
        id: "import",
        title: "Import form",
        desc: "Bring an existing form into FormForge.",
        enabled: false,
        cta: "Coming soon",
        badge: "Soon",
      },
    ],
    []
  );

  async function handleStartFromScratch() {
    try {
      setCreating(true);
      setError("");

      const created = await createForm("Untitled form");
      const createdId = created?.id || created?._id;

      if (createdId) navigate(`/forms/${createdId}`);
      else navigate("/forms");
    } catch (e) {
      setError(e?.message || "Failed to create form");
    } finally {
      setCreating(false);
    }
  }

  function onPick(opt) {
    if (!opt.enabled || creating) return;
    if (opt.id === "scratch") handleStartFromScratch();
  }

  return (
    <div className="page">
      <div className="breadcrumb">
        <Link to="/forms">← Back to Forms</Link>
      </div>

      <div className="page-head">
        <h1>Create a form</h1>
        <p className="subtitle">
          Start simple. You can add fields, publish a link, and collect submissions in minutes.
        </p>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <section className="card">
        <div className="create-chooser">
          {options.map((opt) => (
            <button
              key={opt.id}
              type="button"
              className={`chooser-card ${opt.enabled ? "" : "is-disabled"}`}
              onClick={() => onPick(opt)}
              disabled={!opt.enabled || creating}
              aria-disabled={!opt.enabled || creating}
            >
              <div className="chooser-card-top">
                <div className="chooser-card-title">
                  {opt.title}
                  {opt.badge && <span className="badge">{opt.badge}</span>}
                </div>
                <div className="chooser-card-desc">{opt.desc}</div>
              </div>

              <div className="chooser-card-bottom">
                <span className="chooser-card-cta">
                  {creating && opt.id === "scratch" ? "Creating…" : opt.cta}
                </span>
              </div>
            </button>
          ))}
        </div>

        <div className="create-hint-row">
          <div className="muted">
            Tip: templates can wait. Ship the workflow first—builder + public link + submissions.
          </div>
          <div className="create-hint-actions">
            <Link className="btn secondary" to="/forms">
              Manage forms
            </Link>
            <Link className="btn secondary" to="/submissions">
              View submissions
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}