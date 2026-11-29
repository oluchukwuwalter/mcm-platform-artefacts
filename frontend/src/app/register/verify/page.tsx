"use client";

import { type FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import PublicNavbar from "@/components/public/PublicNavbar";
import { verifyRegistrationOTP } from "@/lib/auth/auth-service";
import TurnstileWidget from "@/components/forms/TurnstileWidget";

export default function VerifyRegistrationPage() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [selectionReference, setSelectionReference] = useState("");
  const [otp, setOtp] = useState("");
  const [captchaToken, setCaptchaToken] = useState("");
  const [captchaResetKey, setCaptchaResetKey] = useState(0);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const storedEmail = sessionStorage.getItem("mcm_registration_email");

    const storedReference = sessionStorage.getItem(
      "mcm_selection_reference"
    );

    if (!storedEmail || !storedReference) {
      router.replace("/plans");
      return;
    }

    setEmail(storedEmail);
    setSelectionReference(storedReference);
  }, [router]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");

    if (!/^\d{6}$/.test(otp)) {
      setError("Enter a valid six-digit verification code.");
      return;
    }

    if (!captchaToken) {
      setError("Please complete the CAPTCHA verification.");
      return;
    }

    setLoading(true);

    try {
      await verifyRegistrationOTP({
        email,
        selection_reference: selectionReference,
        otp,
        captcha_token: captchaToken,
      });

      sessionStorage.setItem("mcm_registration_verified", "true");

      router.push("/register/complete");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to verify your email address."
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

      {/* EMAIL VERIFICATION SECTION */}
      <section className="container py-5">
        <div className="row justify-content-center">
          <div className="col-12 col-md-9 col-lg-6">

            <div className="card border-0 shadow-sm rounded-4">
              <div className="card-body p-4 p-md-5">

                {/* PAGE HEADER */}
                <div className="text-center mb-4">

                  <span className="badge rounded-pill px-3 py-2 mb-3 bg-warning-subtle text-dark">
                    EMAIL VERIFICATION
                  </span>

                  <h1
                    className="h3 fw-bold mb-2"
                    style={{ color: "#123b66" }}
                  >
                    Verify Your Email
                  </h1>

                  <p className="text-secondary">
                    Enter the six-digit verification code sent to:
                  </p>

                  <p className="fw-semibold text-dark">
                    {email || "Loading..."}
                  </p>

                </div>

                {/* REGISTRATION PROGRESS */}
                <div className="d-flex justify-content-center gap-2 mb-4">

                  <span className="badge bg-success rounded-pill">
                    1. Email
                  </span>

                  <span className="badge bg-primary rounded-pill">
                    2. Verify
                  </span>

                  <span className="badge bg-secondary rounded-pill">
                    3. Account
                  </span>

                </div>

                {/* ERROR MESSAGE */}
                {error && (
                  <div className="alert alert-danger" role="alert">
                    {error}
                  </div>
                )}

                {/* VERIFICATION FORM */}
                <form onSubmit={handleSubmit}>

                  {/* OTP INPUT */}
                  <div className="mb-4">

                    <label
                      htmlFor="otp"
                      className="form-label fw-semibold"
                    >
                      Six-Digit Verification Code
                    </label>

                    <input
                      id="otp"
                      type="text"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      className="form-control form-control-lg text-center fw-bold"
                      style={{
                        letterSpacing: "0.5rem",
                        fontSize: "1.5rem",
                      }}
                      placeholder="000000"
                      value={otp}
                      onChange={(event) =>
                        setOtp(
                          event.target.value
                            .replace(/\D/g, "")
                            .slice(0, 6)
                        )
                      }
                      maxLength={6}
                      required
                    />

                    <div className="form-text">
                      Enter the code exactly as received in your email.
                    </div>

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

                  {/* SUBMIT BUTTON */}
                  <button
                    type="submit"
                    className="btn btn-lg w-100 text-white fw-semibold"
                    style={{ backgroundColor: "#123b66" }}
                    disabled={
                      loading ||
                      !captchaToken ||
                      otp.length !== 6 ||
                      !email
                    }
                  >
                    {loading ? (
                      <>
                        <span className="spinner-border spinner-border-sm me-2" />
                        Verifying...
                      </>
                    ) : (
                      <>
                        Verify Email Address
                        <i className="bi bi-arrow-right ms-2"></i>
                      </>
                    )}
                  </button>

                </form>

                {/* BACK TO REGISTRATION */}
                <div className="text-center mt-4">

                  <a
                    href="/register"
                    className="text-decoration-none small fw-semibold"
                    style={{ color: "#123b66" }}
                  >
                    <i className="bi bi-arrow-left me-1"></i>
                    Back to Registration
                  </a>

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