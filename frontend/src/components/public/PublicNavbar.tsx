"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import Link from "next/link";

import {
  getAccessToken,
  clearAuthSession,
} from "@/lib/auth/auth";

import {
  getApplicantProfile,
} from "@/lib/auth/auth-service";

export default function PublicNavbar() {
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);

  useEffect(() => {
    let active = true;

    async function checkAuthentication() {
      if (!getAccessToken()) {
        if (active) {
          setIsAuthenticated(false);
          setCheckingSession(false);
        }
        return;
      }

      try {
        // Verify that the applicant's session is still valid.
        await getApplicantProfile();

        if (active) {
          setIsAuthenticated(true);
        }
      } catch {
        // Remove an invalid or expired authentication session.
        clearAuthSession();

        if (active) {
          setIsAuthenticated(false);
        }
      } finally {
        if (active) {
          setCheckingSession(false);
        }
      }
    }

    checkAuthentication();

    return () => {
      active = false;
    };
  }, []);

  return (
    <nav className="navbar navbar-expand-xl bg-white border-bottom sticky-top mcm-public-navbar">
      <div className="container py-2">

        {/* MCM BRAND */}
        <Link
          href="/"
          className="navbar-brand d-flex align-items-center gap-2"
          aria-label="MCM Platform Home"
        >
          <Image
            src="/assets/images/mcm-logo.png"
            alt="MCM logo"
            width={58}
            height={58}
            priority
            className="mcm-header-logo"
          />

          <div>
            <div className="fw-bold text-dark fs-5">
              MCM Platform
            </div>

            <div className="text-muted small mcm-brand-caption">
              MEMBERSHIP & CERTIFICATION MANAGEMENT
            </div>
          </div>
        </Link>

        {/* MOBILE MENU */}
        <button
          className="navbar-toggler"
          type="button"
          data-bs-toggle="collapse"
          data-bs-target="#mcmNavigation"
          aria-controls="mcmNavigation"
          aria-expanded="false"
          aria-label="Toggle navigation"
        >
          <span className="navbar-toggler-icon"></span>
        </button>

        {/* NAVIGATION LINKS */}
        <div className="collapse navbar-collapse" id="mcmNavigation">

          <ul className="navbar-nav mx-auto align-items-xl-center gap-xl-3">

            <li className="nav-item">
              <Link className="nav-link" href="/">
                Home
              </Link>
            </li>

            <li className="nav-item">
              <Link className="nav-link" href="/#about">
                About
              </Link>
            </li>

            <li className="nav-item">
              <Link className="nav-link" href="/#how-it-works">
                How It Works
              </Link>
            </li>

            <li className="nav-item">
              <Link className="nav-link" href="/#features">
                Features
              </Link>
            </li>

            <li className="nav-item">
              <Link className="nav-link" href="/plans">
                Pricing
              </Link>
            </li>

          </ul>

          {/* ACTION BUTTONS */}
          <div className="d-flex flex-column flex-xl-row align-items-stretch align-items-xl-center gap-2 mt-3 mt-xl-0">

            {/* GET STARTED */}
            <Link
              href="/plans"
              className="btn btn-primary px-4 fw-semibold"
            >
              Get Started
              <i className="bi bi-arrow-right ms-2"></i>
            </Link>

            {/* AUTHENTICATION-AWARE NAVIGATION */}
            {checkingSession ? (
              <button
                type="button"
                className="btn btn-outline-primary px-4"
                disabled
              >
                Checking...
              </button>
            ) : (
              <Link
                href={
                  isAuthenticated
                    ? "/applicant/dashboard"
                    : "/login"
                }
                className="btn btn-outline-primary px-4"
              >
                {isAuthenticated ? "Dashboard" : "Login"}
              </Link>
            )}

          </div>
        </div>
      </div>
    </nav>
  );
}