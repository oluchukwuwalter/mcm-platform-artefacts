"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import DashboardLayout from "@/components/common/DashboardLayout";
import ApplicantSidebar from "@/components/navigation/applicant/ApplicantSidebar";

import {
  getAccessToken,
  clearAuthSession,
  type ApplicantUser,
} from "@/lib/auth/auth";

import {
  getApplicantProfile,
  logoutApplicant,
} from "@/lib/auth/auth-service";

export default function ApplicantDashboardPage() {
  const router = useRouter();

  const [user, setUser] = useState<ApplicantUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;

    async function loadDashboard() {
      if (!getAccessToken()) {
        router.replace("/login");
        return;
      }

      try {
        const applicant = await getApplicantProfile();

        if (active) {
          setUser(applicant);
        }
      } catch {
        clearAuthSession();

        if (active) {
          router.replace("/login");
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    loadDashboard();

    return () => {
      active = false;
    };
  }, [router]);

  async function handleSignOut() {
    try {
      await logoutApplicant();
    } finally {
      clearAuthSession();
      router.replace("/login");
    }
  }

  if (loading) {
    return (
      <div className="min-vh-100 d-flex align-items-center justify-content-center">
        <div className="text-center">
          <div className="spinner-border text-primary mb-3" role="status" />
          <p className="text-muted">
            Loading your applicant dashboard...
          </p>
        </div>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  const fullName =
    [user.first_name, user.last_name].filter(Boolean).join(" ") ||
    user.email;

  const firstName = fullName.split(" ")[0];

  return (
    <DashboardLayout
      sidebar={<ApplicantSidebar />}
      title="Applicant Dashboard"
      description="Manage your organisation application and account."
      userName={fullName}
      userRole="Applicant"
      onSignOut={handleSignOut}
    >
      {/* Welcome */}
      <div className="card border-0 shadow-sm mb-4">
        <div className="card-body p-4 p-lg-5">
          <div className="row align-items-center">
            <div className="col-lg-8">
              <span className="badge bg-primary-subtle text-primary mb-3">
                APPLICANT WORKSPACE
              </span>

              <h2 className="fw-bold mb-2">
                Welcome, {firstName}!
              </h2>

              <p className="text-muted mb-0">
                Your MCM applicant account is ready. Manage your
                organisation application, review subscription details
                and monitor your application progress here.
              </p>
            </div>

            <div className="col-lg-4 text-lg-end mt-4 mt-lg-0">
              <i
                className="bi bi-building-check text-primary"
                style={{ fontSize: "5rem" }}
              />
            </div>
          </div>
        </div>
      </div>

      {/* Account overview */}
      <div className="row g-4 mb-4">
        <div className="col-md-6 col-xl-4">
          <div className="card border-0 shadow-sm h-100">
            <div className="card-body p-4">
              <p className="text-muted mb-2">Account Status</p>
              <h5 className="fw-bold mb-2">Active</h5>

              <span className="badge bg-success-subtle text-success">
                Account Created
              </span>

              <i className="bi bi-person-check text-success fs-2 float-end" />
            </div>
          </div>
        </div>

        <div className="col-md-6 col-xl-4">
          <div className="card border-0 shadow-sm h-100">
            <div className="card-body p-4">
              <p className="text-muted mb-2">Email Verification</p>

              <h5 className="fw-bold mb-2">
                {user.email_verified ? "Verified" : "Unverified"}
              </h5>

              <span
                className={`badge ${
                  user.email_verified
                    ? "bg-success-subtle text-success"
                    : "bg-warning-subtle text-warning"
                }`}
              >
                {user.email_verified
                  ? "Email Confirmed"
                  : "Verification Required"}
              </span>

              <i className="bi bi-envelope-check text-success fs-2 float-end" />
            </div>
          </div>
        </div>

        <div className="col-md-6 col-xl-4">
          <div className="card border-0 shadow-sm h-100">
            <div className="card-body p-4">
              <p className="text-muted mb-2">
                Organisation Application
              </p>

              <h5 className="fw-bold mb-2">Not Started</h5>

              <span className="badge bg-secondary-subtle text-secondary">
                Draft Not Started
              </span>

              <i className="bi bi-file-earmark-text text-primary fs-2 float-end" />
            </div>
          </div>
        </div>
      </div>

      {/* Application action */}
      <div className="card border-0 shadow-sm mb-4">
        <div className="card-body p-4">
          <div className="row align-items-center">
            <div className="col-lg-8">
              <h5 className="fw-bold mb-2">
                Start Your Organisation Application
              </h5>

              <p className="text-muted mb-0">
                Register your organisation on MCM. Provide its legal
                information, registration details and contact
                information. You can save your progress and return later.
              </p>
            </div>

            <div className="col-lg-4 text-lg-end mt-3 mt-lg-0">
              <button
                type="button"
                className="btn btn-primary px-4"
                onClick={() =>
                  router.push("/applicant/application")
                }
              >
                Start Application
                <i className="bi bi-arrow-right ms-2" />
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Quick access */}
      <h5 className="fw-bold mb-3">Quick Access</h5>

      <div className="row g-4">
        <div className="col-md-6">
          <div className="card border-0 shadow-sm h-100">
            <div className="card-body p-4">
              <i className="bi bi-credit-card text-primary fs-2 mb-3 d-block" />

              <h6 className="fw-bold">Subscription Plans</h6>

              <p className="text-muted small">
                Review available MCM subscription plans and pricing.
              </p>

              <button
                type="button"
                className="btn btn-outline-primary btn-sm"
                onClick={() => router.push("/plans")}
              >
                View Plans
              </button>
            </div>
          </div>
        </div>

        <div className="col-md-6">
          <div className="card border-0 shadow-sm h-100">
            <div className="card-body p-4">
              <i className="bi bi-person-circle text-primary fs-2 mb-3 d-block" />

              <h6 className="fw-bold">Account Information</h6>

              <p className="text-muted small">
                Registered email address:
              </p>

              <p className="fw-semibold text-break">
                {user.email}
              </p>

              <span className="text-muted small">
                Applicant Account
              </span>
            </div>
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}