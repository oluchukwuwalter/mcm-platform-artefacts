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

import {
  getOrganisationApplicationDraft,
  saveOrganisationApplicationDraft,
  validateOrganisationApplicationDraft,
  type OrganisationApplicationData,
  type OrganisationApplicationDraft,
  type OrganisationApplicationValidation,
} from "@/lib/api/organisation-applications";

const steps = [
  "Applicant Details",
  "Organisation Profile",
  "Description",
  "Contact Information",
  "Regional Settings",
  "Review & Validation",
];

const initialFormData: OrganisationApplicationData = {
  applicant_name: "",
  applicant_phone: "",
  legal_name: "",
  display_name: "",
  requested_slug: "",
  organisation_type: "",
  registration_number: "",
  description: "",
  short_description: "",
  contact_email: "",
  contact_phone: "",
  website_url: "",
  timezone: "UTC",
  default_currency: "GBP",
};

export default function ApplicantApplicationPage() {
  const router = useRouter();

  const [user, setUser] = useState<ApplicantUser | null>(null);
  const [draft, setDraft] =
    useState<OrganisationApplicationDraft | null>(null);

  const [formData, setFormData] =
    useState<OrganisationApplicationData>(initialFormData);

  const [currentStep, setCurrentStep] = useState(0);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const [validation, setValidation] =
    useState<OrganisationApplicationValidation | null>(null);

  useEffect(() => {
    let active = true;

    async function initialiseApplication() {
      if (!getAccessToken()) {
        router.replace("/login");
        return;
      }

      try {
        const applicant = await getApplicantProfile();

        const existingDraft =
          await getOrganisationApplicationDraft();

        if (!active) return;

        setUser(applicant);
        setDraft(existingDraft);

        const applicantName =
          [applicant.first_name, applicant.last_name]
            .filter(Boolean)
            .join(" ") || "";

        setFormData({
          ...initialFormData,
          ...existingDraft.data,
          applicant_name:
            existingDraft.data.applicant_name || applicantName,
        });
      } catch (err) {
        if (!active) return;

        clearAuthSession();
        router.replace("/login");
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    initialiseApplication();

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

  function updateField(
    field: keyof OrganisationApplicationData,
    value: string
  ) {
    setFormData((previous) => ({
      ...previous,
      [field]: value,
    }));

    setValidation(null);
    setError("");
    setMessage("");
  }

  async function saveDraft() {
    setSaving(true);
    setError("");
    setMessage("");

    try {
      const savedDraft =
        await saveOrganisationApplicationDraft(formData);

      setDraft(savedDraft);
      setMessage("Your application draft has been saved.");

      return true;
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to save your application."
      );

      return false;
    } finally {
      setSaving(false);
    }
  }

  async function handleContinue() {
    const saved = await saveDraft();

    if (saved) {
      setCurrentStep((previous) =>
        Math.min(previous + 1, steps.length - 1)
      );
    }
  }

  function handlePrevious() {
    setCurrentStep((previous) => Math.max(previous - 1, 0));
    setMessage("");
    setError("");
  }

  async function handleValidation() {
    const saved = await saveDraft();

    if (!saved) return;

    setSaving(true);

    try {
      const result =
        await validateOrganisationApplicationDraft();

      setValidation(result);

      if (result.is_complete) {
        setMessage(
          "Your draft contains all required information."
        );
      } else {
        setMessage(
          "Your draft is incomplete. Review the outstanding fields below."
        );
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to validate your application."
      );
    } finally {
      setSaving(false);
    }
  }

  function fieldError(field: string) {
    return validation?.errors?.[field]?.[0] || "";
  }

  function renderInput(
    label: string,
    name: keyof OrganisationApplicationData,
    required = false,
    type = "text",
    placeholder = ""
  ) {
    const errorMessage = fieldError(String(name));

    return (
      <div className="mb-3">
        <label className="form-label fw-semibold">
          {label}
          {required && <span className="text-danger ms-1">*</span>}
        </label>

        <input
          type={type}
          className={`form-control ${
            errorMessage ? "is-invalid" : ""
          }`}
          value={formData[name] || ""}
          onChange={(event) =>
            updateField(name, event.target.value)
          }
          placeholder={placeholder}
        />

        {errorMessage && (
          <div className="invalid-feedback">
            {errorMessage}
          </div>
        )}
      </div>
    );
  }

  function renderTextarea(
    label: string,
    name: keyof OrganisationApplicationData,
    placeholder: string,
    rows = 5
  ) {
   const errorMessage = fieldError(String(name));

    return (
      <div className="mb-3">
        <label className="form-label fw-semibold">
          {label}
        </label>

        <textarea
          className={`form-control ${
            errorMessage ? "is-invalid" : ""
          }`}
          rows={rows}
          value={formData[name] || ""}
          onChange={(event) =>
            updateField(name, event.target.value)
          }
          placeholder={placeholder}
        />

        {errorMessage && (
          <div className="invalid-feedback">
            {errorMessage}
          </div>
        )}
      </div>
    );
  }

  function renderStep() {
    switch (currentStep) {
      case 0:
        return (
          <>
            <h5 className="fw-bold mb-2">
              Applicant Details
            </h5>

            <p className="text-muted mb-4">
              Provide the details of the person responsible
              for this organisation application.
            </p>

            {renderInput(
              "Applicant Full Name",
              "applicant_name",
              true
            )}

            <div className="mb-3">
              <label className="form-label fw-semibold">
                Registered Email Address
              </label>

              <input
                type="email"
                className="form-control bg-light"
                value={user?.email || ""}
                disabled
              />

              <small className="text-muted">
                This address is linked to your MCM applicant account.
              </small>
            </div>

            {renderInput(
              "Applicant Telephone",
              "applicant_phone",
              false,
              "tel",
              "Enter your telephone number"
            )}
          </>
        );

      case 1:
        return (
          <>
            <h5 className="fw-bold mb-2">
              Organisation Profile
            </h5>

            <p className="text-muted mb-4">
              Enter the legal identity and registration
              information of your organisation.
            </p>

            {renderInput(
              "Legal Organisation Name",
              "legal_name",
              true,
              "text",
              "Registered legal name"
            )}

            {renderInput(
              "Organisation Display Name",
              "display_name",
              true,
              "text",
              "Name displayed on your organisation portal"
            )}

            <div className="mb-3">
              <label className="form-label fw-semibold">
                Organisation Type
                <span className="text-danger ms-1">*</span>
              </label>

              <select
                className={`form-select ${
                  fieldError("organisation_type")
                    ? "is-invalid"
                    : ""
                }`}
                value={formData.organisation_type || ""}
                onChange={(event) =>
                  updateField(
                    "organisation_type",
                    event.target.value
                  )
                }
              >
                <option value="">Select organisation type</option>
                <option value="ASSOCIATION">Association</option>
                <option value="INSTITUTE">Institute</option>
                <option value="CERTIFICATION_BODY">
                  Certification Body
                </option>
                <option value="PROFESSIONAL_BODY">
                  Professional Body
                </option>
                <option value="OTHER">Other</option>
              </select>

              {fieldError("organisation_type") && (
                <div className="invalid-feedback">
                  {fieldError("organisation_type")}
                </div>
              )}
            </div>

            {renderInput(
              "Registration Number",
              "registration_number",
              false,
              "text",
              "CAC or other registration number"
            )}

            {renderInput(
              "Preferred Portal URL Slug",
              "requested_slug",
              false,
              "text",
              "e.g. nappmed"
            )}

            <div className="alert alert-light border small">
              Your preferred portal URL will be subject to
              availability and administrative approval.
            </div>
          </>
        );

      case 2:
        return (
          <>
            <h5 className="fw-bold mb-2">
              Organisation Description
            </h5>

            <p className="text-muted mb-4">
              Tell us about your organisation, its objectives
              and its professional activities.
            </p>

            {renderInput(
              "Short Description",
              "short_description",
              false,
              "text",
              "A brief summary of your organisation"
            )}

            {renderTextarea(
              "Full Organisation Description",
              "description",
              "Describe the organisation, its mandate, membership and activities."
            )}
          </>
        );

      case 3:
        return (
          <>
            <h5 className="fw-bold mb-2">
              Contact Information
            </h5>

            <p className="text-muted mb-4">
              Provide the official contact details that
              MCM can use to communicate with your organisation.
            </p>

            {renderInput(
              "Official Contact Email",
              "contact_email",
              true,
              "email",
              "organisation@example.com"
            )}

            {renderInput(
              "Official Contact Telephone",
              "contact_phone",
              false,
              "tel",
              "Enter organisation telephone number"
            )}

            {renderInput(
              "Organisation Website",
              "website_url",
              false,
              "url",
              "https://www.example.com"
            )}
          </>
        );

      case 4:
        return (
          <>
            <h5 className="fw-bold mb-2">
              Regional Settings
            </h5>

            <p className="text-muted mb-4">
              Configure the default regional settings for
              your organisation portal.
            </p>

            <div className="mb-3">
              <label className="form-label fw-semibold">
                Time Zone
              </label>

              <select
                className="form-select"
                value={formData.timezone || "UTC"}
                onChange={(event) =>
                  updateField("timezone", event.target.value)
                }
              >
                <option value="UTC">UTC</option>
                <option value="Europe/London">
                  Europe/London
                </option>
                <option value="Africa/Lagos">
                  Africa/Lagos
                </option>
                <option value="America/New_York">
                  America/New_York
                </option>
              </select>
            </div>

            <div className="mb-3">
              <label className="form-label fw-semibold">
                Default Currency
              </label>

              <select
                className="form-select"
                value={formData.default_currency || "GBP"}
                onChange={(event) =>
                  updateField(
                    "default_currency",
                    event.target.value
                  )
                }
              >
                <option value="GBP">GBP - British Pound</option>
                <option value="NGN">NGN - Nigerian Naira</option>
                <option value="USD">USD - US Dollar</option>
                <option value="EUR">EUR - Euro</option>
              </select>
            </div>

            <div className="alert alert-info small">
              These settings establish the organisation's
              initial regional preferences.
            </div>
          </>
        );

      case 5:
        return (
          <>
            <h5 className="fw-bold mb-2">
              Review Your Application
            </h5>

            <p className="text-muted mb-4">
              Review the information entered before checking
              whether your draft is complete.
            </p>

            {[
              {
                title: "Applicant Details",
                fields: [
                  ["Applicant Name", formData.applicant_name],
                  ["Applicant Email", user?.email],
                  ["Telephone", formData.applicant_phone],
                ],
              },
              {
                title: "Organisation Profile",
                fields: [
                  ["Legal Name", formData.legal_name],
                  ["Display Name", formData.display_name],
                  ["Organisation Type", formData.organisation_type],
                  ["Registration Number", formData.registration_number],
                  ["Portal Slug", formData.requested_slug],
                ],
              },
              {
                title: "Organisation Description",
                fields: [
                  ["Short Description", formData.short_description],
                  ["Description", formData.description],
                ],
              },
              {
                title: "Contact Information",
                fields: [
                  ["Contact Email", formData.contact_email],
                  ["Contact Telephone", formData.contact_phone],
                  ["Website", formData.website_url],
                ],
              },
              {
                title: "Regional Settings",
                fields: [
                  ["Time Zone", formData.timezone],
                  ["Currency", formData.default_currency],
                ],
              },
            ].map((section) => (
              <div
                className="border rounded-3 p-3 mb-3"
                key={section.title}
              >
                <h6 className="fw-bold text-primary mb-3">
                  {section.title}
                </h6>

                {section.fields.map(([label, value]) => (
                  <div
                    className="row mb-2"
                    key={label}
                  >
                    <div className="col-md-4 text-muted small">
                      {label}
                    </div>

                    <div className="col-md-8 fw-semibold text-break">
                      {value || "Not provided"}
                    </div>
                  </div>
                ))}
              </div>
            ))}

            {validation && (
              <div
                className={`alert ${
                  validation.is_complete
                    ? "alert-success"
                    : "alert-warning"
                }`}
              >
                <strong>
                  {validation.is_complete
                    ? "Draft validation successful"
                    : "Additional information required"}
                </strong>

                {!validation.is_complete && (
                  <ul className="mt-2 mb-0">
                    {Object.entries(validation.errors).map(
                      ([field, errors]) => (
                        <li key={field}>
                          <strong>{field.replaceAll("_", " ")}:</strong>{" "}
                          {errors.join(", ")}
                        </li>
                      )
                    )}
                  </ul>
                )}
              </div>
            )}

            <div className="alert alert-light border small">
              <i className="bi bi-info-circle me-2" />
              This step only validates your saved draft.
              It does not submit your formal application,
              initiate payment or activate an organisation portal.
            </div>
          </>
        );

      default:
        return null;
    }
  }

  if (loading) {
    return (
      <div className="min-vh-100 d-flex align-items-center justify-content-center">
        <div className="text-center">
          <div className="spinner-border text-primary mb-3" />
          <p className="text-muted">
            Loading your organisation application...
          </p>
        </div>
      </div>
    );
  }

  if (!user) return null;

  const fullName =
    [user.first_name, user.last_name]
      .filter(Boolean)
      .join(" ") || user.email;

  return (
    <DashboardLayout
      sidebar={<ApplicantSidebar />}
      title="Organisation Application"
      description="Register your organisation on the MCM platform."
      userName={fullName}
      userRole="Applicant"
      onSignOut={handleSignOut}
    >
      <div className="container-fluid px-0">

        {/* Page heading */}
        <div className="mb-4">
          <span className="badge bg-primary-subtle text-primary mb-2">
            ORGANISATION ONBOARDING
          </span>

          <h3 className="fw-bold mb-2">
            Organisation Registration
          </h3>

          <p className="text-muted mb-0">
            Complete the following sections to prepare your
            organisation application.
          </p>
        </div>

        {/* Progress indicator */}
        <div className="card border-0 shadow-sm mb-4">
          <div className="card-body p-4">

            <div className="d-flex justify-content-between mb-2">
              <span className="fw-semibold small">
                Application Progress
              </span>

              <span className="text-primary fw-bold small">
                {currentStep + 1} of {steps.length}
              </span>
            </div>

            <div
              className="progress mb-4"
              style={{ height: "8px" }}
            >
              <div
                className="progress-bar"
                role="progressbar"
                style={{
                  width: `${
                    ((currentStep + 1) / steps.length) * 100
                  }%`,
                }}
              />
            </div>

            <div className="row g-2">
              {steps.map((step, index) => (
                <div
                  className="col-6 col-md-4 col-xl-2"
                  key={step}
                >
                  <button
                    type="button"
                    className={`btn btn-sm w-100 ${
                      currentStep === index
                        ? "btn-primary"
                        : index < currentStep
                        ? "btn-outline-primary"
                        : "btn-outline-secondary"
                    }`}
                    onClick={() => {
                      setCurrentStep(index);
                      setMessage("");
                      setError("");
                    }}
                  >
                    <span className="me-1">
                      {index + 1}.
                    </span>
                    {step}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Application form */}
        <div className="card border-0 shadow-sm">
          <div className="card-body p-4 p-lg-5">

            {draft && (
              <div className="d-flex justify-content-between flex-wrap gap-2 mb-4">
                <span className="text-muted small">
                  Draft reference: {draft.id}
                </span>

                <span className="badge bg-success-subtle text-success">
                  {draft.status}
                </span>
              </div>
            )}

            {message && (
              <div className="alert alert-success">
                {message}
              </div>
            )}

            {error && (
              <div className="alert alert-danger">
                {error}
              </div>
            )}

            {renderStep()}

            <hr className="my-4" />

            <div className="d-flex justify-content-between flex-wrap gap-2">

              <button
                type="button"
                className="btn btn-outline-secondary"
                onClick={handlePrevious}
                disabled={currentStep === 0 || saving}
              >
                <i className="bi bi-arrow-left me-2" />
                Previous
              </button>

              <div className="d-flex gap-2 flex-wrap">

                <button
                  type="button"
                  className="btn btn-outline-primary"
                  onClick={saveDraft}
                  disabled={saving}
                >
                  {saving ? (
                    <>
                      <span className="spinner-border spinner-border-sm me-2" />
                      Saving...
                    </>
                  ) : (
                    <>
                      <i className="bi bi-cloud-check me-2" />
                      Save Draft
                    </>
                  )}
                </button>

                {currentStep < steps.length - 1 ? (
                  <button
                    type="button"
                    className="btn btn-primary px-4"
                    onClick={handleContinue}
                    disabled={saving}
                  >
                    Continue
                    <i className="bi bi-arrow-right ms-2" />
                  </button>
                ) : (
                  <button
                    type="button"
                    className="btn btn-primary px-4"
                    onClick={handleValidation}
                    disabled={saving}
                  >
                    <i className="bi bi-shield-check me-2" />
                    Validate Draft
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>

      </div>
    </DashboardLayout>
  );
}