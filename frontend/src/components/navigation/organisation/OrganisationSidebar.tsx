import DashboardSidebar, {
  type SidebarItem,
} from "../shared/DashboardSidebar";

const organisationNavigation: SidebarItem[] = [
  {
    label: "Dashboard",
    href: "/organisation/dashboard",
    icon: "bi-grid",
  },
  {
    label: "Members",
    href: "/organisation/members",
    icon: "bi-people",
  },
  {
    label: "Membership Applications",
    href: "/organisation/applications",
    icon: "bi-person-plus",
  },
  {
    label: "Certifications",
    href: "/organisation/certifications",
    icon: "bi-award",
  },
  {
    label: "Certificate Verification",
    href: "/organisation/verification",
    icon: "bi-patch-check",
  },
  {
    label: "Documents",
    href: "/organisation/documents",
    icon: "bi-folder2-open",
  },
  {
    label: "Reports",
    href: "/organisation/reports",
    icon: "bi-bar-chart",
  },
  {
    label: "Staff & Permissions",
    href: "/organisation/staff",
    icon: "bi-person-lock",
  },
  {
    label: "Organisation Settings",
    href: "/organisation/settings",
    icon: "bi-gear",
  },
  {
    label: "Subscription & Billing",
    href: "/organisation/billing",
    icon: "bi-credit-card",
  },
];

export default function OrganisationSidebar() {
  return (
    <DashboardSidebar
      brandName="MCM Portal"
      brandSubtitle="Organisation Workspace"
      sectionTitle="Organisation Management"
      items={organisationNavigation}
    />
  );
}