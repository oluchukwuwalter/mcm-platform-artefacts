
"use client";

import { Suspense, useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";

import { requestRegistrationOTP } from "@/lib/auth/auth-service";
import TurnstileWidget from "@/components/forms/TurnstileWidget";
import PublicNavbar from "@/components/public/PublicNavbar";

function RegistrationContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const selectionReference =
    searchParams.get("selection_reference") || "";

  const [email, setEmail] = useState("");
  const [captchaToken, setCaptchaToken] = useState("");
  const [captchaResetKey, setCaptchaResetKey] = useState(0);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [registrationBlocked, setRegistrationBlocked] =
    useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setError("");
    setRegistrationBlocked(false);

    if (!selectionReference) {
      setError(
        "Your subscription plan selection is missing. Please select a plan again."
      );
      return;
    }

    if (!captchaToken) {
      setError("Please complete the CAPTCHA verification.");
      return;
    }

    const normalizedEmail = email.trim().toLowerCase();

    if (!normalizedEmail) {
      setError("Please enter your email address.");
      return;
    }

    setLoading(true);

    try {
      const response = await requestRegistrationOTP({
        email: normalizedEmail,
        selection_reference: selectionReference,
        captcha_token: captchaToken,
      });

      // An eligible registration response includes
      // the subscription selection reference.
      if (
        !response.selection_reference ||
        response.selection_reference !== selectionReference
      ) {
        setRegistrationBlocked(true);

        setError(
          "Unable to process your request. Try signing in if you have already created an account, or click Forgot Password if you have forgotten your password."
        );

        setCaptchaToken("");
        setCaptchaResetKey((previous) => previous + 1);

        return;
      }

      // Save registration details only after an eligible
      // registration OTP request has been accepted.
      sessionStorage.setItem(
        "mcm_registration_email",
        normalizedEmail
      );

      sessionStorage.setItem(
        "mcm_selection_reference",
        response.selection_reference
      );

      sessionStorage.removeItem("mcm_registration_verified");

      router.push("/register/verify");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to request your verification code. Please try again."
      );

      setCaptchaToken("");
      setCaptchaResetKey((previous) => previous + 1);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main
      className="min-vh-100 bg-light"
      style={{ paddingTop: "82px" }}
    >
      {/* SHARED MCM NAVIGATION */}
      <PublicNavbar />

      {/* REGISTRATION SECTION */}
      <section className="container py-5">
        <div className="row justify-content-center">
          <div className="col-12 col-md-9 col-lg-6">

            <div className="card border-0 shadow-sm rounded-4">
              <div className="card-body p-4 p-md-5">

                {/* PAGE INTRODUCTION */}
                <div className="text-center mb-4">

                  <span
                    className="badge rounded-pill px-3 py-2 mb-3"
                    style={{
                      backgroundColor: "#fff0d8",
                      color: "#98651b",
                    }}
                  >
                    APPLICANT REGISTRATION
                  </span>

                  <h1
                    className="h3 fw-bold mb-2"
                    style={{ color: "#123b66" }}
                  >
                    Create Your Applicant Account
                  </h1>

                  <p className="text-secondary small">
                    Enter your email address to begin the registration
                    process. We will send you a verification code.
                  </p>

                </div>

                {/* REGISTRATION PROGRESS */}
                <div className="d-flex justify-content-center gap-2 mb-4">

                  <span className="badge bg-primary rounded-pill">
                    1. Email
                  </span>

                  <span className="badge bg-secondary rounded-pill">
                    2. Verify
                  </span>

                  <span className="badge bg-secondary rounded-pill">
                    3. Account
                  </span>

                </div>

                {/* ERROR MESSAGE */}
                {error && (
                  <div
                    className="alert alert-danger"
                    role="alert"
                  >
                    <div>{error}</div>

                    {/* ACCOUNT RECOVERY OPTIONS */}
                    {registrationBlocked && (
                      <div className="mt-3 d-flex flex-wrap gap-3">

                        <Link
                          href="/login"
                          className="fw-semibold text-decoration-none"
                          style={{ color: "#123b66" }}
                        >
                          <i className="bi bi-box-arrow-in-right me-1" />
                          Sign In
                        </Link>

                        <Link
                          href="/forgot-password"
                          className="fw-semibold text-decoration-none"
                          style={{ color: "#123b66" }}
                        >
                          <i className="bi bi-key me-1" />
                          Forgot Password?
                        </Link>

                      </div>
                    )}
                  </div>
                )}

                {/* REGISTRATION FORM */}
                <form onSubmit={handleSubmit}>

                  {/* EMAIL ADDRESS */}
                  <div className="mb-4">

                    <label
                      htmlFor="email"
                      className="form-label fw-semibold"
                    >
                      Email Address
                    </label>

                    <input
                      id="email"
                      name="email"
                      type="email"
                      className="form-control form-control-lg"
                      placeholder="Enter your email address"
                      value={email}
                      onChange={(event) => {
                        setEmail(event.target.value);
                        setError("");
                        setRegistrationBlocked(false);
                      }}
                      autoComplete="email"
                      required
                      maxLength={254}
                      disabled={loading}
                    />

                    <div className="form-text">
                      Use an email address you can access. Your
                      verification code will be sent here.
                    </div>

                  </div>

                  {/* CAPTCHA */}
                  <div className="mb-4">

                    <label className="form-label fw-semibold">
                      Security Verification
                    </label>

                    <TurnstileWidget
                      onTokenChange={setCaptchaToken}
                      resetKey={captchaResetKey}
                    />

                  </div>

                  {/* SUBMIT BUTTON */}
                  <button
                    type="submit"
                    className="btn btn-lg w-100 text-white fw-semibold"
                    style={{ backgroundColor: "#123b66" }}
                    disabled={loading || !captchaToken}
                  >
                    {loading ? (
                      <>
                        <span
                          className="spinner-border spinner-border-sm me-2"
                          role="status"
                          aria-hidden="true"
                        />

                        Sending Verification Code...
                      </>
                    ) : (
                      <>
                        Request Verification Code
                        <i className="bi bi-arrow-right ms-2" />
                      </>
                    )}
                  </button>

                </form>

                {/* NAVIGATION */}
                <div className="text-center mt-4">

                  <Link
                    href="/plans"
                    className="text-decoration-none small fw-semibold"
                    style={{ color: "#123b66" }}
                  >
                    <i className="bi bi-arrow-left me-1" />
                    Back to Subscription Plans
                  </Link>

                </div>

              </div>
            </div>

            {/* FOOTER */}
            <p className="text-center text-secondary small mt-4">
              © {new Date().getFullYear()} Multisims Membership &
              Certification Management Platform.
            </p>

          </div>
        </div>
      </section>
    </main>
  );
}

/**
 * Applicant Registration Page
 *
 * Suspense is required because RegistrationContent uses
 * useSearchParams() in the Next.js App Router.
 */
export default function ApplicantRegistrationPage() {
  return (
    <Suspense
      fallback={
        <div className="min-vh-100 d-flex justify-content-center align-items-center">
          <div
            className="spinner-border text-primary"
            role="status"
          >
            <span className="visually-hidden">
              Loading registration...
            </span>
          </div>
        </div>
      }
    >
      <RegistrationContent />
    </Suspense>
  );
}
