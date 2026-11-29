"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

import { requestPasswordResetOTP } from "@/lib/auth/auth-service";
import PublicNavbar from "@/components/public/PublicNavbar";

export default function ForgotPasswordPage() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");

    const normalizedEmail = email.trim().toLowerCase();

    if (!normalizedEmail) {
      setError("Please enter your email address.");
      return;
    }

    setLoading(true);

    try {
      await requestPasswordResetOTP({
        email: normalizedEmail,
      });

      sessionStorage.setItem(
        "mcm_password_reset_email",
        normalizedEmail
      );

      router.push("/reset-password");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to process your request. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main
      className="min-vh-100 bg-light"
      style={{ paddingTop: "82px" }}
    >
      <PublicNavbar />

      <section className="container py-5">
        <div className="row justify-content-center">
          <div className="col-12 col-md-9 col-lg-6">
            <div className="card border-0 shadow-sm rounded-4">
              <div className="card-body p-4 p-md-5">

                <div className="text-center mb-4">
                  <span
                    className="badge rounded-pill px-3 py-2 mb-3"
                    style={{
                      backgroundColor: "#fff0d8",
                      color: "#98651b",
                    }}
                  >
                    ACCOUNT RECOVERY
                  </span>

                  <h1
                    className="h3 fw-bold mb-2"
                    style={{ color: "#123b66" }}
                  >
                    Forgot Your Password?
                  </h1>

                  <p className="text-secondary small">
                    Enter the email address associated with your
                    account. If eligible, we will send you a
                    password-reset verification code.
                  </p>
                </div>

                {error && (
                  <div className="alert alert-danger" role="alert">
                    {error}
                  </div>
                )}

                <form onSubmit={handleSubmit}>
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
                      placeholder="Enter your registered email"
                      value={email}
                      onChange={(event) =>
                        setEmail(event.target.value)
                      }
                      autoComplete="email"
                      maxLength={254}
                      required
                      disabled={loading}
                    />
                  </div>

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
                          aria-hidden="true"
                        />
                        Processing Request...
                      </>
                    ) : (
                      "Request Password Reset Code"
                    )}
                  </button>
                </form>

                <div className="text-center mt-4">
                  <Link
                    href="/login"
                    className="text-decoration-none small fw-semibold"
                    style={{ color: "#123b66" }}
                  >
                    Back to Login
                  </Link>
                </div>

              </div>
            </div>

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