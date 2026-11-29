"use client";

import { type FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import PublicNavbar from "@/components/public/PublicNavbar";
import { completeRegistration } from "@/lib/auth/auth-service";
import TurnstileWidget from "@/components/forms/TurnstileWidget";

export default function CompleteRegistrationPage() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [selectionReference, setSelectionReference] = useState("");

  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");

  const [captchaToken, setCaptchaToken] = useState("");
  const [captchaResetKey, setCaptchaResetKey] = useState(0);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  /* =====================================================
     REGISTRATION SESSION CHECK
  ===================================================== */

  useEffect(() => {
    const storedEmail = sessionStorage.getItem(
      "mcm_registration_email"
    );

    const storedReference = sessionStorage.getItem(
      "mcm_selection_reference"
    );

    const verified = sessionStorage.getItem(
      "mcm_registration_verified"
    );

    if (!storedEmail || !storedReference || verified !== "true") {
      router.replace("/register");
      return;
    }

    setEmail(storedEmail);
    setSelectionReference(storedReference);
  }, [router]);

  /* =====================================================
     COMPLETE REGISTRATION
  ===================================================== */

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");

    if (password !== passwordConfirm) {
      setError("Your passwords do not match.");
      return;
    }

    if (!captchaToken) {
      setError("Please complete the CAPTCHA verification.");
      return;
    }

    if (!email || !selectionReference) {
      setError(
        "Your registration session is incomplete. Please restart registration."
      );
      return;
    }

    setLoading(true);

    try {
      await completeRegistration({
        email,
        selection_reference: selectionReference,
        captcha_token: captchaToken,
        first_name: firstName.trim(),
        last_name: lastName.trim(),
        password,
        password_confirm: passwordConfirm,
      });

      sessionStorage.removeItem("mcm_registration_email");
      sessionStorage.removeItem("mcm_selection_reference");
      sessionStorage.removeItem("mcm_registration_verified");

      router.replace("/applicant/dashboard");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to complete your registration."
      );

      setCaptchaToken("");
      setCaptchaResetKey((previous) => previous + 1);
    } finally {
      setLoading(false);
    }
  }

  /* =====================================================
     PAGE
  ===================================================== */

  return (
    <main
      className="min-vh-100 bg-light"
      style={{ paddingTop: "82px" }}
    >
      {/* SHARED MCM NAVIGATION */}
      <PublicNavbar />

      {/* REGISTRATION FORM */}
      <section className="container py-5">
        <div className="row justify-content-center">
          <div className="col-12 col-md-9 col-lg-7">

            <div className="card border-0 shadow-sm rounded-4">
              <div className="card-body p-4 p-md-5">

                {/* PAGE INTRODUCTION */}
                <div className="text-center mb-4">

                  <span className="badge rounded-pill px-3 py-2 mb-3 bg-success-subtle text-success">
                    <i className="bi bi-check-circle-fill me-1"></i>
                    EMAIL VERIFIED
                  </span>

                  <h1
                    className="h3 fw-bold mb-2"
                    style={{ color: "#123b66" }}
                  >
                    Complete Your Registration
                  </h1>

                  <p className="text-secondary">
                    Provide your personal details and create a secure
                    password for your MCM applicant account.
                  </p>

                  <p className="fw-semibold text-dark">
                    {email || "Loading..."}
                  </p>

                </div>

                {/* REGISTRATION PROGRESS */}
                <div className="d-flex justify-content-center gap-2 mb-4 flex-wrap">

                  <span className="badge bg-success rounded-pill">
                    1. Email
                  </span>

                  <span className="badge bg-success rounded-pill">
                    2. Verified
                  </span>

                  <span className="badge bg-primary rounded-pill">
                    3. Account
                  </span>

                </div>

                {/* ERROR MESSAGE */}
                {error && (
                  <div className="alert alert-danger" role="alert">
                    <i className="bi bi-exclamation-circle me-2"></i>
                    {error}
                  </div>
                )}

                {/* ACCOUNT FORM */}
                <form onSubmit={handleSubmit}>

                  {/* APPLICANT NAME */}
                  <div className="row g-3 mb-3">

                    <div className="col-md-6">

                      <label
                        htmlFor="firstName"
                        className="form-label fw-semibold"
                      >
                        First Name
                      </label>

                      <input
                        id="firstName"
                        type="text"
                        className="form-control form-control-lg"
                        placeholder="First name"
                        value={firstName}
                        onChange={(event) =>
                          setFirstName(event.target.value)
                        }
                        autoComplete="given-name"
                        maxLength={150}
                        required
                        disabled={loading}
                      />

                    </div>

                    <div className="col-md-6">

                      <label
                        htmlFor="lastName"
                        className="form-label fw-semibold"
                      >
                        Last Name
                      </label>

                      <input
                        id="lastName"
                        type="text"
                        className="form-control form-control-lg"
                        placeholder="Last name"
                        value={lastName}
                        onChange={(event) =>
                          setLastName(event.target.value)
                        }
                        autoComplete="family-name"
                        maxLength={150}
                        required
                        disabled={loading}
                      />

                    </div>

                  </div>

                  {/* PASSWORD */}
                  <div className="mb-3">

                    <label
                      htmlFor="password"
                      className="form-label fw-semibold"
                    >
                      Password
                    </label>

                    <input
                      id="password"
                      type="password"
                      className="form-control form-control-lg"
                      placeholder="Create a password"
                      value={password}
                      onChange={(event) =>
                        setPassword(event.target.value)
                      }
                      autoComplete="new-password"
                      required
                      disabled={loading}
                    />

                  </div>

                  {/* CONFIRM PASSWORD */}
                  <div className="mb-4">

                    <label
                      htmlFor="passwordConfirm"
                      className="form-label fw-semibold"
                    >
                      Confirm Password
                    </label>

                    <input
                      id="passwordConfirm"
                      type="password"
                      className="form-control form-control-lg"
                      placeholder="Confirm your password"
                      value={passwordConfirm}
                      onChange={(event) =>
                        setPasswordConfirm(event.target.value)
                      }
                      autoComplete="new-password"
                      required
                      disabled={loading}
                    />

                  </div>

                  {/* SECURITY VERIFICATION */}
                  <div className="mb-4">

                    <label className="form-label fw-semibold">
                      Security Verification
                    </label>

                    <TurnstileWidget
                      onTokenChange={setCaptchaToken}
                      resetKey={captchaResetKey}
                    />

                  </div>

                  {/* CREATE ACCOUNT */}
                  <button
                    type="submit"
                    className="btn btn-lg w-100 text-white fw-semibold"
                    style={{ backgroundColor: "#123b66" }}
                    disabled={loading || !captchaToken || !email}
                  >
                    {loading ? (
                      <>
                        <span className="spinner-border spinner-border-sm me-2" />
                        Creating Account...
                      </>
                    ) : (
                      <>
                        Create Applicant Account
                        <i className="bi bi-arrow-right ms-2"></i>
                      </>
                    )}
                  </button>

                </form>

                {/* IMPORTANT ACCOUNT INFORMATION */}
                <div className="text-center mt-4">

                  <p className="text-secondary small mb-0">
                    Your applicant account does not automatically create
                    an organisation or activate a subscription.
                  </p>

                </div>

              </div>
            </div>

            {/* FOOTER */}
            <p className="text-center text-secondary small mt-4">
              © {new Date().getFullYear()} Multisims Membership & Certification
              Management Platform.
            </p>

          </div>
        </div>
      </section>
    </main>
  );
}