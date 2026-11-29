import DashboardLayout from "@/components/common/DashboardLayout";
import OrganisationSidebar from "@/components/navigation/organisation/OrganisationSidebar";

const statistics = [
  {
    title: "Total Members",
    value: "—",
    description: "Registered members",
    icon: "bi-people",
    colour: "primary",
  },
  {
    title: "Active Members",
    value: "—",
    description: "Currently active memberships",
    icon: "bi-person-check",
    colour: "success",
  },
  {
    title: "Pending Applications",
    value: "—",
    description: "Awaiting review",
    icon: "bi-person-plus",
    colour: "warning",
  },
  {
    title: "Expired Memberships",
    value: "—",
    description: "Require renewal",
    icon: "bi-person-x",
    colour: "danger",
  },
];

const certificationStatistics = [
  {
    title: "Certificates Issued",
    value: "—",
    icon: "bi-award",
  },
  {
    title: "Valid Certificates",
    value: "—",
    icon: "bi-patch-check",
  },
  {
    title: "Expiring Certificates",
    value: "—",
    icon: "bi-hourglass-split",
  },
  {
    title: "Expired Certificates",
    value: "—",
    icon: "bi-file-earmark-x",
  },
];

const activities = [
  {
    title: "Membership registration",
    description: "New membership registration received",
    time: "Live activity integration pending",
    icon: "bi-person-plus",
  },
  {
    title: "Certificate issuance",
    description: "Certificate issuance activity",
    time: "Live activity integration pending",
    icon: "bi-award",
  },
  {
    title: "Membership renewal",
    description: "Membership renewal activity",
    time: "Live activity integration pending",
    icon: "bi-arrow-repeat",
  },
  {
    title: "Member profile update",
    description: "Member information updated",
    time: "Live activity integration pending",
    icon: "bi-person-gear",
  },
];

