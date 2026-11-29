import Image from "next/image";
import Link from "next/link";
import ContactSupport from "@/components/public/ContactSupport";
import PublicNavbar from "@/components/public/PublicNavbar";

const solutions = [
  {
    icon: "bi-people",
    title: "Membership Management",
    description:
      "Register members, maintain membership records, manage renewals and organise membership activities through a centralised system.",
  },
  {
    icon: "bi-patch-check",
    title: "Certification Management",
    description:
      "Manage certification records, issue certificates and provide structured certificate verification for members and stakeholders.",
  },
  {
    icon: "bi-building",
    title: "Organisation Management",
    description:
      "Give each organisation a dedicated administrative environment with its own organisational records, users and settings.",
  },
  {
    icon: "bi-shield-lock",
    title: "Access Control",
    description:
      "Manage administrative responsibilities, user access and organisational permissions through controlled access management.",
  },
  {
    icon: "bi-folder2-open",
    title: "Document Management",
    description:
      "Organise organisational documents, supporting records and important administrative information in a structured environment.",
  },
  {
    icon: "bi-bar-chart",
    title: "Centralised Oversight",
    description:
      "Support platform-wide administration and organisational oversight through a unified management architecture.",
  },
];

const benefits = [
  {
    number: "01",
    title: "One Central Platform",
    description:
      "Bring membership, certification and organisational administration together instead of relying on disconnected processes.",
  },
  {
    number: "02",
    title: "Dedicated Organisation Portals",
    description:
      "Each onboarded organisation has its own management environment while remaining part of the wider MCM ecosystem.",
  },
  {
    number: "03",
    title: "Structured Administration",
    description:
      "Organise records, responsibilities and administrative activities through a consistent digital environment.",
  },
  {
    number: "04",
    title: "Scalable Architecture",
    description:
      "A unified platform architecture designed to support multiple organisations and their administrative requirements.",
  },
];

const steps = [
  {
    number: "01",
    title: "Choose a Plan",
    description:
      "Explore the available MCM packages and select the plan appropriate for your organisation.",
  },
  {
    number: "02",
    title: "Create Your Account",
    description:
      "Provide your email address, verify it and complete your applicant account registration.",
  },
  {
    number: "03",
    title: "Submit Organisation Details",
    description:
      "Provide the information required to establish your organisation's application.",
  },
  {
    number: "04",
    title: "Organisation Onboarding",
    description:
      "Proceed through the applicable administrative onboarding and subscription requirements.",
  },
];

const faqs = [
  {
    question: "What is the MCM Platform?",
    answer:
      "MCM is the Multisims Membership and Certification Management Platform. It provides a digital environment for membership administration, certification management and organisational operations.",
  },
  {
    question: "Who can use MCM?",
    answer:
      "MCM is designed for professional associations, membership organisations and institutions that need structured membership, certification and organisational administration.",
  },
  {
    question: "Does each organisation receive its own portal?",
    answer:
      "Yes. The platform architecture provides for dedicated organisation-level management environments alongside the central Multisims MCM administrative platform.",
  },
  {
    question: "How do I get started?",
    answer:
      "Visit the plans page, review the available packages, choose a plan and continue through applicant account registration.",
  },
  {
    question: "Does choosing a plan activate my subscription?",
    answer:
      "No. Selecting a plan records your selection. It does not constitute payment, subscription activation or organisation portal provisioning.",
  },
];

