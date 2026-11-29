import DashboardSidebar, {
  type SidebarItem,
} from "../shared/DashboardSidebar";

const memberNavigation: SidebarItem[] = [
  {
    label: "Dashboard",
    href: "/member/dashboard",
    icon: "bi-grid",
  },
  {
    label: "My Profile",
    href: "/member/profile",
    icon: "bi-person",
  },
  {
    label: "My Membership",
    href: "/member/membership",
    icon: "bi-card-checklist",
  },
  {
    label: "My Certificates",
    href: "/member/certificates",
    icon: "bi-award",
  },
  {
    label: "Document Centre",
    href: "/member/documents",
    icon: "bi-folder2-open",
  },
  {
    label: "Notifications",
    href: "/member/notifications",
    icon: "bi-bell",
  },
  {
    label: "Account Settings",
    href: "/member/settings",
    icon: "bi-gear",
  },
];

export default function MemberSidebar() {
  return (
    <DashboardSidebar
      brandName="MCM Member"
      brandSubtitle="Member Workspace"
      sectionTitle="My Account"
      items={memberNavigation}
    />
  );
}