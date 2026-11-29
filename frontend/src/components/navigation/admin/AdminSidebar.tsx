import DashboardSidebar, {
  type SidebarItem,
} from "../shared/DashboardSidebar";

const adminNavigation: SidebarItem[] = [
  {
    label: "Dashboard",
    href: "/admin/dashboard",
    icon: "bi-grid",
  },
  {
    label: "Organisations",
    href: "/admin/organisations",
    icon: "bi-buildings",
  },
  {
    label: "Applications",
    href: "/admin/applications",
    icon: "bi-file-earmark-text",
  },
  {
    label: "Subscriptions",
    href: "/admin/subscriptions",
    icon: "bi-credit-card",
  },
  {
    label: "Payments & Invoices",
    href: "/admin/payments",
    icon: "bi-receipt",
  },
  {
    label: "User Management",
    href: "/admin/users",
    icon: "bi-people",
  },
  {
    label: "Reports & Analytics",
    href: "/admin/reports",
    icon: "bi-bar-chart",
  },
  {
    label: "Platform Settings",
    href: "/admin/settings",
    icon: "bi-gear",
  },
];

export default function AdminSidebar() {
  return (
    <DashboardSidebar
      brandName="MCM Admin"
      brandSubtitle="Multisims Technologies"
      sectionTitle="Platform Management"
      items={adminNavigation}
    />
  );
}