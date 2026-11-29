from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import (
    EmailVerificationChallenge,
    EmailOTPRequestLimit,
)

from accounts.verification_services import (
    OTP_MAX_ATTEMPTS,
    create_email_verification_challenge,
    generate_otp,
    verify_email_otp,
)


class OTPGenerationTests(TestCase):

    def test_generate_otp_returns_six_digits(self):
        otp = generate_otp()

        self.assertEqual(len(otp), 6)
        self.assertTrue(otp.isdigit())


class EmailVerificationChallengeTests(TestCase):

    def setUp(self):
        self.email = "Applicant@Example.com"
        self.normalised_email = self.email.strip().lower()

    def test_create_challenge_normalises_email(self):
        challenge, otp = create_email_verification_challenge(
            self.email
        )

        self.assertEqual(
            challenge.email,
            self.normalised_email,
        )
        self.assertEqual(len(otp), 6)
        self.assertNotEqual(challenge.code_hash, otp)

    def test_request_limits_are_independent_for_different_emails(self):
        create_email_verification_challenge("first@example.com")
        create_email_verification_challenge("second@example.com")

        self.assertEqual(
            EmailOTPRequestLimit.objects.get(email="first@example.com").request_count,
            1,
        )
        self.assertEqual(
            EmailOTPRequestLimit.objects.get(email="second@example.com").request_count,
            1,
        )

    def test_challenge_expires_after_ten_minutes(self):
        challenge, otp = create_email_verification_challenge(
            self.email
        )

        expected_expiry = (
            challenge.created_at + timedelta(minutes=10)
        )

        self.assertAlmostEqual(
            challenge.expires_at.timestamp(),
            expected_expiry.timestamp(),
            delta=2,
        )

    def test_resend_is_restricted_within_sixty_seconds(self):
        create_email_verification_challenge(self.email)

        with self.assertRaises(ValidationError):
            create_email_verification_challenge(self.email)

    def test_new_challenge_invalidates_previous_challenge(self):
        first_challenge, first_otp = (
            create_email_verification_challenge(self.email)
        )

        rate_limit = EmailOTPRequestLimit.objects.get(
            email=self.normalised_email
        )

        EmailOTPRequestLimit.objects.filter(
            email=self.normalised_email
        ).update(
            last_requested_at=(
                timezone.now() - timedelta(seconds=61)
            )
        )

        rate_limit.refresh_from_db()

        self.assertLess(
            rate_limit.last_requested_at,
            timezone.now() - timedelta(seconds=60),
        )

        second_challenge, second_otp = (
            create_email_verification_challenge(self.email)
        )

        first_challenge.refresh_from_db()

        self.assertIsNotNone(first_challenge.consumed_at)
        self.assertIsNone(second_challenge.consumed_at)

    def test_maximum_three_otp_requests_per_hour(self):
        # First request.
        create_email_verification_challenge(self.email)

        # Second request after the cooldown.
        EmailOTPRequestLimit.objects.filter(
            email=self.normalised_email
        ).update(
            last_requested_at=(
                timezone.now() - timedelta(seconds=61)
            )
        )

        create_email_verification_challenge(self.email)

        # Third request after the cooldown.
        EmailOTPRequestLimit.objects.filter(
            email=self.normalised_email
        ).update(
            last_requested_at=(
                timezone.now() - timedelta(seconds=61)
            )
        )

        create_email_verification_challenge(self.email)

        # Fourth request must be rejected.
        EmailOTPRequestLimit.objects.filter(
            email=self.normalised_email
        ).update(
            last_requested_at=(
                timezone.now() - timedelta(seconds=61)
            )
        )

        with self.assertRaises(ValidationError):
            create_email_verification_challenge(self.email)

        self.assertEqual(
            EmailVerificationChallenge.objects.filter(
                email=self.normalised_email
            ).count(),
            3,
        )

    def test_hourly_request_limit_resets_after_one_hour(self):
        # Exhaust the three-request allowance.
        for request_number in range(3):

            if request_number > 0:
                EmailOTPRequestLimit.objects.filter(
                    email=self.normalised_email
                ).update(
                    last_requested_at=(
                        timezone.now() - timedelta(seconds=61)
                    )
                )

            create_email_verification_challenge(self.email)

        # Expire the hourly window and resend cooldown.
        EmailOTPRequestLimit.objects.filter(
            email=self.normalised_email
        ).update(
            window_started_at=(
                timezone.now() - timedelta(hours=1, seconds=1)
            ),
            last_requested_at=(
                timezone.now() - timedelta(seconds=61)
            ),
        )

        # A new request should now be accepted.
        challenge, otp = create_email_verification_challenge(
            self.email
        )

        self.assertEqual(
            challenge.email,
            self.normalised_email,
        )
        self.assertEqual(len(otp), 6)

        rate_limit = EmailOTPRequestLimit.objects.get(
            email=self.normalised_email
        )

        self.assertEqual(rate_limit.request_count, 1)

    def test_rejected_request_does_not_create_another_challenge(self):
        create_email_verification_challenge(self.email)

        initial_count = EmailVerificationChallenge.objects.filter(
            email=self.normalised_email
        ).count()

        with self.assertRaises(ValidationError):
            create_email_verification_challenge(self.email)

        final_count = EmailVerificationChallenge.objects.filter(
            email=self.normalised_email
        ).count()

        self.assertEqual(initial_count, final_count)


class OTPVerificationTests(TestCase):

    def setUp(self):
        self.email = "applicant@example.com"

        self.challenge, self.otp = (
            create_email_verification_challenge(self.email)
        )

        self.wrong_otp = (
            "000000" if self.otp != "000000" else "000001"
        )

    def test_correct_otp_is_accepted(self):
        challenge = verify_email_otp(
            email=self.email,
            otp=self.otp,
        )

        self.assertIsNotNone(challenge.verified_at)
        self.assertIsNone(challenge.consumed_at)

    def test_incorrect_otp_increments_attempt_counter(self):
        with self.assertRaises(ValidationError):
            verify_email_otp(
                email=self.email,
                otp=self.wrong_otp,
            )

        self.challenge.refresh_from_db()

        self.assertEqual(self.challenge.attempts, 1)

    def test_fifth_incorrect_attempt_consumes_challenge(self):
        for attempt in range(OTP_MAX_ATTEMPTS):
            with self.assertRaises(ValidationError):
                verify_email_otp(
                    email=self.email,
                    otp=self.wrong_otp,
                )

        self.challenge.refresh_from_db()

        self.assertEqual(
            self.challenge.attempts,
            OTP_MAX_ATTEMPTS,
        )

        self.assertIsNotNone(self.challenge.consumed_at)

    def test_expired_otp_is_rejected_and_consumed(self):
        EmailVerificationChallenge.objects.filter(
            pk=self.challenge.pk
        ).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )

        with self.assertRaises(ValidationError):
            verify_email_otp(
                email=self.email,
                otp=self.otp,
            )

        self.challenge.refresh_from_db()

        self.assertIsNotNone(self.challenge.consumed_at)

    def test_verified_otp_cannot_be_reused(self):
        verify_email_otp(
            email=self.email,
            otp=self.otp,
        )

        with self.assertRaises(ValidationError):
            verify_email_otp(
                email=self.email,
                otp=self.otp,
            )

    def test_verification_is_case_insensitive_for_email(self):
        challenge = verify_email_otp(
            email="APPLICANT@EXAMPLE.COM",
            otp=self.otp,
        )

        self.assertIsNotNone(challenge.verified_at)
