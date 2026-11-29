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

import type { PlanSelectionResponse } from "@/lib/api/subscriptions";

const SELECTION_KEY = "mcm_plan_selection";

export default function ApplicantSubscriptionPage() {
  const router = useRouter();

  const [user, setUser] = useState<ApplicantUser | null>(null);
  const [selection, setSelection] =
    useState<PlanSelectionResponse | null>(null);

  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;

    async function loadSubscription() {
      const storedSelection = sessionStorage.getItem(SELECTION_KEY);

      if (!getAccessToken()) {
        const reference = storedSelection
          ? (JSON.parse(storedSelection) as PlanSelectionResponse).reference
          : "";

        router.replace(
          reference
            ? `/login?selection_reference=${encodeURIComponent(reference)}`
            : "/login"
        );
        return;
      }

      try {
        const applicant = await getApplicantProfile();

        if (!active) return;

        setUser(applicant);

        if (storedSelection) {
          try {
            const parsed =
              JSON.parse(storedSelection) as PlanSelectionResponse;

            if (parsed.reference && parsed.plan && parsed.billing) {
              setSelection(parsed);
            } else {
              sessionStorage.removeItem(SELECTION_KEY);
            }
          } catch {
            sessionStorage.removeItem(SELECTION_KEY);
          }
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

    loadSubscription();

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

  function formatMoney(amount: string, currency: string) {
    const value = Number(amount);

    if (!Number.isFinite(value)) return amount;

    return new Intl.NumberFormat("en", {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(value);
  }

  if (loading) {
    return (
      <div className="min-vh-100 d-flex align-items-center justify-content-center">
        <div className="text-center">
          <div className="spinner-border text-primary mb-3" />
          <p className="text-muted">
            Loading your subscription details...
          </p>
        </div>
      </div>
    );
  }

  if (!user) return null;

  const fullName =
    [user.first_name, user.last_name].filter(Boolean).join(" ") ||
    user.email;

  return (
    <DashboardLayout
      sidebar={<ApplicantSidebar />}
      title="Subscription Details"
      description="Review your selected MCM subscription package."
      userName={fullName}
      userRole="Applicant"
      onSignOut={handleSignOut}
    >
      <div className="card border-0 shadow-sm mb-4">
        <div className="card-body p-4">
          <span className="badge bg-primary-subtle text-primary mb-3">
            SUBSCRIPTION WORKSPACE
          </span>

          <h4 className="fw-bold">
            Your Subscription
          </h4>

          <p className="text-muted mb-0">
            Review your selected package and its commercial terms
            before proceeding to order confirmation and checkout.
          </p>
        </div>
      </div>

      {!selection ? (
        <div className="card border-0 shadow-sm">
          <div className="card-body p-5 text-center">
            <i className="bi bi-credit-card text-primary fs-1 mb-3 d-block" />

            <h5 className="fw-bold">
              No subscription plan selected
            </h5>

            <p className="text-muted">
              Please review the available MCM subscription packages
              and select one to continue.
            </p>

            <button
              type="button"
              className="btn btn-primary px-4"
              onClick={() => router.push("/plans")}
            >
              Explore Subscription Plans
              <i className="bi bi-arrow-right ms-2" />
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="card border-0 shadow-sm mb-4">
            <div className="card-body p-4">
              <div className="d-flex justify-content-between align-items-start flex-wrap gap-3">
                <div>
                  <span className="badge bg-success-subtle text-success mb-3">
                    PLAN SELECTED
                  </span>

                  <h3
                    className="fw-bold mb-2"
                    style={{ color: "#123b66" }}
                  >
                    {selection.plan.name}
                  </h3>

                  <p className="text-muted mb-0">
                    Subscription code: {selection.plan.code}
                  </p>
                </div>

                <span className="badge bg-primary-subtle text-primary">
                  {selection.status}
                </span>
              </div>

              <hr className="my-4" />

              <div className="row g-4">
                <div className="col-md-6">
                  <p className="text-muted small mb-1">
                    Price per member
                  </p>

                  <h4 className="fw-bold">
                    {formatMoney(
                      selection.billing.price_per_member,
                      selection.billing.currency
                    )}
                  </h4>
                  <span className="text-muted small">
                    Per member / year
                  </span>
                </div>

                <div className="col-md-6">
                  <p className="text-muted small mb-1">
                    Minimum annual commitment
                  </p>

                  <h4 className="fw-bold">
                    {formatMoney(
                      selection.billing.minimum_annual_commitment,
                      selection.billing.currency
                    )}
                  </h4>
                  <span className="text-muted small">
                    Annual subscription
                  </span>
                </div>

                <div className="col-md-6">
                  <p className="text-muted small mb-1">
                    Billing interval
                  </p>

                  <strong>
                    {selection.billing.interval}
                  </strong>
                </div>

                <div className="col-md-6">
                  <p className="text-muted small mb-1">
                    Currency
                  </p>

                  <strong>
                    {selection.billing.currency}
                  </strong>
                </div>
              </div>
            </div>
          </div>

          <div className="card border-0 shadow-sm mb-4">
            <div className="card-body p-4">
              <h5 className="fw-bold mb-3">
                Selection Reference
              </h5>

              <p className="text-muted small mb-1">
                Reference number
              </p>

              <code className="text-break">
                {selection.reference}
              </code>

              <p className="text-muted small mt-3 mb-1">
                Selection expires
              </p>

              <strong>
                {new Date(selection.expires_at).toLocaleString()}
              </strong>
            </div>
          </div>

          <div className="alert alert-info border-0">
            <i className="bi bi-info-circle me-2" />

            Your subscription plan has been selected. No payment
            has been initiated and no subscription has been activated.
            You will review your order before proceeding to checkout.
          </div>

          <div className="d-flex justify-content-end">
            <button
              type="button"
              className="btn btn-outline-primary"
              onClick={() => router.push("/plans")}
            >
              Change Subscription Plan
            </button>
          </div>
        </>
      )}
    </DashboardLayout>
  );
}