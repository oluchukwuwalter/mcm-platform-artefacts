"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  getSubscriptionCatalogue,
  selectSubscriptionPlan,
  type SubscriptionCatalogueItem,
} from "@/lib/api/subscriptions";
import { isAuthenticated } from "@/lib/auth/auth";
import PublicNavbar from "@/components/public/PublicNavbar";

const CURRENCY = "NGN";

export default function SubscriptionPlansPage() {
  const router = useRouter();

  const [plans, setPlans] = useState<SubscriptionCatalogueItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectingPlan, setSelectingPlan] = useState<string | null>(null);
  const [selectedPlan, setSelectedPlan] =
    useState<SubscriptionCatalogueItem | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;

    async function loadPlans() {
      setLoading(true);
      setError("");

      try {
        const response = await getSubscriptionCatalogue(CURRENCY);

        if (active) {
          setPlans(response.results);
        }
      } catch (err) {
        if (active) {
          setPlans([]);
          setError(
            err instanceof Error
              ? err.message
              : "Unable to retrieve subscription plans."
          );
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    loadPlans();

    return () => {
      active = false;
    };
  }, []);

  function formatMoney(value: string) {
    const amount = Number(value);

    if (!Number.isFinite(amount)) return value;

    return new Intl.NumberFormat("en-NG", {
      style: "currency",
      currency: CURRENCY,
      maximumFractionDigits: 0,
    }).format(amount);
  }

  function getEntitlement(
    plan: SubscriptionCatalogueItem,
    key: string
  ) {
    return plan.entitlements.find(
      (entitlement) => entitlement.key === key
    );
  }

  function getKeyFeatures(plan: SubscriptionCatalogueItem) {
    const features = [
      {
        key: "MEMBERSHIP_MANAGEMENT",
        label: "Membership Management",
      },
      {
        key: "CERTIFICATE_MANAGEMENT",
        label: "Certificate Management",
      },
      {
        key: "ORGANISATION_WEBSITE",
        label: "CMS Website & Custom Domain",
      },
      {
        key: "CUSTOM_ORGANISATIONAL_EMAIL",
        label: "Custom Organisational Email",
      },
    ];

    return features.filter((feature) => {
      const entitlement = getEntitlement(plan, feature.key);
      return entitlement?.value === true;
    });
  }

  async function handlePlanSelection(plan: SubscriptionCatalogueItem) {
    setSelectingPlan(plan.version.id);
    setError("");

    try {
      const response = await selectSubscriptionPlan(
        plan.version.id,
        CURRENCY
      );

      sessionStorage.setItem(
        "mcm_plan_selection",
        JSON.stringify(response)
      );

      setSelectedPlan(null);

      if (isAuthenticated()) {
        router.push("/applicant/dashboard/subscription/");
      } else {
        router.push(
          `/login?selection_reference=${encodeURIComponent(response.reference)}`
        );
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to select this subscription plan."
      );
    } finally {
      setSelectingPlan(null);
    }
  }

  function renderPlanDetails(plan: SubscriptionCatalogueItem) {
    const templateLimit = getEntitlement(
      plan,
      "CERTIFICATE_TEMPLATE_LIMIT"
    );

    const customEmail = getEntitlement(
      plan,
      "CUSTOM_ORGANISATIONAL_EMAIL"
    );

    const website = getEntitlement(
      plan,
      "ORGANISATION_WEBSITE"
    );

    return (
      <div className="row g-3">
        <div className="col-12">
          <h6 className="fw-bold mb-3">Membership capacity</h6>

          <div className="d-flex justify-content-between py-2 border-bottom">
            <span className="text-secondary">Minimum members</span>
            <strong>{plan.version.minimum_members}</strong>
          </div>

          <div className="d-flex justify-content-between py-2">
            <span className="text-secondary">Maximum members</span>
            <strong>
              {plan.version.maximum_members ?? "Unlimited"}
            </strong>
          </div>
        </div>

        <div className="col-12">
          <h6 className="fw-bold mb-3">Plan features</h6>

          <FeatureRow
            title="Membership Management"
            description="Manage and maintain your organisation's membership records."
            included={
              getEntitlement(plan, "MEMBERSHIP_MANAGEMENT")?.value === true
            }
          />

          <FeatureRow
            title="Certificate Management"
            description="Manage, generate and verify membership certificates."
            included={
              getEntitlement(plan, "CERTIFICATE_MANAGEMENT")?.value === true
            }
          />

          <FeatureRow
            title="Certificate Templates"
            description="Maximum number of certificate templates available."
            detail={templateLimit?.value ?? "Not specified"}
          />

          <FeatureRow
            title="CMS-Powered Organisation Website"
            description="Public-facing organisational website with an integrated content management system and custom-domain support."
            included={website?.value === true}
          />

          <FeatureRow
            title="Custom Organisational Email"
            description="Custom organisational email capability."
            included={customEmail?.value === true}
          />
        </div>
      </div>
    );
  }

  return (
    <main
  className="min-vh-100 bg-light"
  style={{ paddingTop: "82px" }}
>

      <PublicNavbar />

      {/* PLANS SECTION */}
      <section className="py-5">
        <div className="container">

          <div className="text-center mb-5">
            <span
              className="badge rounded-pill px-3 py-2 mb-3"
              style={{
                backgroundColor: "#fff0d8",
                color: "#98651b",
              }}
            >
              MEMBERSHIP & CERTIFICATION MANAGEMENT
            </span>

            <h1
              className="display-5 fw-bold mb-3"
              style={{ color: "#123b66" }}
            >
              Choose Your Subscription Plan
            </h1>

            <p
              className="text-secondary mx-auto"
              style={{ maxWidth: 700 }}
            >
              Select the subscription package that suits your organisation.
              All plans are billed annually and include access to the MCM
              membership and certification management platform.
            </p>
          </div>

          {error && (
            <div className="alert alert-danger" role="alert">
              {error}
            </div>
          )}

          {/* LOADING */}
          {loading ? (
            <div className="text-center py-5">
              <div className="spinner-border text-primary" role="status">
                <span className="visually-hidden">
                  Loading plans...
                </span>
              </div>

              <p className="text-secondary mt-3">
                Loading available subscription plans...
              </p>
            </div>
          ) : plans.length === 0 ? (
            <div className="text-center bg-white rounded-4 shadow-sm p-5">
              <h4 style={{ color: "#123b66" }}>
                No subscription plans available
              </h4>

              <p className="text-secondary mb-0">
                There are currently no published subscription plans available.
                Please contact the platform administrator.
              </p>
            </div>
          ) : (

            /* COMPACT PLAN CARDS */
            <div className="row g-4 justify-content-center">
              {plans.map((plan) => {
                const keyFeatures = getKeyFeatures(plan);

                return (
                  <div
                    className="col-12 col-md-6 col-xl-4"
                    key={plan.version.id}
                  >
                    <article
                      className="card h-100 border-0 rounded-4 shadow-sm"
                      style={{
                        borderTop: "4px solid #e6a23c",
                      }}
                    >
                      <div className="card-body p-4 d-flex flex-column">

                        <div className="mb-3">
                          <h3
                            className="fw-bold mb-2"
                            style={{ color: "#123b66" }}
                          >
                            {plan.plan.name}
                          </h3>

                          <p className="text-secondary small mb-0">
                            {plan.plan.description}
                          </p>
                        </div>

                        {/* PRICE */}
                        <div className="py-3 border-top border-bottom mb-3">
                          <div className="fw-bold fs-3 text-dark">
                            {formatMoney(plan.pricing.price_per_member)}
                          </div>

                          <div className="small text-secondary">
                            Per member / year
                          </div>

                          <div className="small mt-2">
                            Minimum annual commitment:{" "}
                            <strong>
                              {formatMoney(
                                plan.pricing.minimum_annual_commitment
                              )}
                            </strong>
                          </div>
                        </div>

                        {/* CAPACITY */}
                        <div className="mb-3">
                          <div className="d-flex justify-content-between small">
                            <span className="text-secondary">
                              Membership capacity
                            </span>

                            <strong>
                              {plan.version.maximum_members ?? "Unlimited"}
                            </strong>
                          </div>
                        </div>

                        {/* KEY FEATURES */}
                        <div className="flex-grow-1 mb-3">
                          <h6 className="fw-bold mb-3">
                            Key Features
                          </h6>

                          {keyFeatures.map((feature) => (
                            <div
                              key={feature.key}
                              className="d-flex align-items-center gap-2 mb-2 small"
                            >
                              <i
                                className="bi bi-check-circle-fill"
                                style={{ color: "#198754" }}
                              />

                              <span>{feature.label}</span>
                            </div>
                          ))}
                        </div>

                        {/* VIEW DETAILS */}
                        <button
                          type="button"
                          className="btn w-100 py-2 fw-semibold"
                          style={{
                            border: "1px solid #123b66",
                            color: "#123b66",
                          }}
                          onClick={() => setSelectedPlan(plan)}
                        >
                          View Details
                        </button>

                        <p className="text-center text-secondary small mt-3 mb-0">
                          Annual subscription · No trial period
                        </p>

                      </div>
                    </article>
                  </div>
                );
              })}
            </div>
          )}

          <div className="text-center mt-5">
            <p className="text-secondary small">
              Need assistance choosing a subscription package?
            </p>

            <a
              href="/"
              className="text-decoration-none fw-semibold"
              style={{ color: "#123b66" }}
            >
              Return to MCM homepage
            </a>
          </div>

        </div>
      </section>

      {/* PLAN DETAILS MODAL */}
      {selectedPlan && (
        <div
          className="position-fixed top-0 start-0 w-100 h-100 d-flex align-items-center justify-content-center p-3"
          style={{
            backgroundColor: "rgba(0,0,0,0.6)",
            zIndex: 1050,
          }}
          onClick={() => setSelectedPlan(null)}
        >
          <div
            className="bg-white rounded-4 shadow-lg w-100"
            style={{
              maxWidth: 760,
              maxHeight: "90vh",
              overflowY: "auto",
            }}
            role="dialog"
            aria-modal="true"
            aria-labelledby="plan-details-title"
            onClick={(event) => event.stopPropagation()}
          >
            {/* MODAL HEADER */}
            <div
              className="p-4 text-white d-flex justify-content-between align-items-center"
              style={{ backgroundColor: "#123b66" }}
            >
              <div>
                <h3
                  className="fw-bold mb-1"
                  id="plan-details-title"
                >
                  {selectedPlan.plan.name} Plan
                </h3>

                <small>Subscription package details</small>
              </div>

              <button
                type="button"
                className="btn-close btn-close-white"
                aria-label="Close"
                onClick={() => setSelectedPlan(null)}
              />
            </div>

            {/* MODAL BODY */}
            <div className="p-4">

              <p className="text-secondary">
                {selectedPlan.plan.description}
              </p>

              <div className="bg-light rounded-3 p-3 mb-4">
                <div className="row g-3">
                  <div className="col-12 col-md-6">
                    <small className="text-secondary">
                      Annual price per member
                    </small>

                    <h4 className="fw-bold mb-0">
                      {formatMoney(
                        selectedPlan.pricing.price_per_member
                      )}
                    </h4>
                  </div>

                  <div className="col-12 col-md-6">
                    <small className="text-secondary">
                      Minimum annual commitment
                    </small>

                    <h4 className="fw-bold mb-0">
                      {formatMoney(
                        selectedPlan.pricing.minimum_annual_commitment
                      )}
                    </h4>
                  </div>
                </div>
              </div>

              {renderPlanDetails(selectedPlan)}

              <div className="alert alert-info small mt-4 mb-0">
                Select this plan to proceed with your application.
                Your selected plan will be saved to your applicant account. 
                Payment and subscription activation will be handled in a subsequent stage.
              </div>

            </div>

            {/* MODAL FOOTER */}
            <div className="p-4 border-top d-flex flex-column flex-sm-row gap-2 justify-content-end">

              <button
                type="button"
                className="btn btn-outline-secondary px-4"
                onClick={() => setSelectedPlan(null)}
              >
                Close
              </button>

              <button
                type="button"
                className="btn text-white px-4"
                style={{ backgroundColor: "#123b66" }}
                disabled={selectingPlan !== null}
                onClick={() => handlePlanSelection(selectedPlan)}
              >
                {selectingPlan === selectedPlan.version.id
                  ? "Selecting..."
                  : "Choose Plan"}
              </button>

            </div>
          </div>
        </div>
      )}

      {/* FOOTER */}
      <footer
        className="py-4 text-center text-white"
        style={{ backgroundColor: "#0b2948" }}
      >
        <div className="container">
          <p className="small mb-0">
            © {new Date().getFullYear()} Multisims Membership & Certification
            Management Platform.
          </p>
        </div>
      </footer>

    </main>
  );
}

/* FEATURE ROW COMPONENT */

function FeatureRow({
  title,
  description,
  included,
  detail,
}: {
  title: string;
  description: string;
  included?: boolean;
  detail?: string | number | boolean;
}) {
  return (
    <div className="d-flex gap-3 py-3 border-bottom">
      <div>
        <i
          className={`bi ${
            included === false
              ? "bi-x-circle-fill text-secondary"
              : "bi-check-circle-fill text-success"
          }`}
        />
      </div>

      <div>
        <div className="fw-semibold">{title}</div>

        <div className="small text-secondary mt-1">
          {description}
        </div>

        {detail !== undefined && (
          <div className="small fw-semibold mt-1">
            {detail}
          </div>
        )}

        {included !== undefined && (
          <div className="small fw-semibold mt-1">
            {included ? "Included" : "Not included"}
          </div>
        )}
      </div>
    </div>
  );
}