export default function OrganisationDashboardPage() {
  return (
    <DashboardLayout
      sidebar={<OrganisationSidebar />}
      title="Organisation Dashboard"
      description="Membership and certification administration"
      userName="Organisation Administrator"
      userRole="Organisation Administrator"
      notificationCount={0}
    >
      {/* Welcome section */}
      <section className="mb-4">
        <div className="d-flex flex-column flex-lg-row justify-content-between align-items-lg-center gap-3">
          <div>
            <div className="mcm-section-label">
              ORGANISATION WORKSPACE
            </div>

            <h4 className="fw-bold mt-2 mb-1">
              Welcome to NAPPMED
            </h4>

            <p className="text-secondary mb-0">
              Manage your organisation's members, certifications
              and administrative activities.
            </p>
          </div>

          <div className="d-flex flex-wrap gap-2">
            <span className="badge text-bg-success px-3 py-2">
              Organisation Portal
            </span>

            <span className="badge text-bg-primary px-3 py-2">
              Demonstration Environment
            </span>
          </div>
        </div>
      </section>

      {/* Membership statistics */}
      <section className="mb-4">
        <div className="d-flex justify-content-between align-items-center mb-3">
          <h5 className="fw-bold mb-0">
            Membership Overview
          </h5>

          <span className="text-muted small">
            Membership statistics
          </span>
        </div>

        <div className="row g-3">
          {statistics.map((statistic) => (
            <div
              className="col-sm-6 col-xl-3"
              key={statistic.title}
            >
              <div className="mcm-card p-4 h-100">
                <div className="d-flex justify-content-between align-items-start">
                  <div>
                    <p className="text-secondary small mb-2">
                      {statistic.title}
                    </p>

                    <h3 className="fw-bold mb-2">
                      {statistic.value}
                    </h3>

                    <p className="text-muted small mb-0">
                      {statistic.description}
                    </p>
                  </div>

                  <div
                    className={`rounded-3 bg-${statistic.colour}-subtle text-${statistic.colour} p-3`}
                  >
                    <i
                      className={`bi ${statistic.icon} fs-4`}
                      aria-hidden="true"
                    ></i>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Membership and certification sections */}
      <section className="mb-4">
        <div className="row g-4">
          {/* Membership applications */}
          <div className="col-xl-6">
            <div className="mcm-card p-4 h-100">
              <div className="d-flex justify-content-between align-items-center mb-4">
                <div>
                  <h5 className="fw-bold mb-1">
                    Membership Applications
                  </h5>

                  <p className="text-muted small mb-0">
                    Application processing overview
                  </p>
                </div>

                <i className="bi bi-person-plus fs-4 text-primary"></i>
              </div>

              <div className="mcm-stat-box mb-3">
                <div className="d-flex justify-content-between align-items-center">
                  <span className="text-secondary">
                    Awaiting Review
                  </span>

                  <span className="fw-bold fs-5">—</span>
                </div>
              </div>

              <div className="mcm-stat-box mb-3">
                <div className="d-flex justify-content-between align-items-center">
                  <span className="text-secondary">
                    Approved Applications
                  </span>

                  <span className="fw-bold fs-5">—</span>
                </div>
              </div>

              <div className="mcm-stat-box">
                <div className="d-flex justify-content-between align-items-center">
                  <span className="text-secondary">
                    Rejected Applications
                  </span>

                  <span className="fw-bold fs-5">—</span>
                </div>
              </div>

              <div className="alert alert-light border mt-4 mb-0 small">
                Application statistics will be populated through
                the membership management API.
              </div>
            </div>
          </div>

          {/* Certification overview */}
          <div className="col-xl-6">
            <div className="mcm-card p-4 h-100">
              <div className="d-flex justify-content-between align-items-center mb-4">
                <div>
                  <h5 className="fw-bold mb-1">
                    Certification Overview
                  </h5>

                  <p className="text-muted small mb-0">
                    Certificate lifecycle statistics
                  </p>
                </div>

                <i className="bi bi-award fs-4 text-primary"></i>
              </div>

              <div className="row g-3">
                {certificationStatistics.map((item) => (
                  <div className="col-sm-6" key={item.title}>
                    <div className="mcm-stat-box h-100">
                      <i
                        className={`bi ${item.icon} text-primary fs-4`}
                        aria-hidden="true"
                      ></i>

                      <h4 className="fw-bold mt-3 mb-1">
                        {item.value}
                      </h4>

                      <p className="text-secondary small mb-0">
                        {item.title}
                      </p>
                    </div>
                  </div>
                ))}
              </div>

              <div className="alert alert-light border mt-4 mb-0 small">
                Certificate template management, PDF generation
                and QR verification will be implemented in the
                certification module.
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Organisation information and subscription */}
      <section className="mb-4">
        <div className="row g-4">
          <div className="col-lg-7">
            <div className="mcm-card p-4 h-100">
              <div className="d-flex align-items-center gap-3 mb-4">
                <div className="mcm-brand-mark">N</div>

                <div>
                  <h5 className="fw-bold mb-1">
                    NAPPMED
                  </h5>

                  <p className="text-muted small mb-0">
                    Organisation Profile
                  </p>
                </div>
              </div>

              <div className="row g-3">
                <div className="col-sm-6">
                  <div className="text-muted small">
                    Organisation
                  </div>

                  <div className="fw-semibold">
                    NAPPMED
                  </div>
                </div>

                <div className="col-sm-6">
                  <div className="text-muted small">
                    Portal
                  </div>

                  <div className="fw-semibold">
                    MCM Organisation Portal
                  </div>
                </div>

                <div className="col-sm-6">
                  <div className="text-muted small">
                    Organisation Reference
                  </div>

                  <div className="fw-semibold">
                    Awaiting live data
                  </div>
                </div>

                <div className="col-sm-6">
                  <div className="text-muted small">
                    Account Status
                  </div>

                  <div className="fw-semibold">
                    Demonstration
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="col-lg-5">
            <div className="mcm-card p-4 h-100">
              <div className="d-flex align-items-center justify-content-between mb-3">
                <h5 className="fw-bold mb-0">
                  Subscription
                </h5>

                <i className="bi bi-credit-card fs-4 text-primary"></i>
              </div>

              <h6 className="text-muted">
                Subscription Information
              </h6>

              <div className="d-flex justify-content-between py-3 border-bottom">
                <span className="text-secondary small">
                  Current Plan
                </span>

                <span className="fw-semibold small">
                  Awaiting live data
                </span>
              </div>

              <div className="d-flex justify-content-between py-3 border-bottom">
                <span className="text-secondary small">
                  Subscription Status
                </span>

                <span className="badge text-bg-secondary">
                  Demonstration
                </span>
              </div>

              <div className="d-flex justify-content-between py-3">
                <span className="text-secondary small">
                  Next Billing Date
                </span>

                <span className="fw-semibold small">
                  Awaiting live data
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Recent activities */}
      <section>
        <div className="mcm-card p-4">
          <div className="d-flex justify-content-between align-items-center mb-4">
            <div>
              <h5 className="fw-bold mb-1">
                Recent Activities
              </h5>

              <p className="text-muted small mb-0">
                Organisation membership and administrative events
              </p>
            </div>

            <i className="bi bi-clock-history fs-4 text-primary"></i>
          </div>

          {activities.map((activity) => (
            <div
              key={activity.title}
              className="d-flex align-items-center gap-3 py-3 border-bottom"
            >
              <div className="rounded-3 bg-light p-3">
                <i
                  className={`bi ${activity.icon} fs-5 text-primary`}
                  aria-hidden="true"
                ></i>
              </div>

              <div className="flex-grow-1">
                <div className="fw-semibold">
                  {activity.title}
                </div>

                <div className="text-muted small">
                  {activity.description}
                </div>
              </div>

              <span className="text-muted small d-none d-md-block">
                {activity.time}
              </span>
            </div>
          ))}
        </div>
      </section>
    </DashboardLayout>
  );
}