export default function Home() {
  return (
    <main className="mcm-homepage">

      {/* =====================================
    SHARED TOP NAVIGATION
===================================== */}

<PublicNavbar />

      {/* =====================================
          HERO SECTION
      ===================================== */}
      <section className="mcm-hero">
        <div className="container">

          <div className="row align-items-center min-vh-75 py-5">

            <div className="col-lg-7 py-5">

              <div className="mcm-eyebrow mb-4">
                <span className="mcm-eyebrow-dot"></span>
                THE DIGITAL FUTURE OF ORGANISATIONAL MANAGEMENT
              </div>

              <h1 className="display-3 fw-bold text-white mb-4">
                Smarter Membership.
                <br />

                <span className="mcm-hero-highlight">
                  Stronger Organisations.
                </span>
              </h1>

              <p className="lead text-white-50 mb-5 mcm-hero-description">
                A unified membership and certification management
                platform designed to help professional associations,
                institutions and membership organisations manage their
                people, records and operations more effectively.
              </p>

              <div className="d-flex flex-wrap gap-3">

                <Link
                  href="/plans"
                  className="btn btn-warning btn-lg px-4 fw-semibold"
                >
                  Get Started
                  <i className="bi bi-arrow-right ms-2"></i>
                </Link>

                <Link
                  href="/register"
                  className="btn btn-outline-light btn-lg px-4"
                >
                  Register Your Organisation
                </Link>

              </div>

              <div className="mt-5 d-flex flex-wrap gap-4 text-white-50 small">

                <span>
                  <i className="bi bi-check-circle me-2"></i>
                  Membership administration
                </span>

                <span>
                  <i className="bi bi-check-circle me-2"></i>
                  Digital certification
                </span>

                <span>
                  <i className="bi bi-check-circle me-2"></i>
                  Dedicated organisation portals
                </span>

              </div>
            </div>


            {/* Illustrative dashboard */}
            <div className="col-lg-5 py-4">

              <div className="mcm-dashboard-preview">

                <div className="d-flex justify-content-between align-items-center mb-4">

                  <div>
                    <div className="fw-bold text-dark">
                      Organisation Overview
                    </div>

                    <div className="text-muted small">
                      Membership administration
                    </div>
                  </div>

                  <span className="badge text-bg-success">
                    MCM Portal
                  </span>

                </div>


                <div className="row g-3 mb-4">

                  <div className="col-6">
                    <div className="mcm-stat-box">

                      <i className="bi bi-people text-primary fs-4"></i>

                      <div className="text-muted small mt-2">
                        Membership Records
                      </div>

                      <div className="fs-3 fw-bold text-dark">—</div>

                      <div className="small text-muted">
                        Centralised records
                      </div>

                    </div>
                  </div>

                  <div className="col-6">
                    <div className="mcm-stat-box">

                      <i className="bi bi-patch-check text-primary fs-4"></i>

                      <div className="text-muted small mt-2">
                        Certifications
                      </div>

                      <div className="fs-3 fw-bold text-dark">—</div>

                      <div className="small text-muted">
                        Certificate records
                      </div>

                    </div>
                  </div>

                </div>


                <div className="mcm-preview-panel mb-3">

                  <div className="fw-semibold text-dark mb-3">
                    Management Modules
                  </div>

                  {[
                    "Membership administration",
                    "Certificate management",
                    "Organisation management",
                    "User access control",
                  ].map((item) => (

                    <div
                      key={item}
                      className="d-flex align-items-center gap-3 py-2 border-bottom"
                    >
                      <span className="mcm-status-indicator"></span>

                      <span className="small text-secondary">
                        {item}
                      </span>
                    </div>

                  ))}

                </div>

                <div className="small text-muted text-center">
                  Professional MCM dashboard at a Glance
                </div>

              </div>
            </div>

          </div>
        </div>
      </section>


      {/* =====================================
          TRUST INDICATORS
      ===================================== */}
      <section className="mcm-trust-strip py-4 bg-white border-bottom">

        <div className="container">

          <div className="row align-items-center text-center g-3">

            <div className="col-md-4">
              <i className="bi bi-diagram-3 text-primary fs-4"></i>

              <div className="fw-semibold mt-2">
                Unified Platform Architecture
              </div>
            </div>

            <div className="col-md-4">
              <i className="bi bi-building-check text-primary fs-4"></i>

              <div className="fw-semibold mt-2">
                Dedicated Organisation Environments
              </div>
            </div>

            <div className="col-md-4">
              <i className="bi bi-shield-check text-primary fs-4"></i>

              <div className="fw-semibold mt-2">
                Structured Administrative Control
              </div>
            </div>

          </div>
        </div>
      </section>


      {/* =====================================
          ABOUT MCM
      ===================================== */}
      <section id="about" className="py-5 bg-white">

        <div className="container py-lg-5">

          <div className="row align-items-center">

            <div className="col-lg-5 mb-4 mb-lg-0">

              <div className="mcm-section-label">
                ABOUT MCM
              </div>

              <h2 className="display-6 fw-bold mt-3 mb-4">
                One platform.
                <br />
                Multiple organisations.
                <br />
                Unified management.
              </h2>

              <p className="text-secondary lh-lg">
                MCM is developed by Multisims Technologies to provide
                organisations with a structured digital environment
                for membership and certification administration.
              </p>

              <Link
                href="#solutions"
                className="btn btn-outline-primary mt-3"
              >
                Explore Our Solutions
                <i className="bi bi-arrow-right ms-2"></i>
              </Link>

            </div>


            <div className="col-lg-6 offset-lg-1">

              <div className="mcm-about-panel">

                <div className="mcm-about-icon mb-4">
                  <i className="bi bi-building-gear"></i>
                </div>

                <h4 className="fw-bold mb-3">
                  A Connected Organisational Ecosystem
                </h4>

                <p className="text-secondary lh-lg">
                  The Multisims Membership and Certification Management
                  Platform provides a centralised environment for
                  membership records, certification management,
                  organisational administration and supporting documents.
                </p>

                <p className="text-secondary lh-lg mb-0">
                  Each organisation operates through its dedicated
                  management environment, while the central MCM platform
                  provides the wider administrative and oversight
                  architecture.
                </p>

              </div>
            </div>

          </div>
        </div>
      </section>


      {/* =====================================
          SOLUTIONS
      ===================================== */}
      <section id="solutions" className="py-5 mcm-solutions-section">

        <div className="container py-lg-5">

          <div className="text-center mb-5">

            <div className="mcm-section-label">
              OUR SOLUTIONS
            </div>

            <h2 className="display-6 fw-bold mt-3">
              Simplifying Organisational Administration
            </h2>

            <p className="text-secondary mt-3 mx-auto mcm-section-description">
              MCM brings essential administrative functions together
              through an integrated digital platform.
            </p>

          </div>


          <div className="row g-4">

            {solutions.map((solution) => (

              <div
                className="col-md-6 col-lg-4"
                key={solution.title}
              >

                <div className="mcm-feature-card h-100">

                  <div className="mcm-solution-icon">
                    <i className={`bi ${solution.icon}`}></i>
                  </div>

                  <h5 className="fw-bold mt-4 mb-3">
                    {solution.title}
                  </h5>

                  <p className="text-secondary lh-lg mb-0">
                    {solution.description}
                  </p>

                </div>
              </div>

            ))}

          </div>
        </div>
      </section>


      {/* =====================================
          FEATURES
      ===================================== */}
      <section id="features" className="py-5 bg-white">

        <div className="container py-lg-5">

          <div className="row align-items-center mb-5">

            <div className="col-lg-6">

              <div className="mcm-section-label">
                PLATFORM FEATURES
              </div>

              <h2 className="display-6 fw-bold mt-3">
                Built Around the Needs of Your Organisation
              </h2>

            </div>

            <div className="col-lg-5 offset-lg-1 mt-3 mt-lg-0">

              <p className="text-secondary lh-lg mb-0">
                A connected environment that supports administrative
                consistency, organisational independence and
                centralised platform oversight.
              </p>

            </div>
          </div>


          <div className="row g-4">

            {benefits.map((benefit) => (

              <div className="col-md-6" key={benefit.number}>

                <div className="mcm-benefit-card h-100">

                  <div className="mcm-benefit-number">
                    {benefit.number}
                  </div>

                  <h5 className="fw-bold mt-3">
                    {benefit.title}
                  </h5>

                  <p className="text-secondary lh-lg mb-0">
                    {benefit.description}
                  </p>

                </div>
              </div>

            ))}

          </div>
        </div>
      </section>


      {/* =====================================
          HOW IT WORKS
      ===================================== */}
      <section id="how-it-works" className="py-5 mcm-solutions-section">

        <div className="container py-lg-5">

          <div className="text-center mb-5">

            <div className="mcm-section-label">
              GETTING STARTED
            </div>

            <h2 className="display-6 fw-bold mt-3">
              Your Organisation's Journey with MCM
            </h2>

            <p className="text-secondary mx-auto mt-3 mcm-section-description">
              A structured process takes applicants from plan selection
              through account registration and organisation onboarding.
            </p>

          </div>


          <div className="row g-4">

            {steps.map((step) => (

              <div className="col-md-6 col-lg-3" key={step.number}>

                <div className="mcm-process-card h-100">

                  <div className="mcm-process-number">
                    {step.number}
                  </div>

                  <h5 className="fw-bold mt-4 mb-3">
                    {step.title}
                  </h5>

                  <p className="text-secondary lh-lg mb-0">
                    {step.description}
                  </p>

                </div>
              </div>

            ))}

          </div>


          <div className="text-center mt-5">

            <Link
              href="/plans"
              className="btn btn-primary btn-lg px-5"
            >
              View Plans and Get Started
              <i className="bi bi-arrow-right ms-2"></i>
            </Link>

          </div>

        </div>
      </section>


      {/* =====================================
          PRICING
      ===================================== */}
      <section id="pricing" className="py-5 bg-white">

        <div className="container py-lg-5">

          <div className="mcm-pricing-panel">

            <div className="row align-items-center">

              <div className="col-lg-8">

                <div className="mcm-section-label">
                  SUBSCRIPTION PACKAGES
                </div>

                <h2 className="display-6 fw-bold mt-3 mb-3">
                  Find the Right Package for Your Organisation
                </h2>

                <p className="text-secondary lh-lg mb-lg-0">
                  Explore the Starter, Professional and Enterprise
                  packages, compare their features and select the
                  appropriate option for your organisation.
                </p>

              </div>

              <div className="col-lg-4 text-lg-end mt-4 mt-lg-0">

                <Link
                  href="/plans"
                  className="btn btn-primary btn-lg px-4"
                >
                  Explore Pricing
                  <i className="bi bi-arrow-right ms-2"></i>
                </Link>

              </div>

            </div>
          </div>
        </div>
      </section>


      {/* =====================================
          RESOURCES AND FAQ
      ===================================== */}
      <section id="resources" className="py-5 mcm-solutions-section">

        <div className="container py-lg-5">

          <div className="text-center mb-5">

            <div className="mcm-section-label">
              RESOURCES & SUPPORT
            </div>

            <h2 className="display-6 fw-bold mt-3">
              Information to Help You Get Started
            </h2>

            <p className="text-secondary mx-auto mt-3 mcm-section-description">
              Find answers to common questions about the MCM platform,
              organisation registration and subscription plans.
            </p>

          </div>


          <div className="row justify-content-center">

            <div className="col-lg-9">

              <div className="accordion mcm-faq" id="mcmFaq">

                {faqs.map((faq, index) => (

                  <div className="accordion-item" key={faq.question}>

                    <h3 className="accordion-header">

                      <button
                        className={`accordion-button fw-semibold ${
                          index !== 0 ? "collapsed" : ""
                        }`}
                        type="button"
                        data-bs-toggle="collapse"
                        data-bs-target={`#mcmFaq${index}`}
                        aria-expanded={index === 0}
                        aria-controls={`mcmFaq${index}`}
                      >
                        {faq.question}
                      </button>

                    </h3>


                    <div
                      id={`mcmFaq${index}`}
                      className={`accordion-collapse collapse ${
                        index === 0 ? "show" : ""
                      }`}
                      data-bs-parent="#mcmFaq"
                    >

                      <div className="accordion-body text-secondary lh-lg">
                        {faq.answer}
                      </div>

                    </div>

                  </div>

                ))}

              </div>
            </div>
          </div>
        </div>
      </section>


      {/* Contact and Support */}
<ContactSupport />

      {/* =====================================
          FINAL CALL TO ACTION
      ===================================== */}
      <section className="mcm-cta-section py-5">

        <div className="container py-5 text-center">

          <div className="mcm-eyebrow justify-content-center mb-3">
            YOUR ORGANISATION. ONE CONNECTED PLATFORM.
          </div>

          <h2 className="display-5 fw-bold text-white mb-3">
            Ready to Experience MCM?
          </h2>

          <p className="text-white-50 mx-auto mb-4 mcm-final-description">
            Take the first step towards more organised membership,
            certification and organisational administration.
          </p>

          <Link
            href="/plans"
            className="btn btn-warning btn-lg px-5 fw-semibold"
          >
            Get Started
            <i className="bi bi-arrow-right ms-2"></i>
          </Link>

        </div>
      </section>


      {/* =====================================
          FOOTER
      ===================================== */}
      <footer className="mcm-footer pt-5 pb-3">

        <div className="container">

          <div className="row g-4 pb-4">

            <div className="col-lg-4">

              <Link
                href="/"
                className="d-inline-flex align-items-center gap-2 mb-3"
              >

                <Image
                  src="/assets/images/mcm-logo.png"
                  alt="MCM Platform"
                  width={64}
                  height={64}
                  className="mcm-footer-logo"
                />

                <span className="text-white fw-bold fs-5">
                  MCM Platform
                </span>

              </Link>

              <p className="text-white-50 lh-lg">
                The Multisims Membership and Certification Management
                Platform, developed by Multisims Technologies.
              </p>

            </div>


            <div className="col-6 col-lg-2 offset-lg-1">

              <h6 className="text-white fw-bold mb-3">
                Platform
              </h6>

              <div className="d-flex flex-column gap-2">

                <Link href="#about" className="mcm-footer-link">
                  About MCM
                </Link>

                <Link href="#solutions" className="mcm-footer-link">
                  Solutions
                </Link>

                <Link href="#features" className="mcm-footer-link">
                  Features
                </Link>

                <Link href="#how-it-works" className="mcm-footer-link">
                  How It Works
                </Link>

              </div>
            </div>


            <div className="col-6 col-lg-2">

              <h6 className="text-white fw-bold mb-3">
                Explore
              </h6>

              <div className="d-flex flex-column gap-2">

                <Link href="/plans" className="mcm-footer-link">
                  Pricing
                </Link>

                <Link href="#resources" className="mcm-footer-link">
                  Resources
                </Link>

                <Link href="#contact" className="mcm-footer-link">
                  Contact
                </Link>

              </div>
            </div>


            <div className="col-6 col-lg-3">

              <h6 className="text-white fw-bold mb-3">
                Account
              </h6>

              <div className="d-flex flex-column gap-2">

                <Link href="/plans" className="mcm-footer-link">
                  Register Your Organisation
                </Link>

                <Link href="/login" className="mcm-footer-link">
                  Login
                </Link>

                <Link href="/plans" className="mcm-footer-link">
                  Get Started
                </Link>

              </div>
            </div>

          </div>


          <hr className="border-secondary my-4" />


          <div className="d-flex flex-column flex-md-row justify-content-between gap-2">

            <p className="text-white-50 small mb-0">
              © {new Date().getFullYear()} Multisims Technologies.
              All rights reserved.
            </p>

            <p className="text-white-50 small mb-0">
              MCM – Membership and Certification Management Platform
            </p>

          </div>

        </div>
      </footer>

    </main>
  );
}