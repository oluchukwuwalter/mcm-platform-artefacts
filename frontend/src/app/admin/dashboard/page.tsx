import DashboardLayout from "@/components/common/DashboardLayout";
import AdminSidebar from "@/components/navigation/admin/AdminSidebar";

const statistics = [
  {
    title: "Total Organisations",
    value: "—",
    description: "Registered organisations",
    icon: "bi-buildings",
    colour: "primary",
  },
  {
    title: "Pending Applications",
    value: "—",
    description: "Awaiting administrative review",
    icon: "bi-file-earmark-text",
    colour: "warning",
  },
  {
    title: "Active Subscriptions",
    value: "—",
    description: "Verified active subscriptions",
    icon: "bi-credit-card",
    colour: "success",
  },
  {
    title: "Platform Revenue",
    value: "—",
    description: "Revenue received",
    icon: "bi-currency-pound",
    colour: "info",
  },
];

const activities = [
  {
    title: "Organisation registration",
    description: "New organisation application received",
    time: "Awaiting live data",
    icon: "bi-building-add",
  },
  {
    title: "Subscription payment",
    description: "Payment verification activity",
    time: "Awaiting live data",
    icon: "bi-credit-card",
  },
  {
    title: "Organisation activation",
    description: "Tenant provisioning activity",
    time: "Awaiting live data",
    icon: "bi-check-circle",
  },
];

export default function AdminDashboardPage() {
  return (
    <DashboardLayout
      sidebar={<AdminSidebar />}
      title="Platform Dashboard"
      description="Central administration and platform overview"
      userName="Platform Administrator"
      userRole="Super Administrator"
      notificationCount={0}
    >
      {/* Welcome section */}
      <section className="mb-4">
        <div className="d-flex flex-column flex-md-row justify-content-between align-items-md-center gap-3">
          <div>
            <h4 className="fw-bold mb-1">
              Welcome to MCM Administration
            </h4>

            <p className="text-secondary mb-0">
              Monitor organisations, subscriptions and platform operations.
            </p>
          </div>

          <div>
            <span className="badge text-bg-primary px-3 py-2">
              Multisims Central Administration
            </span>
          </div>
        </div>
      </section>

      {/* Statistics */}
      <section className="mb-4">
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

      {/* Main dashboard content */}
      <section className="mb-4">
        <div className="row g-4">
          {/* Organisation overview */}
          <div className="col-xl-8">
            <div className="mcm-card p-4 h-100">
              <div className="d-flex justify-content-between align-items-center mb-4">
                <div>
                  <h5 className="fw-bold mb-1">
                    Organisation Overview
                  </h5>

                  <p className="text-muted small mb-0">
                    Organisation onboarding and subscription status
                  </p>
                </div>

                <i className="bi bi-buildings fs-4 text-primary"></i>
              </div>

              <div className="row g-3">
                <div className="col-md-4">
                  <div className="mcm-stat-box">
                    <p className="text-muted small mb-2">
                      Registered
                    </p>

                    <h4 className="fw-bold mb-0">—</h4>
                  </div>
                </div>

                <div className="col-md-4">
                  <div className="mcm-stat-box">
                    <p className="text-muted small mb-2">
                      Awaiting Payment
                    </p>

                    <h4 className="fw-bold mb-0">—</h4>
                  </div>
                </div>

                <div className="col-md-4">
                  <div className="mcm-stat-box">
                    <p className="text-muted small mb-2">
                      Active Tenants
                    </p>

                    <h4 className="fw-bold mb-0">—</h4>
                  </div>
                </div>
              </div>

              <div className="alert alert-light border mt-4 mb-0">
                <i className="bi bi-info-circle me-2"></i>
                Organisation statistics will appear here when the
                administration API is connected.
              </div>
            </div>
          </div>

          {/* Platform status */}
          <div className="col-xl-4">
            <div className="mcm-card p-4 h-100">
              <h5 className="fw-bold mb-4">
                Platform Status
              </h5>

              <div className="d-flex align-items-center gap-3 mb-4">
                <span className="mcm-status-indicator"></span>

                <div>
                  <div className="fw-semibold">
                    Frontend
                  </div>

                  <div className="text-muted small">
                    Interface available
                  </div>
                </div>
              </div>

              <div className="d-flex align-items-center gap-3 mb-4">
                <span className="rounded-circle bg-secondary" style={{ width: 8, height: 8 }}></span>

                <div>
                  <div className="fw-semibold">
                    Backend API
                  </div>

                  <div className="text-muted small">
                    Integration pending
                  </div>
                </div>
              </div>

              <div className="d-flex align-items-center gap-3">
                <span className="rounded-circle bg-secondary" style={{ width: 8, height: 8 }}></span>

                <div>
                  <div className="fw-semibold">
                    Database Analytics
                  </div>

                  <div className="text-muted small">
                    Integration pending
                  </div>
                </div>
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
                Platform Activities
              </h5>

              <p className="text-muted small mb-0">
                Recent administrative activities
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
                <i className={`bi ${activity.icon} fs-5 text-primary`}></i>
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