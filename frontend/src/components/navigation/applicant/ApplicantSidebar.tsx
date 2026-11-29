import DashboardSidebar, {
  type SidebarItem,
} from "../shared/DashboardSidebar";

const applicantNavigation: SidebarItem[] = [
  {
    label: "Dashboard",
    href: "/applicant/dashboard",
    icon: "bi-grid",
  },
  {
    label: "Organisation Application",
    href: "/applicant/application",
    icon: "bi-building",
  },
  
  {
  
  label: "Subscription Details",
  href: "/applicant/dashboard/subscription/",
  icon: "bi-credit-card",

  },
  {
    label: "Account Settings",
    href: "/applicant/settings",
    icon: "bi-person-gear",
  },
];

export default function ApplicantSidebar() {
  return (
    <DashboardSidebar
      brandName="MCM Portal"
      brandSubtitle="Applicant Workspace"
      sectionTitle="My Account"
      items={applicantNavigation}
    />
  );
}