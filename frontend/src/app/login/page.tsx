
"use client";

import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import PublicNavbar from "@/components/public/PublicNavbar";

import {
  loginApplicant,
  getApplicantProfile,
} from "@/lib/auth/auth-service";

import {
  getAccessToken,
  clearAuthSession,
} from "@/lib/auth/auth";


/* =====================================================
   POST-LOGIN DESTINATION
===================================================== */

function getPostLoginDestination(): string {
  const params = new URLSearchParams(window.location.search);

  const selectionReference = params.get("selection_reference");

  if (selectionReference) {
    return "/applicant/dashboard/subscription/";
  }

  const next = params.get("next");

  // Prevent external redirects.
  if (next && next.startsWith("/") && !next.startsWith("//")) {
    return next;
  }

  return "/applicant/dashboard/";
}


/* =====================================================
   REGISTRATION URL
===================================================== */

function getRegistrationUrl(): string {
  const params = new URLSearchParams(window.location.search);

  const selectionReference = params.get("selection_reference");

  if (selectionReference) {
    return `/register?selection_reference=${encodeURIComponent(
      selectionReference
    )}`;
  }

  return "/register";
}


/* =====================================================
   APPLICANT LOGIN PAGE
===================================================== */

export default function ApplicantLoginPage() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const [loading, setLoading] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);

  const [error, setError] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [registrationUrl, setRegistrationUrl] = useState("/register");


  /* =====================================================
     CHECK EXISTING SESSION AND PRESERVE PLAN REFERENCE
  ===================================================== */

  useEffect(() => {
    let active = true;

    // Preserve the subscription selection when navigating
    // from Login to Applicant Registration.
    setRegistrationUrl(getRegistrationUrl());

    async function checkExistingSession() {
      if (!getAccessToken()) {
        setCheckingSession(false);
        return;
      }

      try {
        await getApplicantProfile();

        if (active) {
          router.replace(getPostLoginDestination());
        }
      } catch {
        clearAuthSession();

        if (active) {
          setCheckingSession(false);
        }
      }
    }

    checkExistingSession();

    return () => {
      active = false;
    };
  }, [router]);


  /* =====================================================
     LOGIN SUBMISSION
  ===================================================== */

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setError("");

    const normalizedEmail = email.trim().toLowerCase();

    if (!normalizedEmail || !password) {
      setError("Please enter your email address and password.");
      return;
    }

    setLoading(true);

    try {
      await loginApplicant({
        email: normalizedEmail,
        password,
      });

      router.replace(getPostLoginDestination());

    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to sign in. Please check your credentials."
      );

    } finally {
      setLoading(false);
    }
  }


  /* =====================================================
     SESSION CHECKING SCREEN
  ===================================================== */

  if (checkingSession) {
    return (
      <div className="min-vh-100 d-flex align-items-center justify-content-center bg-light">

        <div className="text-center">

          <div className="spinner-border text-primary mb-3" />

          <p className="text-muted">
            Checking your MCM account...
          </p>

        </div>

      </div>
    );
  }


  /* =====================================================
     LOGIN PAGE
  ===================================================== */

  return (
    <main
      className="min-vh-100 bg-light"
      style={{ paddingTop: "82px" }}
    >

      {/* SHARED MCM NAVIGATION */}
      <PublicNavbar />


      {/* LOGIN SECTION */}
      <section className="container py-5">

        <div className="row justify-content-center">

          <div className="col-12 col-md-8 col-lg-5">

            <div className="card border-0 shadow-sm rounded-4">

              <div className="card-body p-4 p-md-5">


                {/* PAGE INTRODUCTION */}
                <div className="text-center mb-4">

                  <div
                    className="rounded-circle d-inline-flex align-items-center justify-content-center mb-3"
                    style={{
                      width: "68px",
                      height: "68px",
                      backgroundColor: "#e8f0f8",
                    }}
                  >
                    <i
                      className="bi bi-person-lock text-primary"
                      style={{ fontSize: "30px" }}
                    />
                  </div>


                  <span
                    className="badge rounded-pill px-3 py-2 mb-3"
                    style={{
                      backgroundColor: "#fff0d8",
                      color: "#98651b",
                    }}
                  >
                    APPLICANT WORKSPACE
                  </span>


                  <h1
                    className="h3 fw-bold mb-2"
                    style={{ color: "#123b66" }}
                  >
                    Welcome Back
                  </h1>


                  <p className="text-secondary small">
                    Sign in to manage your organisation application
                    and access your MCM applicant dashboard.
                  </p>

                </div>


                {/* ERROR MESSAGE */}
                {error && (
                  <div
                    className="alert alert-danger"
                    role="alert"
                  >
                    <i className="bi bi-exclamation-circle me-2" />
                    {error}
                  </div>
                )}


                {/* LOGIN FORM */}
                <form onSubmit={handleSubmit}>


                  {/* EMAIL ADDRESS */}
                  <div className="mb-3">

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
                      placeholder="Enter your registered email"
                      value={email}
                      onChange={(event) =>
                        setEmail(event.target.value)
                      }
                      autoComplete="email"
                      required
                      maxLength={254}
                      disabled={loading}
                    />

                  </div>


                  {/* PASSWORD */}
                  <div className="mb-4">

                    <label
                      htmlFor="password"
                      className="form-label fw-semibold"
                    >
                      Password
                    </label>


                    <div className="input-group input-group-lg">

                      <input
                        id="password"
                        name="password"
                        type={showPassword ? "text" : "password"}
                        className="form-control"
                        placeholder="Enter your password"
                        value={password}
                        onChange={(event) =>
                          setPassword(event.target.value)
                        }
                        autoComplete="current-password"
                        required
                        disabled={loading}
                      />


                      <button
                        type="button"
                        className="btn btn-outline-secondary"
                        onClick={() =>
                          setShowPassword((previous) => !previous)
                        }
                        aria-label={
                          showPassword
                            ? "Hide password"
                            : "Show password"
                        }
                      >
                        <i
                          className={`bi ${
                            showPassword
                              ? "bi-eye-slash"
                              : "bi-eye"
                          }`}
                        />
                      </button>

                    </div>

                  </div>

{/* FORGOT PASSWORD LINK */}
<div className="text-end mb-4">
  <Link
    href="/forgot-password"
    className="small fw-semibold text-decoration-none"
    style={{ color: "#123b66" }}
  >
    Forgot Password?
  </Link>
</div>
                  {/* SIGN-IN BUTTON */}
                  <button
                    type="submit"
                    className="btn btn-lg w-100 text-white fw-semibold"
                    style={{ backgroundColor: "#123b66" }}
                    disabled={loading}
                  >

                    {loading ? (
                      <>
                        <span
                          className="spinner-border spinner-border-sm me-2"
                          role="status"
                        />

                        Signing In...
                      </>
                    ) : (
                      <>
                        Sign In
                        <i className="bi bi-arrow-right ms-2" />
                      </>
                    )}

                  </button>

                </form>


                {/* REGISTRATION LINK */}
                <div className="text-center mt-4">

                  <p className="text-secondary small mb-2">
                    Don't have an MCM applicant account?
                  </p>


                  <Link
                    href={registrationUrl}
                    className="fw-semibold text-decoration-none"
                    style={{ color: "#123b66" }}
                  >
                    Create an Account
                  </Link>

                </div>

              </div>

            </div>


            {/* FOOTER */}
            <p className="text-center text-secondary small mt-4">
              © {new Date().getFullYear()} Multisims
              Membership & Certification Management Platform.
            </p>

          </div>

        </div>

      </section>

    </main>
  );
}
