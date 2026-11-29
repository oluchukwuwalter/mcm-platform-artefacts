"use client";

import { useState, type ReactNode } from "react";
import DashboardHeader from "../navigation/shared/DashboardHeader";

interface DashboardLayoutProps {
  children: ReactNode;
  sidebar: ReactNode;
  title: string;
  description?: string;
  userName: string;
  userRole: string;
  notificationCount?: number;
  onSignOut?: () => void;
}

export default function DashboardLayout({
  children,
  sidebar,
  title,
  description,
  userName,
  userRole,
  notificationCount = 0,
  onSignOut,
}: DashboardLayoutProps) {
  const [sidebarOpen, setSidebarOpen] = useState(false);

  return (
    <div className="mcm-dashboard-layout d-flex min-vh-100 bg-light">

      {/* Mobile sidebar backdrop */}
      {sidebarOpen && (
        <button
          type="button"
          className="mcm-sidebar-backdrop"
          aria-label="Close navigation menu"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <div
        className={`mcm-dashboard-sidebar ${
          sidebarOpen ? "mcm-sidebar-open" : ""
        }`}
        onClick={(event) => {
          if ((event.target as HTMLElement).closest("a")) {
            setSidebarOpen(false);
          }
        }}
      >
        {sidebar}
      </div>

      {/* Main application area */}
      <div className="mcm-dashboard-main flex-grow-1 min-vh-100 overflow-hidden">

        <DashboardHeader
          title={title}
          description={description}
          userName={userName}
          userRole={userRole}
          notificationCount={notificationCount}
          onSignOut={onSignOut}
          onMenuToggle={() => setSidebarOpen((current) => !current)}
        />

        <main className="mcm-dashboard-content p-4">
          {children}
        </main>

      </div>
    </div>
  );
}