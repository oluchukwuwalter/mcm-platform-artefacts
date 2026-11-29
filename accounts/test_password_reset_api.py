
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from datetime import timedelta

from rest_framework.test import APITestCase

from accounts.models import (
    User,
    EmailVerificationChallenge,
)

from accounts.verification_services import (
    create_email_verification_challenge,
    verify_email_otp,
)


class PasswordResetAPITests(APITestCase):

    def setUp(self):
        cache.clear()

        self.email = "applicant@example.com"
        self.old_password = "OldSecurePassword!2026"
        self.new_password = "NewSecurePassword!2026"

        self.user = User.objects.create_user(
            email=self.email,
            password=self.old_password,
        )

        self.user.email_verified = True
        self.user.is_active = True
        self.user.save(
            update_fields=["email_verified", "is_active"]
        )

        self.request_url = (
            "/api/v1/accounts/password-reset/request-otp/"
        )

        self.verify_url = (
            "/api/v1/accounts/password-reset/verify-otp/"
        )

        self.complete_url = (
            "/api/v1/accounts/password-reset/complete/"
        )

    def create_reset_challenge(self):
        challenge, otp = create_email_verification_challenge(
            self.email,
            purpose=EmailVerificationChallenge.Purpose.PASSWORD_RESET,
        )
        return challenge, otp

    def verify_reset_challenge(self, otp):
        return verify_email_otp(
            email=self.email,
            otp=otp,
            purpose=EmailVerificationChallenge.Purpose.PASSWORD_RESET,
        )

    def completion_payload(self):
        return {
            "email": self.email,
            "password": self.new_password,
            "password_confirm": self.new_password,
        }

    def test_request_password_reset_returns_generic_response(self):
        response = self.client.post(
            self.request_url,
            {"email": self.email},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn("detail", response.data)

        self.assertTrue(
            EmailVerificationChallenge.objects.filter(
                email=self.email,
                purpose=EmailVerificationChallenge.Purpose.PASSWORD_RESET,
            ).exists()
        )

    def test_unknown_email_receives_generic_response(self):
        response = self.client.post(
            self.request_url,
            {"email": "unknown@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            EmailVerificationChallenge.objects.filter(
                email="unknown@example.com",
                purpose=EmailVerificationChallenge.Purpose.PASSWORD_RESET,
            ).exists()
        )

    def test_password_reset_otp_verification_successfully(self):
        challenge, otp = self.create_reset_challenge()

        response = self.client.post(
            self.verify_url,
            {
                "email": self.email,
                "otp": otp,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        challenge.refresh_from_db()

        self.assertIsNotNone(challenge.verified_at)
        self.assertIsNone(challenge.consumed_at)

    def test_incorrect_password_reset_otp_is_rejected(self):
        challenge, otp = self.create_reset_challenge()

        wrong_otp = "000000" if otp != "000000" else "111111"

        response = self.client.post(
            self.verify_url,
            {
                "email": self.email,
                "otp": wrong_otp,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        challenge.refresh_from_db()

        self.assertEqual(challenge.attempts, 1)

    def test_password_reset_completes_successfully(self):
        challenge, otp = self.create_reset_challenge()

        self.verify_reset_challenge(otp)

        response = self.client.post(
            self.complete_url,
            self.completion_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(self.new_password)
        )

        challenge.refresh_from_db()

        self.assertIsNotNone(challenge.consumed_at)

    def test_password_reset_rejects_unverified_challenge(self):
        self.create_reset_challenge()

        response = self.client.post(
            self.complete_url,
            self.completion_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(self.old_password)
        )

    def test_password_reset_rejects_expired_challenge(self):
        challenge, otp = self.create_reset_challenge()

        self.verify_reset_challenge(otp)

        EmailVerificationChallenge.objects.filter(
            pk=challenge.pk
        ).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )

        response = self.client.post(
            self.complete_url,
            self.completion_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password(self.old_password)
        )

    def test_password_reset_challenge_cannot_be_reused(self):
        challenge, otp = self.create_reset_challenge()

        self.verify_reset_challenge(otp)

        first_response = self.client.post(
            self.complete_url,
            self.completion_payload(),
            format="json",
        )

        self.assertEqual(first_response.status_code, 200)

        second_response = self.client.post(
            self.complete_url,
            self.completion_payload(),
            format="json",
        )

        self.assertEqual(second_response.status_code, 400)
