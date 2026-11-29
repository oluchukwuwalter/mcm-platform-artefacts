"use client";

import { useState } from "react";

const socialLinks = [
  { name: "Facebook", icon: "bi-facebook" },
  { name: "Instagram", icon: "bi-instagram" },
  { name: "WhatsApp Channel", icon: "bi-whatsapp" },
  { name: "X", icon: "bi-twitter-x" },
];

export default function ContactSupport() {
  const [showMessage, setShowMessage] = useState(false);
  const [showChat, setShowChat] = useState(false);

  return (
    <section id="contact" className="py-5 bg-white">
      <div className="container py-lg-5">

        {/* SECTION HEADER */}
        <div className="text-center mb-5">
          <div className="mcm-section-label">
            CONTACT & SUPPORT
          </div>

          <h2 className="display-6 fw-bold mt-3">
            We're here to support your organisation
          </h2>

          <p className="text-secondary mx-auto mt-3 mcm-section-description">
            Whether you need product information, registration assistance
            or technical support, our team is ready to help.
          </p>
        </div>

        {/* CONTACT CARDS */}
        <div className="row g-4">

          {/* BUSINESS SUPPORT */}
          <div className="col-lg-4">
            <div className="mcm-contact-card h-100">

              <div className="mcm-contact-icon mb-4">
                <i className="bi bi-building"></i>
              </div>

              <h4 className="fw-bold mb-3">
                Business Support
              </h4>

              <p className="text-secondary lh-lg">
                Have a business enquiry? Send us a quick message about
                your organisation's needs and our team will be happy
                to assist.
              </p>

              <button
                type="button"
                className="btn btn-primary w-100 mt-3"
                onClick={() => setShowMessage(true)}
              >
                <i className="bi bi-chat-square-text me-2"></i>
                Send Us a Quick Message
              </button>

            </div>
          </div>

          {/* LIVE CHAT */}
          <div className="col-lg-4">
            <div className="mcm-contact-card h-100">

              <div className="mcm-contact-icon mb-4">
                <i className="bi bi-headset"></i>
              </div>

              <h4 className="fw-bold mb-3">
                Live Chat
              </h4>

              <p className="text-secondary lh-lg">
                Need assistance? Our customer support team is here
                to help with enquiries, registration assistance and
                platform guidance. 
              </p>

              <button
                type="button"
                className="btn btn-outline-primary w-100 mt-3"
                onClick={() => setShowChat(!showChat)}
              >
                <i className="bi bi-chat-dots me-2"></i>
                Chat With Us
              </button>

              <small className="text-secondary d-block mt-3">
                <i className="bi bi-info-circle me-1"></i>
                Live-agent support coming soon.
              </small>

            </div>
          </div>

          {/* DIRECT CONTACT */}
          <div className="col-lg-4">
            <div className="mcm-contact-card h-100">

              <div className="mcm-contact-icon mb-4">
                <i className="bi bi-telephone"></i>
              </div>

              <h4 className="fw-bold mb-3">
                Contact Our Team
              </h4>

              {/* EMAIL */}
              <div className="mb-4">

                <div className="small text-secondary mb-1">
                  Email Address
                </div>

                <a
                  href="mailto:info@mstn.ng"
                  className="fw-semibold text-decoration-none"
                >
                  info@mstn.ng
                </a>

                <div className="mt-2">
                  <a
                    href="mailto:info@mstn.ng"
                    className="btn btn-outline-primary btn-sm"
                  >
                    <i className="bi bi-envelope me-2"></i>
                    Email Us
                  </a>
                </div>

              </div>

              {/* PHONE */}
              <div>

                <div className="small text-secondary mb-1">
                  Phone Number
                </div>

                <a
                  href="tel:+2349057758109"
                  className="fw-semibold text-decoration-none"
                >
                  +234 905 775 8109
                </a>

                <div className="mt-2">
                  <a
                    href="tel:+2349057758109"
                    className="btn btn-outline-primary btn-sm"
                  >
                    <i className="bi bi-telephone me-2"></i>
                    Call Us
                  </a>
                </div>

              </div>

            </div>
          </div>

        </div>

        {/* SOCIAL MEDIA */}
        <div className="mcm-social-section text-center mt-5 pt-4">

          <h4 className="fw-bold mb-2">
            Connect With MCM
          </h4>

          <p className="text-secondary mb-4">
            Follow our channels for platform updates, announcements
            and useful information.
          </p>

          <div className="d-flex justify-content-center flex-wrap gap-3">

            {socialLinks.map((social) => (
              <span
                key={social.name}
                className="mcm-social-link"
                title={`${social.name} link to be added`}
                aria-label={`${social.name} coming soon`}
              >
                <i className={`bi ${social.icon}`}></i>
                <span>{social.name}</span>
              </span>
            ))}

          </div>

        </div>

      </div>

      {/* BUSINESS ENQUIRY MODAL */}
      {showMessage && (
        <div
          className="mcm-modal-backdrop"
          onClick={() => setShowMessage(false)}
        >
          <div
            className="mcm-contact-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="mcmMessageTitle"
            onClick={(event) => event.stopPropagation()}
          >

            {/* MODAL HEADER */}
            <div className="d-flex justify-content-between align-items-center mb-4">

              <div>
                <h4
                  className="fw-bold mb-1"
                  id="mcmMessageTitle"
                >
                  Send Us a Message
                </h4>

                <p className="text-secondary small mb-0">
                  Tell us how we can assist your organisation.
                </p>
              </div>

              <button
                type="button"
                className="btn-close"
                aria-label="Close"
                onClick={() => setShowMessage(false)}
              />

            </div>

            {/* ENQUIRY FORM */}
            <form onSubmit={(event) => event.preventDefault()}>

              <div className="mb-3">
                <label className="form-label">
                  Full Name
                </label>

                <input
                  className="form-control"
                  type="text"
                  placeholder="Enter your full name"
                  required
                />
              </div>

              <div className="mb-3">
                <label className="form-label">
                  Organisation Name
                </label>

                <input
                  className="form-control"
                  type="text"
                  placeholder="Enter your organisation name"
                />
              </div>

              <div className="row">

                <div className="col-md-6 mb-3">
                  <label className="form-label">
                    Email Address
                  </label>

                  <input
                    className="form-control"
                    type="email"
                    placeholder="name@example.com"
                    required
                  />
                </div>

                <div className="col-md-6 mb-3">
                  <label className="form-label">
                    Phone Number
                  </label>

                  <input
                    className="form-control"
                    type="tel"
                    placeholder="+234..."
                  />
                </div>

              </div>

              <div className="mb-3">
                <label className="form-label">
                  Subject
                </label>

                <select
                  className="form-select"
                  required
                  defaultValue=""
                >
                  <option value="" disabled>
                    Select an enquiry type
                  </option>

                  <option>Business Enquiry</option>
                  <option>Subscription Plans</option>
                  <option>Organisation Registration</option>
                  <option>Technical Support</option>
                  <option>Other</option>
                </select>
              </div>

              <div className="mb-4">
                <label className="form-label">
                  Your Message
                </label>

                <textarea
                  className="form-control"
                  rows={4}
                  required
                  placeholder="How can we help you?"
                />
              </div>

              <button
                type="submit"
                className="btn btn-primary w-100"
              >
                Submit Message
                <i className="bi bi-arrow-right ms-2"></i>
              </button>

              <p className="small text-secondary text-center mt-3 mb-0">
                Message us here.
              </p>

            </form>

          </div>
        </div>
      )}

      {/* LIVE CHAT PANEL */}
      {showChat && (
        <div className="mcm-chat-panel">

          {/* CHAT HEADER */}
          <div className="mcm-chat-header d-flex justify-content-between align-items-center">

            <div>
              <strong className="text-white">
                MCM Customer Support
              </strong>

              <div className="small text-white-50">
                Support channel
              </div>
            </div>

            <button
              type="button"
              className="btn-close btn-close-white"
              aria-label="Close chat"
              onClick={() => setShowChat(false)}
            />

          </div>

          {/* CHAT CONTENT */}
          <div className="p-4">

            <div className="mcm-chat-message">
              Welcome to MCM Platform Support. How can we assist
              you today?
            </div>

            <p className="small text-secondary mt-3 mb-0">
              Live-agent connectivity will be configured during integration.
              In the meantime, please contact us at{" "}
              <a href="mailto:info@mstn.ng">
                info@mstn.ng
              </a>.
            </p>

          </div>

        </div>
      )}

    </section>
  );
}