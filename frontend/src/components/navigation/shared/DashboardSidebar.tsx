"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export interface SidebarItem {
  label: string;
  href: string;
  icon: string;
}

interface DashboardSidebarProps {
  brandName: string;
  brandSubtitle: string;
  sectionTitle: string;
  items: SidebarItem[];
}

export default function DashboardSidebar({
  brandName,
  brandSubtitle,
  sectionTitle,
  items,
}: DashboardSidebarProps) {
  const pathname = usePathname();

  return (
    <aside
  id="mcm-dashboard-navigation"
  className="d-flex flex-column bg-white border-end"
  aria-label="Dashboard navigation"
      style={{
        width: "260px",
        minHeight: "100vh",
        flexShrink: 0,
      }}
    >
      {/* Brand */}
      <div className="px-4 py-4 border-bottom">
        <Link
          href="/"
          className="d-flex align-items-center gap-2 text-decoration-none"
        >
          <div className="mcm-brand-mark">M</div>

          <div>
            <div className="fw-bold text-dark">{brandName}</div>
            <div className="text-muted small">{brandSubtitle}</div>
          </div>
        </Link>
      </div>

      {/* Navigation */}
      <nav className="flex-grow-1 px-3 py-4">
        <div
          className="text-uppercase text-muted fw-semibold mb-3 px-2"
          style={{ fontSize: "10px", letterSpacing: "1px" }}
        >
          {sectionTitle}
        </div>

        <ul className="nav nav-pills flex-column gap-1">
          {items.map((item) => {
            const isActive =
              pathname === item.href ||
              (item.href !== "/" && pathname.startsWith(`${item.href}/`));

            return (
              <li className="nav-item" key={item.href}>
                <Link
                  href={item.href}
                  className={`nav-link d-flex align-items-center gap-3 px-3 py-2 ${
                    isActive
                      ? "active"
                      : "text-secondary"
                  }`}
                  aria-current={isActive ? "page" : undefined}
                >
                  <i
                    className={`bi ${item.icon}`}
                    aria-hidden="true"
                  ></i>

                  <span>{item.label}</span>
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      {/* Footer */}
      <div className="border-top px-4 py-3">
        <div className="small text-muted">
          <div className="fw-semibold">MCM Platform</div>
          <div>Membership & Certification</div>
        </div>
      </div>
    </aside>
  );
}