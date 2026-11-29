import json
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings

from accounts.turnstile_services import (
    verify_turnstile_token,
    TurnstileVerificationError,
)


class TurnstileVerificationTests(SimpleTestCase):

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key")
    @patch("accounts.turnstile_services.urlopen")
    def test_successful_verification(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = json.dumps({
            "success": True,
        }).encode("utf-8")

        mock_urlopen.return_value.__enter__.return_value = response

        result = verify_turnstile_token("valid-test-token")

        self.assertTrue(result)

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key")
    @patch("accounts.turnstile_services.urlopen")
    def test_rejected_token(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = json.dumps({
            "success": False,
            "error-codes": ["invalid-input-response"],
        }).encode("utf-8")

        mock_urlopen.return_value.__enter__.return_value = response

        result = verify_turnstile_token("invalid-test-token")

        self.assertFalse(result)

    def test_missing_token_is_rejected(self):
        self.assertFalse(verify_turnstile_token(""))

    def test_none_token_is_rejected(self):
        self.assertFalse(verify_turnstile_token(None))

    def test_oversized_token_is_rejected(self):
        self.assertFalse(verify_turnstile_token("x" * 2049))

    @override_settings(TURNSTILE_SECRET_KEY="")
    def test_missing_secret_key_raises_error(self):
        with self.assertRaises(TurnstileVerificationError):
            verify_turnstile_token("test-token")

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key")
    @patch("accounts.turnstile_services.urlopen")
    def test_malformed_json_response_raises_error(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = b"invalid-json"

        mock_urlopen.return_value.__enter__.return_value = response

        with self.assertRaises(TurnstileVerificationError):
            verify_turnstile_token("test-token")

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key")
    @patch(
        "accounts.turnstile_services.urlopen",
        side_effect=TimeoutError("Connection timed out"),
    )
    def test_cloudflare_timeout_raises_error(self, mock_urlopen):
        with self.assertRaises(TurnstileVerificationError):
            verify_turnstile_token("test-token")

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key")
    @patch("accounts.turnstile_services.urlopen")
    def test_non_dictionary_response_raises_error(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = json.dumps([
            "unexpected",
        ]).encode("utf-8")

        mock_urlopen.return_value.__enter__.return_value = response

        with self.assertRaises(TurnstileVerificationError):
            verify_turnstile_token("test-token")

    @override_settings(TURNSTILE_SECRET_KEY="test-secret-key")
    @patch("accounts.turnstile_services.urlopen")
    def test_verification_uses_cloudflare_endpoint(self, mock_urlopen):
        response = MagicMock()
        response.read.return_value = b'{"success": true}'

        mock_urlopen.return_value.__enter__.return_value = response

        verify_turnstile_token("test-token")

        args, kwargs = mock_urlopen.call_args

        self.assertIn(
            "challenges.cloudflare.com/turnstile/v0/siteverify",
            args[0].full_url,
        )
        self.assertEqual(kwargs["timeout"], 10)