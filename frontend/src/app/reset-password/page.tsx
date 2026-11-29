"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";

import {
  verifyPasswordResetOTP,
  completePasswordReset,
} from "@/lib/auth/auth-service";

import PublicNavbar from "@/components/public/PublicNavbar";

export default function ResetPasswordPage() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [password, setPassword] = useState("");
  const [passwordConfirm, setPasswordConfirm] = useState("");

  const [verified, setVerified] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    const storedEmail = sessionStorage.getItem(
      "mcm_password_reset_email"
    );

    if (!storedEmail) {
      router.replace("/forgot-password");
      return;
    }

    setEmail(storedEmail);
  }, [router]);

  async function handleVerifyOTP(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (!/^\d{6}$/.test(otp)) {
      setError("Enter a valid six-digit verification code.");
      return;
    }

    setLoading(true);

    try {
      await verifyPasswordResetOTP({
        email,
        otp,
      });

      setVerified(true);
      setSuccess("Verification successful. You can now set a new password.");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to verify your code. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleResetPassword(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (password.length < 8) {
      setError("Your password must contain at least 8 characters.");
      return;
    }

    if (password !== passwordConfirm) {
      setError("The passwords do not match.");
      return;
    }

    setLoading(true);

    try {
      const response = await completePasswordReset({
        email,
        password,
        password_confirm: passwordConfirm,
      });

      setSuccess(
        response.detail || "Your password has been reset successfully."
      );

      sessionStorage.removeItem("mcm_password_reset_email");

      setTimeout(() => {
        router.push("/login");
      }, 1800);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to reset your password. Please try again."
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
                    Reset Your Password
                  </h1>

                  <p className="text-secondary small">
                    Verify your email address and create a new
                    password for your MCM account.
                  </p>
                </div>

                <div className="alert alert-light border small">
                  <strong>Email address:</strong>
                  <br />
                  {email || "Loading email address..."}
                </div>

                {error && (
                  <div className="alert alert-danger" role="alert">
                    {error}
                  </div>
                )}

                {success && (
                  <div className="alert alert-success" role="status">
                    {success}
                  </div>
                )}

                {!verified ? (
                  <form onSubmit={handleVerifyOTP}>
                    <div className="mb-4">
                      <label
                        htmlFor="otp"
                        className="form-label fw-semibold"
                      >
                        Six-Digit Verification Code
                      </label>

                      <input
                        id="otp"
                        name="otp"
                        type="text"
                        inputMode="numeric"
                        pattern="[0-9]{6}"
                        maxLength={6}
                        className="form-control form-control-lg text-center"
                        placeholder="000000"
                        value={otp}
                        onChange={(event) =>
                          setOtp(
                            event.target.value.replace(/\D/g, "").slice(0, 6)
                          )
                        }
                        autoComplete="one-time-code"
                        required
                        disabled={loading}
                      />

                      <div className="form-text">
                        Enter the verification code sent to your email.
                      </div>
                    </div>

                    <button
                      type="submit"
                      className="btn btn-lg w-100 text-white fw-semibold"
                      style={{ backgroundColor: "#123b66" }}
                      disabled={loading || otp.length !== 6 || !email}
                    >
                      {loading ? "Verifying..." : "Verify Code"}
                    </button>
                  </form>
                ) : (
                  <form onSubmit={handleResetPassword}>
                    <div className="mb-3">
                      <label
                        htmlFor="password"
                        className="form-label fw-semibold"
                      >
                        New Password
                      </label>

                      <input
                        id="password"
                        name="password"
                        type="password"
                        className="form-control form-control-lg"
                        placeholder="Enter new password"
                        value={password}
                        onChange={(event) =>
                          setPassword(event.target.value)
                        }
                        autoComplete="new-password"
                        minLength={8}
                        required
                        disabled={loading}
                      />
                    </div>

                    <div className="mb-4">
                      <label
                        htmlFor="passwordConfirm"
                        className="form-label fw-semibold"
                      >
                        Confirm New Password
                      </label>

                      <input
                        id="passwordConfirm"
                        name="password_confirm"
                        type="password"
                        className="form-control form-control-lg"
                        placeholder="Confirm new password"
                        value={passwordConfirm}
                        onChange={(event) =>
                          setPasswordConfirm(event.target.value)
                        }
                        autoComplete="new-password"
                        minLength={8}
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
                      {loading ? "Updating Password..." : "Reset Password"}
                    </button>
                  </form>
                )}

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