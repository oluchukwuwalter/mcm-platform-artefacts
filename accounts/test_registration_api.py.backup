import json
import re
from datetime import date
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import (
    User,
    EmailVerificationChallenge,
)

from accounts.verification_services import (
    create_email_verification_challenge,
)

from platform_billing.models import (
    ApplicantPlanSelection,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)

from platform_billing.services.plan_selection import (
    create_applicant_plan_selection,
)


@override_settings(RESEND_API_KEY="re_test_key")
class RegistrationAPITests(APITestCase):

    def setUp(self):

        cache.clear()
        resend_patcher = patch("accounts.email_services.urlopen")
        self.mock_resend = resend_patcher.start()
        self.addCleanup(resend_patcher.stop)
        resend_response = self.mock_resend.return_value.__enter__.return_value
        resend_response.status = 200
        resend_response.read.return_value = b'{"id":"test-email-id"}'

        self.email = "applicant@example.com"
        self.password = "SecurePassword!2026"
        self.captcha_token = "test-captcha-token"

        self.request_otp_url = (
            "/api/v1/accounts/register/request-otp/"
        )

        self.verify_otp_url = (
            "/api/v1/accounts/register/verify-otp/"
        )

        self.complete_url = (
            "/api/v1/accounts/register/complete/"
        )

        # --------------------------------------------------
        # SUBSCRIPTION PLAN FIXTURE
        # --------------------------------------------------

        unique = uuid4().hex[:10].upper()

        self.plan = SubscriptionPlan.objects.create(
            code=f"REG_{unique}",
            name="Registration Test Plan",
            is_active=True,
        )

        self.version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=1,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=10,
            maximum_members=500,
            billing_interval=(
                SubscriptionPlanVersion.BillingInterval.ANNUAL
            ),
            effective_from=date(2026, 1, 1),
        )

        SubscriptionPrice.objects.create(
            plan_version=self.version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("50000.00"),
            effective_from=date(2026, 1, 1),
        )

        self.version.status = (
            SubscriptionPlanVersion.Status.PUBLISHED
        )
        self.version.save()

        self.selection = create_applicant_plan_selection(
            plan_version_id=self.version.id,
            currency="NGN",
        )

        self.selection_reference = str(
            self.selection.reference
        )

    def test_registration_ip_throttle_remains_bounded(self):
        self.assertEqual(
            settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"][
                "registration_otp_request"
            ],
            "20/hour",
        )

    def test_backend_captcha_bypass_defaults_to_false(self):
        self.assertIs(settings.MCM_TEMP_DISABLE_BACKEND_CAPTCHA, False)

    # --------------------------------------------------
    # HELPERS
    # --------------------------------------------------

    def reserve_selection_for_registration(self):

        self.selection.applicant_email = self.email

        self.selection.status = (
            ApplicantPlanSelection.Status.REGISTRATION_PENDING
        )

        self.selection.save(
            update_fields=[
                "applicant_email",
                "status",
            ]
        )

    def registration_payload(self):

        return {
            "email": self.email,
            "selection_reference": self.selection_reference,
            "captcha_token": self.captcha_token,
        }

    def verification_payload(self, otp):

        return {
            "email": self.email,
            "selection_reference": self.selection_reference,
            "otp": otp,
            "captcha_token": self.captcha_token,
        }

    def completion_payload(self):

        return {
            "email": self.email,
            "selection_reference": self.selection_reference,
            "first_name": "Walter",
            "last_name": "Applicant",
            "password": self.password,
            "password_confirm": self.password,
            "captcha_token": self.captcha_token,
        }

    def assert_response_status(self, response, expected_status):
        self.assertEqual(
            response.status_code,
            expected_status,
            msg=f"Unexpected API response: {response.data}",
        )

    def create_verified_challenge(self):

        challenge, otp = create_email_verification_challenge(
            self.email
        )

        challenge.verified_at = timezone.now()

        challenge.save(
            update_fields=["verified_at"]
        )

        return challenge

    # --------------------------------------------------
    # OTP REQUEST TESTS
    # --------------------------------------------------

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_request_otp_successfully(
        self,
        mock_captcha,
    ):

        response = self.client.post(
            self.request_otp_url,
            self.registration_payload(),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["selection_reference"],
            self.selection_reference,
        )

        self.selection.refresh_from_db()

        self.assertEqual(
            self.selection.status,
            ApplicantPlanSelection.Status.REGISTRATION_PENDING,
        )

        self.assertEqual(
            self.selection.applicant_email,
            self.email,
        )

        self.assertTrue(
            EmailVerificationChallenge.objects.filter(
                email=self.email,
                verified_at__isnull=True,
                consumed_at__isnull=True,
            ).exists()
        )

        self.mock_resend.assert_called_once()
        mock_captcha.assert_called_once()

    @patch.dict(
        "rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES",
        {"registration_otp_request": "2/hour"},
    )
    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_shared_request_identity_can_request_for_multiple_emails_but_is_bounded(
        self,
        mock_captcha,
    ):
        for email in ("first@example.com", "second@example.com"):
            selection = create_applicant_plan_selection(
                plan_version_id=self.version.id,
                currency="NGN",
            )
            response = self.client.post(
                self.request_otp_url,
                {
                    "email": email,
                    "selection_reference": str(selection.reference),
                    "captcha_token": self.captcha_token,
                },
                format="json",
            )
            self.assert_response_status(response, status.HTTP_200_OK)
            self.assertTrue(
                EmailVerificationChallenge.objects.filter(email=email).exists()
            )

        self.assertEqual(self.mock_resend.call_count, 2)

        third_selection = create_applicant_plan_selection(
            plan_version_id=self.version.id,
            currency="NGN",
        )
        blocked = self.client.post(
            self.request_otp_url,
            {
                "email": "third@example.com",
                "selection_reference": str(third_selection.reference),
                "captcha_token": self.captcha_token,
            },
            format="json",
        )

        self.assert_response_status(blocked, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertFalse(
            EmailVerificationChallenge.objects.filter(email="third@example.com").exists()
        )
        self.assertEqual(self.mock_resend.call_count, 2)
        self.assertEqual(mock_captcha.call_count, 2)

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_failed_resend_returns_service_unavailable_and_invalidates_challenge(
        self,
        mock_captcha,
    ):
        self.mock_resend.side_effect = OSError("provider secret details")

        response = self.client.post(
            self.request_otp_url,
            self.registration_payload(),
            format="json",
        )

        self.assert_response_status(response, status.HTTP_503_SERVICE_UNAVAILABLE)
        challenge = EmailVerificationChallenge.objects.get(email=self.email)
        self.assertIsNotNone(challenge.consumed_at)
        self.assertNotIn("provider secret details", str(response.data))
        self.assertEqual(self.mock_resend.call_count, 1)
        mock_captcha.assert_called_once()

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_existing_account_does_not_receive_registration_otp(
        self,
        mock_captcha,
    ):

        User.objects.create_user(
            email=self.email,
            password=self.password,
        )

        response = self.client.post(
            self.request_otp_url,
            self.registration_payload(),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_200_OK,
        )

        self.mock_resend.assert_not_called()

        self.assertFalse(
            EmailVerificationChallenge.objects.filter(
                email=self.email,
            ).exists()
        )

    @patch(
        "accounts.views.verify_turnstile_token",
        return_value=False,
    )
    def test_request_otp_rejects_invalid_captcha(
        self,
        mock_captcha,
    ):

        response = self.client.post(
            self.request_otp_url,
            self.registration_payload(),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            EmailVerificationChallenge.objects.filter(
                email=self.email,
            ).exists()
        )
        self.mock_resend.assert_not_called()

    @override_settings(MCM_TEMP_DISABLE_BACKEND_CAPTCHA=False)
    @patch(
        "accounts.views.verify_turnstile_token",
        return_value=False,
    )
    def test_explicit_false_still_enforces_backend_captcha(self, mock_captcha):
        response = self.client.post(
            self.request_otp_url,
            self.registration_payload(),
            format="json",
        )

        self.assert_response_status(response, status.HTTP_400_BAD_REQUEST)
        mock_captcha.assert_called_once_with(self.captcha_token)
        self.mock_resend.assert_not_called()
        self.assertFalse(
            EmailVerificationChallenge.objects.filter(email=self.email).exists()
        )

    @override_settings(MCM_TEMP_DISABLE_BACKEND_CAPTCHA=True)
    @patch("accounts.views.verify_turnstile_token")
    def test_true_bypasses_only_backend_captcha_and_keeps_otp_flow(
        self,
        mock_captcha,
    ):
        with self.assertLogs("accounts.views", level="WARNING") as captured:
            response = self.client.post(
                self.request_otp_url,
                self.registration_payload(),
                format="json",
            )

        self.assert_response_status(response, status.HTTP_200_OK)
        mock_captcha.assert_not_called()
        self.mock_resend.assert_called_once()
        challenge = EmailVerificationChallenge.objects.get(email=self.email)
        self.assertIsNone(challenge.verified_at)
        self.assertIsNone(challenge.consumed_at)

        log_output = " ".join(captured.output)
        self.assertIn("TEMPORARY DIAGNOSTIC", log_output)
        self.assertNotIn(self.captcha_token, log_output)
        self.assertNotIn("re_test_key", log_output)

        request = self.mock_resend.call_args.args[0]
        email_payload = json.loads(request.data.decode("utf-8"))
        otp_match = re.search(r"(?<!\d)(\d{6})(?!\d)", email_payload["text"])
        self.assertIsNotNone(otp_match)
        real_otp = otp_match.group(1)
        wrong_otp = "000000" if real_otp != "000000" else "000001"

        invalid_verification = self.client.post(
            self.verify_otp_url,
            self.verification_payload(wrong_otp),
            format="json",
        )
        self.assert_response_status(
            invalid_verification,
            status.HTTP_400_BAD_REQUEST,
        )
        challenge.refresh_from_db()
        self.assertIsNone(challenge.verified_at)

    @override_settings(MCM_TEMP_DISABLE_BACKEND_CAPTCHA=True)
    @patch("accounts.views.verify_turnstile_token")
    def test_true_does_not_remove_required_captcha_token_field(self, mock_captcha):
        payload = self.registration_payload()
        payload.pop("captcha_token")

        response = self.client.post(
            self.request_otp_url,
            payload,
            format="json",
        )

        self.assert_response_status(response, status.HTTP_400_BAD_REQUEST)
        mock_captcha.assert_not_called()
        self.mock_resend.assert_not_called()

    def test_request_otp_rejects_missing_captcha_token(self):

        payload = self.registration_payload()
        payload.pop("captcha_token")

        response = self.client.post(
            self.request_otp_url,
            payload,
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_400_BAD_REQUEST,
        )

    # --------------------------------------------------
    # OTP VERIFICATION TESTS
    # --------------------------------------------------

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_verify_otp_successfully(
        self,
        mock_captcha,
    ):

        self.reserve_selection_for_registration()

        challenge, otp = create_email_verification_challenge(
            self.email
        )

        response = self.client.post(
            self.verify_otp_url,
            self.verification_payload(otp),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["selection_reference"],
            self.selection_reference,
        )

        challenge.refresh_from_db()

        self.assertIsNotNone(challenge.verified_at)
        self.assertIsNone(challenge.consumed_at)

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_verify_otp_rejects_incorrect_code(
        self,
        mock_captcha,
    ):

        self.reserve_selection_for_registration()

        challenge, otp = create_email_verification_challenge(
            self.email
        )

        incorrect_otp = (
            "000000" if otp != "000000" else "111111"
        )

        response = self.client.post(
            self.verify_otp_url,
            self.verification_payload(incorrect_otp),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_400_BAD_REQUEST,
        )

        challenge.refresh_from_db()

        self.assertEqual(
            challenge.attempts,
            1,
        )

        self.assertIsNone(
            challenge.verified_at
        )

    @patch(
        "accounts.views.verify_turnstile_token",
        return_value=False,
    )
    def test_verify_otp_rejects_invalid_captcha(
        self,
        mock_captcha,
    ):

        self.reserve_selection_for_registration()

        create_email_verification_challenge(
            self.email
        )

        response = self.client.post(
            self.verify_otp_url,
            self.verification_payload("123456"),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_400_BAD_REQUEST,
        )

    # --------------------------------------------------
    # APPLICANT ACCOUNT CREATION TESTS
    # --------------------------------------------------

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_complete_registration_successfully(
        self,
        mock_captcha,
    ):

        self.reserve_selection_for_registration()
        self.create_verified_challenge()

        response = self.client.post(
            self.complete_url,
            self.completion_payload(),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_201_CREATED,
        )

        user = User.objects.get(
            email=self.email,
        )

        self.assertTrue(user.email_verified)
        self.assertTrue(user.is_active)

        self.assertIn(
            "access",
            response.data["tokens"],
        )

        self.assertIn(
            "refresh",
            response.data["tokens"],
        )

        self.assertEqual(
            response.data["user"]["email"],
            self.email,
        )

        self.selection.refresh_from_db()

        self.assertEqual(
            self.selection.applicant,
            user,
        )

        self.assertEqual(
            self.selection.status,
            ApplicantPlanSelection.Status.REGISTERED,
        )

        self.assertIsNotNone(
            self.selection.registered_at,
        )

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_complete_registration_consumes_verified_otp(
        self,
        mock_captcha,
    ):

        self.reserve_selection_for_registration()

        challenge = self.create_verified_challenge()

        response = self.client.post(
            self.complete_url,
            self.completion_payload(),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_201_CREATED,
        )

        challenge.refresh_from_db()

        self.assertIsNotNone(
            challenge.consumed_at,
        )

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_complete_registration_rejects_unverified_email(
        self,
        mock_captcha,
    ):

        self.reserve_selection_for_registration()

        create_email_verification_challenge(
            self.email
        )

        response = self.client.post(
            self.complete_url,
            self.completion_payload(),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            User.objects.filter(
                email=self.email
            ).exists()
        )

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_complete_registration_rejects_password_mismatch(
        self,
        mock_captcha,
    ):

        self.reserve_selection_for_registration()
        self.create_verified_challenge()

        payload = self.completion_payload()
        payload["password_confirm"] = "DifferentPassword!2026"

        response = self.client.post(
            self.complete_url,
            payload,
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            User.objects.filter(
                email=self.email
            ).exists()
        )

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_complete_registration_rejects_existing_account(
        self,
        mock_captcha,
    ):

        self.reserve_selection_for_registration()

        User.objects.create_user(
            email=self.email,
            password=self.password,
        )

        self.create_verified_challenge()

        response = self.client.post(
            self.complete_url,
            self.completion_payload(),
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            User.objects.filter(
                email=self.email
            ).count(),
            1,
        )

    # --------------------------------------------------
    # PLAN SELECTION VALIDATION
    # --------------------------------------------------

    @patch(
        "accounts.views.verify_registration_captcha",
        return_value=None,
    )
    def test_selection_cannot_be_reassigned_to_another_email(
        self,
        mock_captcha,
    ):

        self.reserve_selection_for_registration()

        payload = {
            "email": "another@example.com",
            "selection_reference": self.selection_reference,
            "captcha_token": self.captcha_token,
        }

        response = self.client.post(
            self.request_otp_url,
            payload,
            format="json",
        )

        self.assert_response_status(
            response,
            status.HTTP_400_BAD_REQUEST,
        )

        self.selection.refresh_from_db()

        self.assertEqual(
            self.selection.applicant_email,
            self.email,
        )
