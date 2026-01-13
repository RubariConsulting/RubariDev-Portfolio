// frontend/src/App.jsx
import React, { useEffect, useState } from "react";
import { Routes, Route, NavLink, Navigate, useLocation } from "react-router-dom";

import Home from "./Home";
import FormsListPage from "./pages/FormsListPage";
import FormBuilderPage from "./pages/FormBuilderPage";
import PublicFormPage from "./pages/PublicFormPage";
import SubmissionsPage from "./pages/SubmissionsPage";
import ThemeToggle from "./components/ThemeToggle";
import CreateFormPage from "./pages/CreateFormPage";

function Icon({ name }) {
  const common = {
    width: 18,
    height: 18,
    viewBox: "0 0 24 24",
    fill: "none",
    xmlns: "http://www.w3.org/2000/svg",
  };

  if (name === "home") {
    return (
      <svg {...common}>
        <path
          d="M3 10.5L12 3l9 7.5V21a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1V10.5Z"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
      </svg>
    );
  }

  if (name === "forms") {
    return (
      <svg {...common}>
        <path
          d="M7 3h8l4 4v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
        <path
          d="M15 3v5h5"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
        <path
          d="M8 12h8M8 16h8"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>
    );
  }

  if (name === "submissions") {
    return (
      <svg {...common}>
        <path
          d="M5 6h14a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
        <path
          d="M7.5 10.5h9M7.5 14h9M7.5 17.5h6"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>
    );
  }

  return null;
}

function App() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    setSidebarOpen(false);
  }, [location.pathname]);

  return (
    <div className="app-shell">
      {/* Mobile top bar */}
      <header className="mobile-topbar">
        <button
          type="button"
          className="icon-btn"
          onClick={() => setSidebarOpen(true)}
          aria-label="Open menu"
        >
          <span className="hamburger" />
        </button>

        <div className="mobile-brand">
          <span className="brand-mark">FormForge</span>
          <span className="brand-tag">MVP</span>
        </div>

        <div className="mobile-actions">
          <ThemeToggle />
        </div>
      </header>

      {/* Overlay for mobile */}
      <div
        className={`sidebar-overlay ${sidebarOpen ? "open" : ""}`}
        onClick={() => setSidebarOpen(false)}
        role="button"
        tabIndex={-1}
        aria-label="Close menu"
      />

      <div className="layout">
        {/* Sidebar */}
        <aside className={`sidebar ${sidebarOpen ? "open" : ""}`}>
          <div className="sidebar-head">
            <div className="brand">
              <span className="brand-mark">FormForge</span>
              <span className="brand-tag">MVP</span>
            </div>

            <button
              type="button"
              className="icon-btn close-btn"
              onClick={() => setSidebarOpen(false)}
              aria-label="Close menu"
            >
              ×
            </button>
          </div>

          {/* PRIMARY ACTION (ChurchOps style) */}
          <div className="sidebar-primary">
            <NavLink to="/forms/new" className="side-create">
              <span className="plus">+</span>
              <span>Create</span>
            </NavLink>
          </div>

          <nav className="side-nav">
            <NavLink to="/" end className="side-link">
              <span className="nav-icon">
                <Icon name="home" />
              </span>
              <span className="nav-text">Dashboard</span>
            </NavLink>

            <NavLink to="/forms" className="side-link">
              <span className="nav-icon">
                <Icon name="forms" />
              </span>
              <span className="nav-text">Forms</span>
            </NavLink>

            <NavLink to="/submissions" className="side-link">
              <span className="nav-icon">
                <Icon name="submissions" />
              </span>
              <span className="nav-text">Submissions</span>
            </NavLink>
          </nav>

          <div className="sidebar-foot">
            <div className="sidebar-foot-row">
              <span className="muted">Theme</span>
              <ThemeToggle />
            </div>
            <div className="sidebar-foot-meta muted">
              Rubari Consulting • Workspace UI
            </div>
          </div>
        </aside>

        {/* Main content */}
        <main className="content">
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/forms" element={<FormsListPage />} />
            <Route path="/forms/new" element={<CreateFormPage />} />
            <Route path="/forms/:formId" element={<FormBuilderPage />} />
            <Route path="/submissions" element={<SubmissionsPage />} />
            <Route path="/submissions/:formId" element={<SubmissionsPage />} />
            <Route path="/forms/:formId/public" element={<PublicFormPage />} />
            <Route path="/forms-list" element={<Navigate to="/forms" replace />} />
            <Route path="*" element={<Navigate to="/forms" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

export default App;