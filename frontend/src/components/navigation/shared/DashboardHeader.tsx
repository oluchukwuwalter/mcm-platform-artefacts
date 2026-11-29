"use client";

import { useEffect, useRef, useState } from "react";

interface DashboardHeaderProps {
  title: string;
  description?: string;
  userName: string;
  userRole: string;
  notificationCount?: number;
  onSignOut?: () => void;
  onProfileClick?: () => void;
  onSettingsClick?: () => void;
  onMenuToggle?: () => void;
}

export default function DashboardHeader({
  title,
  description,
  userName,
  userRole,
  notificationCount = 0,
  onSignOut,
  onProfileClick,
  onSettingsClick,
  onMenuToggle,
}: DashboardHeaderProps) {
  const [showProfile, setShowProfile] = useState(false);
  const profileRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleOutsideClick(event: MouseEvent) {
      if (
        profileRef.current &&
        !profileRef.current.contains(event.target as Node)
      ) {
        setShowProfile(false);
      }
    }

    document.addEventListener("mousedown", handleOutsideClick);

    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
    };
  }, []);

  const initials = userName.trim().charAt(0).toUpperCase() || "U";

  return (
    <header className="mcm-dashboard-header bg-white border-bottom px-4 py-3">
      <div className="d-flex justify-content-between align-items-center gap-3">

        <div className="d-flex align-items-center gap-3 min-w-0">

          {/* Mobile navigation toggle */}
          <button
            type="button"
            className="btn btn-light mcm-mobile-menu-button"
            onClick={onMenuToggle}
            aria-label="Open navigation menu"
            aria-controls="mcm-dashboard-navigation"
          >
            <i className="bi bi-list fs-4" aria-hidden="true"></i>
          </button>

          <div className="min-w-0">
            <h5 className="fw-bold mb-1">{title}</h5>

            {description && (
              <p className="text-muted small mb-0">
                {description}
              </p>
            )}
          </div>
        </div>

        <div className="d-flex align-items-center gap-3 flex-shrink-0">

          {/* Notifications */}
          <button
            type="button"
            className="btn btn-light position-relative"
            aria-label={`Notifications${
              notificationCount > 0
                ? ` (${notificationCount} unread)`
                : ""
            }`}
          >
            <i className="bi bi-bell" aria-hidden="true"></i>

            {notificationCount > 0 && (
              <span className="position-absolute top-0 start-100 translate-middle badge rounded-pill bg-danger">
                {notificationCount > 99 ? "99+" : notificationCount}
              </span>
            )}
          </button>

          {/* User profile */}
          <div className="position-relative" ref={profileRef}>
            <button
              type="button"
              className="btn btn-light d-flex align-items-center gap-2"
              onClick={() => setShowProfile((current) => !current)}
              aria-expanded={showProfile}
              aria-haspopup="true"
              aria-label="Open user menu"
            >
              <span
                className="rounded-circle bg-primary text-white d-flex align-items-center justify-content-center fw-semibold"
                style={{ width: 36, height: 36 }}
              >
                {initials}
              </span>

              <span className="text-start d-none d-md-block">
                <span className="d-block fw-semibold small">
                  {userName}
                </span>

                <span className="d-block text-muted small">
                  {userRole}
                </span>
              </span>

              <i
                className="bi bi-chevron-down small"
                aria-hidden="true"
              ></i>
            </button>

            {showProfile && (
              <div
                className="dropdown-menu dropdown-menu-end show position-absolute end-0 mt-2 shadow"
                role="menu"
              >
                <button
                  className="dropdown-item"
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setShowProfile(false);
                    onProfileClick?.();
                  }}
                >
                  <i className="bi bi-person me-2" aria-hidden="true"></i>
                  My Profile
                </button>

                <button
                  className="dropdown-item"
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setShowProfile(false);
                    onSettingsClick?.();
                  }}
                >
                  <i className="bi bi-gear me-2" aria-hidden="true"></i>
                  Account Settings
                </button>

                <div className="dropdown-divider"></div>

                <button
                  className="dropdown-item text-danger"
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setShowProfile(false);
                    onSignOut?.();
                  }}
                >
                  <i
                    className="bi bi-box-arrow-right me-2"
                    aria-hidden="true"
                  ></i>
                  Sign Out
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}