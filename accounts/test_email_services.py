import json
import re
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from django.contrib.auth.hashers import check_password
from django.test import TestCase, override_settings

from accounts.email_services import (
    _parse_resend_error_response,
    send_password_reset_otp,
    send_registration_otp,
)
from accounts.models import EmailVerificationChallenge


@override_settings(
    RESEND_API_KEY="re_test_key",
    DEFAULT_FROM_EMAIL="MCM Platform <no-reply@mcm.test>",
)
class ResendOTPEmailTests(TestCase):

    def setUp(self):
        self.email = "Applicant@Example.com"
        self.urlopen_patcher = patch("accounts.email_services.urlopen")
        self.mock_urlopen = self.urlopen_patcher.start()
        self.addCleanup(self.urlopen_patcher.stop)
        response = self.mock_urlopen.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b'{"id":"test-email-id"}'

    def sent_payload(self):
        request = self.mock_urlopen.call_args.args[0]
        return json.loads(request.data.decode("utf-8"))

    def test_registration_otp_is_sent_through_resend(self):
        result = send_registration_otp(self.email)
        payload = self.sent_payload()

        self.assertEqual(payload["to"], ["applicant@example.com"])
        self.assertEqual(payload["from"], "MCM Platform <no-reply@mcm.test>")
        self.assertEqual(payload["subject"], "Verify your email address - MCM Platform")
        self.assertIn("expires in 10 minutes", payload["text"].lower())
        self.assertEqual(result["email"], "applicant@example.com")
        self.mock_urlopen.assert_called_once()

    def test_email_contains_one_otp_matching_the_stored_hash(self):
        send_registration_otp(self.email)
        payload = self.sent_payload()
        challenge = EmailVerificationChallenge.objects.get(email="applicant@example.com")
        codes = re.findall(r"(?<!\d)\d{6}(?!\d)", payload["text"])

        self.assertEqual(len(codes), 1)
        self.assertTrue(check_password(codes[0], challenge.code_hash))

    def test_registration_delivery_logs_success_without_sensitive_values(self):
        with self.assertLogs("accounts.email_services", level="INFO") as captured:
            send_registration_otp(self.email)

        self.assertIn("Resend accepted an email request (HTTP 200)", " ".join(captured.output))
        self.assertNotIn(self.email, " ".join(captured.output))
        self.assertNotIn("re_test_key", " ".join(captured.output))
        payload = self.sent_payload()
        codes = re.findall(r"(?<!\d)\d{6}(?!\d)", payload["text"])
        self.assertNotIn(codes[0], " ".join(captured.output))

    def test_delivery_failure_invalidates_challenge_and_logs_safely(self):
        self.mock_urlopen.side_effect = OSError("private provider details")

        with self.assertLogs("accounts.email_services", level="WARNING") as captured:
            with self.assertRaisesRegex(RuntimeError, "Resend email request failed"):
                send_registration_otp(self.email)

        challenge = EmailVerificationChallenge.objects.get(email="applicant@example.com")
        self.assertIsNotNone(challenge.consumed_at)
        self.assertNotIn(self.email, " ".join(captured.output))
        self.assertNotIn("private provider details", " ".join(captured.output))
        self.assertNotIn("re_test_key", " ".join(captured.output))

    def test_resend_error_parser_uses_fixed_diagnostic_for_recognised_code(self):
        response_body = json.dumps({
            "name": "validation_error",
            "statusCode": 403,
            "message": "recipient applicant@example.com OTP 654321",
        }).encode("utf-8")

        error_code, diagnostic = _parse_resend_error_response(response_body)

        self.assertEqual(error_code, "validation_error")
        self.assertEqual(
            diagnostic,
            "Check request fields and verify the sender domain matches the verified domain.",
        )
        self.assertNotIn("applicant@example.com", diagnostic)
        self.assertNotIn("654321", diagnostic)

    def test_root_error_name_takes_precedence_over_error_prose(self):
        response_body = json.dumps({
            "name": "validation_error",
            "statusCode": 403,
            "error": (
                "Not authorized to send to applicant@example.com; "
                "OTP 654321 and message fragment"
            ),
        }).encode("utf-8")

        error_code, diagnostic = _parse_resend_error_response(response_body)

        self.assertEqual(error_code, "validation_error")
        self.assertEqual(
            diagnostic,
            "Check request fields and verify the sender domain matches the verified domain.",
        )
        self.assertNotIn("applicant@example.com", diagnostic)
        self.assertNotIn("654321", diagnostic)
        self.assertNotIn("message fragment", diagnostic)

    def test_unknown_error_code_uses_generic_fallback(self):
        response_body = json.dumps({
            "name": "re_embedded_credential",
            "message": "recipient applicant@example.com OTP 654321",
            "authorization": "Bearer embedded-token",
        }).encode("utf-8")

        error_code, diagnostic = _parse_resend_error_response(response_body)

        self.assertEqual(error_code, "unknown_error")
        self.assertEqual(diagnostic, "Resend returned an unrecognised error response.")
        self.assertNotIn("credential", diagnostic)
        self.assertNotIn("applicant@example.com", diagnostic)
        self.assertNotIn("654321", diagnostic)
        self.assertNotIn("embedded-token", diagnostic)

    def test_error_prose_without_recognised_identifier_uses_generic_fallback(self):
        response_body = json.dumps({
            "statusCode": 403,
            "error": (
                "Not authorized to send to applicant@example.com; "
                "Bearer private-token; OTP 654321"
            ),
        }).encode("utf-8")

        error_code, diagnostic = _parse_resend_error_response(response_body)

        self.assertEqual(error_code, "unknown_error")
        self.assertEqual(diagnostic, "Resend returned an unrecognised error response.")
        self.assertNotIn("applicant@example.com", diagnostic)
        self.assertNotIn("private-token", diagnostic)
        self.assertNotIn("654321", diagnostic)

    def test_known_403_provider_phrases_map_to_fixed_diagnostics(self):
        examples = (
            (
                "The mstn.ng domain is not verified. Contact applicant@example.com.",
                "The configured sender domain is not verified in Resend.",
            ),
            (
                "Not authorized to send emails from notifications@mstn.ng.",
                "The configured sender domain is not authorized for this Resend account.",
            ),
            (
                "You can only send testing emails to your own email address (applicant@example.com).",
                "Resend sandbox sending is restricted to the account owner's email address.",
            ),
        )

        for provider_error, expected_diagnostic in examples:
            with self.subTest(provider_error=provider_error[:30]):
                response_body = json.dumps({
                    "statusCode": 403,
                    "error": provider_error,
                }).encode("utf-8")

                error_code, diagnostic = _parse_resend_error_response(
                    response_body,
                    status_code=403,
                )

                self.assertEqual(error_code, "validation_error")
                self.assertEqual(diagnostic, expected_diagnostic)
                self.assertNotIn("mstn.ng", diagnostic)
                self.assertNotIn("applicant@example.com", diagnostic)

    def test_known_403_phrase_is_not_classified_for_another_status(self):
        response_body = json.dumps({
            "error": "The domain mstn.ng is not verified.",
        }).encode("utf-8")

        error_code, diagnostic = _parse_resend_error_response(
            response_body,
            status_code=400,
        )

        self.assertEqual(error_code, "unknown_error")
        self.assertEqual(diagnostic, "Resend returned an unrecognised error response.")

    def test_malformed_json_uses_generic_fallback_without_logging_response(self):
        malformed_response = (
            b'{"name":"validation_error", "message":"'
            b"re_embedded_secret Bearer private-token applicant@example.com 654321"
        )

        error_code, diagnostic = _parse_resend_error_response(malformed_response)

        self.assertEqual(error_code, "unknown_error")
        self.assertEqual(diagnostic, "Resend returned an unrecognised error response.")
        self.assertNotIn("private-token", diagnostic)
        self.assertNotIn("applicant@example.com", diagnostic)

    def test_unexpected_nested_response_structure_uses_generic_fallback(self):
        response_body = json.dumps({
            "error": {
                "details": {
                    "name": "validation_error",
                    "message": "recipient applicant@example.com",
                },
            },
        }).encode("utf-8")

        error_code, diagnostic = _parse_resend_error_response(response_body)

        self.assertEqual(error_code, "unknown_error")
        self.assertEqual(diagnostic, "Resend returned an unrecognised error response.")
        self.assertNotIn("applicant@example.com", diagnostic)

    def test_http_error_logs_sanitised_provider_details_and_invalidates_challenge(self):
        response_body = json.dumps({
            "name": "validation_error",
            "statusCode": 403,
            "error": (
                "Sender domain is not verified; applicant@example.com; "
                "OTP 654321; partial registration email content"
            ),
            "authorization": "Bearer re_test_key",
            "api_key": "re_test_key",
            "recipient": "applicant@example.com",
            "text": "Your full registration message content",
        }).encode("utf-8")
        http_error = HTTPError(
            "https://api.resend.com/emails",
            403,
            "Forbidden",
            None,
            BytesIO(response_body),
        )
        self.mock_urlopen.side_effect = http_error

        with self.assertLogs("accounts.email_services", level="WARNING") as captured:
            with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
                send_registration_otp(self.email)

        challenge = EmailVerificationChallenge.objects.get(email="applicant@example.com")
        self.assertIsNotNone(challenge.consumed_at)
        log_output = " ".join(captured.output)
        self.assertIn("status=403", log_output)
        self.assertIn("content_type=missing", log_output)
        self.assertIn(f"body_length_bytes={len(response_body)}", log_output)
        self.assertIn("json_parsed=True", log_output)
        for sensitive in (
            self.email.lower(),
            "654321",
            "re_test_key",
            "Bearer ",
            "partial registration email content",
            "Your full registration message content",
            "validation_error",
            "The configured sender domain is not verified in Resend.",
        ):
            self.assertNotIn(sensitive, log_output)

    def test_password_reset_uses_resend_and_creates_password_reset_challenge(self):
        result = send_password_reset_otp(self.email)
        payload = self.sent_payload()
        challenge = EmailVerificationChallenge.objects.get(email="applicant@example.com")

        self.assertEqual(result["email"], "applicant@example.com")
        self.assertEqual(payload["to"], ["applicant@example.com"])
        self.assertEqual(payload["subject"], "Password Reset Code - MCM Platform")
        self.assertEqual(challenge.purpose, EmailVerificationChallenge.Purpose.PASSWORD_RESET)

    @override_settings(RESEND_API_KEY="")
    def test_missing_api_key_does_not_leave_active_challenge(self):
        with self.assertLogs("accounts.email_services", level="ERROR"):
            with self.assertRaisesRegex(RuntimeError, "API key is not configured"):
                send_registration_otp(self.email)

        challenge = EmailVerificationChallenge.objects.get(email="applicant@example.com")
        self.assertIsNotNone(challenge.consumed_at)
        self.mock_urlopen.assert_not_called()
