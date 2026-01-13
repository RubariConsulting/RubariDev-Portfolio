// frontend/src/Home.jsx
import { useEffect, useMemo, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { listForms, createForm } from "./api";

export default function Home() {
  const [forms, setForms] = useState([]);
  const [newTitle, setNewTitle] = useState("");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  useEffect(() => {
    async function load() {
      try {
        setLoading(true);
        const data = await listForms();
        setForms(Array.isArray(data) ? data : []);
        setError("");
      } catch (err) {
        setError(err?.message || "Failed to load forms");
      } finally {
        setLoading(false);
      }
    }
    load();
  }, []);

  const totals = useMemo(() => {
    const totalForms = Array.isArray(forms) ? forms.length : 0;
    const totalFields = (forms || []).reduce((sum, f) => {
      const count = Array.isArray(f?.fields) ? f.fields.length : 0;
      return sum + count;
    }, 0);

    return { totalForms, totalFields };
  }, [forms]);

  const recentForms = useMemo(() => {
    const copy = Array.isArray(forms) ? [...forms] : [];
    return copy.slice(-6).reverse();
  }, [forms]);

  async function handleCreate() {
    const title = newTitle.trim();
    if (!title) return;

    try {
      setCreating(true);
      const created = await createForm(title);
      setForms((prev) => [...prev, created]);
      setNewTitle("");
      setError("");

      if (created?.id) navigate(`/forms/${created.id}`);
      else navigate("/forms");
    } catch (err) {
      setError(err?.message || "Failed to create form");
    } finally {
      setCreating(false);
    }
  }

  function onKeyDown(e) {
    if (e.key === "Enter") handleCreate();
  }

  return (
    <div className="page">
      <div className="page-head">
        <div className="page-title-row">
          <div>
            <h1>Dashboard</h1>
            <p className="subtitle">Create forms, share links, collect submissions.</p>
          </div>

          <div className="page-actions">
            <Link className="btn secondary" to="/forms">
              Browse forms
            </Link>
            <button type="button" className="btn primary" onClick={() => navigate("/forms")}>
              Create in Forms
            </button>
          </div>
        </div>
      </div>

      {error && <div className="error-banner">{error}</div>}

      {/* KPI strip */}
      <section className="card">
        <div className="card-head">
          <h2>Overview</h2>
          <span className="muted">Quick snapshot of your workspace</span>
        </div>

        <div className="kpi-grid">
          <div className="kpi-card">
            <div className="kpi-label">Total forms</div>
            <div className="kpi-value">{totals.totalForms}</div>
            <div className="kpi-links">
              <button className="linklike" onClick={() => navigate("/forms")}>
                Manage forms →
              </button>
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">Total fields</div>
            <div className="kpi-value">{totals.totalFields}</div>
            <div className="kpi-links">
              <span className="muted">Across all forms</span>
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-label">Submissions</div>
            <div className="kpi-value">—</div>
            <div className="kpi-links">
              <button className="linklike" onClick={() => navigate("/submissions")}>
                View submissions →
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Quick create */}
      <section className="card">
        <div className="card-head">
          <h2>Quick create</h2>
          <span className="muted">Create a form and jump straight into the builder.</span>
        </div>

        <div className="create-row">
          <input
            type="text"
            placeholder="Form title (e.g., Event Registration)"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            onKeyDown={onKeyDown}
          />
          <button
            type="button"
            className="btn primary"
            onClick={handleCreate}
            disabled={creating || !newTitle.trim()}
          >
            {creating ? "Creating..." : "Create form"}
          </button>
        </div>

        <div className="helper-row">
          <div className="muted">Tip: keep titles short. Rename later inside the builder.</div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <Link className="linklike" to="/forms">
              Open Forms →
            </Link>
            <Link className="linklike" to="/submissions">
              Open Submissions →
            </Link>
          </div>
        </div>
      </section>

      {/* Recent forms */}
      <section className="card">
        <div className="card-head">
          <h2>Recent forms</h2>
          <button className="linklike" onClick={() => navigate("/forms")}>
            See all →
          </button>
        </div>

        {loading && <p className="muted">Loading…</p>}

        {!loading && recentForms.length === 0 && (
          <div className="empty-state">
            <div className="empty-title">No forms yet</div>
            <div className="empty-subtitle">Create your first form above to get started.</div>
          </div>
        )}

        {!loading && recentForms.length > 0 && (
          <ul className="tile-list">
            {recentForms.map((f) => (
              <li
                key={f.id}
                className="tile-row"
                onClick={() => navigate(`/forms/${f.id}`)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => e.key === "Enter" && navigate(`/forms/${f.id}`)}
              >
                <div className="tile-main">
                  <div className="tile-title">{f.title || "(Untitled form)"}</div>
                  <div className="tile-meta">
                    <span className="chip">
                      {Array.isArray(f.fields) ? f.fields.length : 0} fields
                    </span>
                    <span className="muted">Click to open builder</span>
                  </div>
                </div>

                <div className="tile-actions" onClick={(e) => e.stopPropagation()}>
                  <Link className="btn secondary" to={`/forms/${f.id}`}>
                    Open
                  </Link>
                  <Link className="linklike" to={`/forms/${f.id}/public`}>
                    Public link →
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}