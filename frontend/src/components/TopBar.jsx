/**
 * src/components/TopBar.jsx
 * Owner: Girish (Module 1 - Admin & Auth)
 *
 * Top navigation bar:
 * - App title: "Restaurant Table & Kitchen Order Flow Simulator"
 * - Role-based navigation tabs for Admin (Dashboard, Menu, Staff, Reports, Audit log)
 * - User name, role pill, profile link, and logout button
 */

import React, { useState } from "react";
import { useNavigate, NavLink, Link } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ROLE_LABELS } from "../auth/roles";
import StatusPill from "./StatusPill";
import Button from "./Button";

export function TopBar({ pageTitle }) {
  const { user, role, logout } = useAuth();
  const navigate = useNavigate();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const handleLogout = () => {
    setMobileMenuOpen(false);
    logout();
    navigate("/login");
  };

  const adminNavItems = [
    { label: "Dashboard", path: "/admin/dashboard" },
    { label: "Menu", path: "/admin/menu" },
    { label: "Staff", path: "/admin/staff" },
    { label: "Reports", path: "/admin/reports" },
    { label: "Audit log", path: "/admin/audit" },
  ];

  const chefNavItems = [
    { label: "Kitchen Display", path: "/kitchen/board" },
    { label: "Stations View", path: "/kitchen/stations" },
    { label: "Concurrency Demo", path: "/kitchen/demo" },
  ];

  const barStyle = {
    backgroundColor: "var(--color-bg-card)",
    borderBottom: "1px solid var(--color-border)",
    padding: "0 var(--spacing-lg)",
    height: "64px",
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    position: "sticky",
    top: 0,
    zIndex: 100,
  };

  const leftSectionStyle = {
    display: "flex",
    alignItems: "center",
    gap: "var(--spacing-md)",
  };

  const titleStyle = {
    fontSize: "0.95rem",
    fontWeight: "700",
    color: "var(--color-primary)",
    letterSpacing: "-0.01em",
    textDecoration: "none",
  };

  const navTabsStyle = {
    display: "flex",
    alignItems: "center",
    gap: "4px",
    marginLeft: "var(--spacing-md)",
  };

  const rightSectionStyle = {
    display: "flex",
    alignItems: "center",
    gap: "var(--spacing-md)",
  };

  const userInfoStyle = {
    display: "flex",
    alignItems: "center",
    gap: "var(--spacing-sm)",
    fontSize: "0.875rem",
    textDecoration: "none",
    color: "inherit",
  };

  const activeNavItems = role === "admin" ? adminNavItems : role === "chef" ? chefNavItems : [];

  return (
    <>
      <header className="topbar-header">
        <div style={leftSectionStyle}>
          <Link to="/" style={titleStyle} onClick={() => setMobileMenuOpen(false)}>
            Restaurant Simulator
          </Link>

          {/* Desktop Navigation Tabs */}
          {activeNavItems.length > 0 && (
            <nav className="topbar-desktop-nav" aria-label="Main Navigation">
              {activeNavItems.map((item) => (
                <NavLink
                  key={item.path}
                  to={item.path}
                  style={({ isActive }) => ({
                    padding: "6px 12px",
                    borderRadius: "var(--radius-md)",
                    fontSize: "0.85rem",
                    fontWeight: isActive ? 600 : 500,
                    color: isActive ? "var(--color-primary)" : "var(--color-text-muted)",
                    backgroundColor: isActive ? "var(--color-primary-subtle)" : "transparent",
                    textDecoration: "none",
                    transition: "all 0.15s ease",
                    whiteSpace: "nowrap",
                  })}
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
          )}
        </div>

        {/* Desktop User & Logout */}
        <div className="topbar-desktop-right">
          {user && (
            <Link to="/profile" title="View Profile & Settings" style={userInfoStyle}>
              <span style={{ fontWeight: 500 }}>{user.name || user.username}</span>
              <StatusPill variant="green">{ROLE_LABELS[role] || role}</StatusPill>
            </Link>
          )}
          <Button variant="secondary" onClick={handleLogout} style={{ padding: "6px 12px", fontSize: "0.85rem" }}>
            Log out
          </Button>
        </div>

        {/* Mobile Menu Button */}
        <button
          type="button"
          className="topbar-mobile-toggle"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
          aria-label="Toggle navigation menu"
          aria-expanded={mobileMenuOpen}
        >
          {mobileMenuOpen ? "✕" : "☰"}
        </button>
      </header>

      {/* Mobile Dropdown Drawer */}
      <div className={`topbar-mobile-drawer ${mobileMenuOpen ? "open" : ""}`}>
        {activeNavItems.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            onClick={() => setMobileMenuOpen(false)}
            style={({ isActive }) => ({
              padding: "10px 12px",
              borderRadius: "var(--radius-md)",
              fontSize: "0.95rem",
              fontWeight: isActive ? 700 : 500,
              color: isActive ? "var(--color-primary)" : "var(--color-text-main)",
              backgroundColor: isActive ? "var(--color-primary-subtle)" : "transparent",
              textDecoration: "none",
            })}
          >
            {item.label}
          </NavLink>
        ))}

        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            paddingTop: "10px",
            marginTop: "4px",
            borderTop: "1px solid var(--color-border-subtle)",
          }}
        >
          {user && (
            <Link
              to="/profile"
              onClick={() => setMobileMenuOpen(false)}
              style={{ ...userInfoStyle, fontSize: "0.9rem" }}
            >
              <span style={{ fontWeight: 600 }}>{user.name || user.username}</span>
              <StatusPill variant="green">{ROLE_LABELS[role] || role}</StatusPill>
            </Link>
          )}
          <Button variant="secondary" onClick={handleLogout} style={{ padding: "6px 12px", fontSize: "0.85rem" }}>
            Log out
          </Button>
        </div>
      </div>
    </>
  );
}

export default TopBar;
