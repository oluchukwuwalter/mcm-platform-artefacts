from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User, EmailVerificationChallenge
from accounts.verification_services import create_email_verification_challenge
from accounts.authentication_services import complete_applicant_registration

from platform_billing.models import (
    ApplicantPlanSelection,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)

from platform_billing.services.plan_selection import (
    create_applicant_plan_selection,
)


class CompleteApplicantRegistrationTests(TestCase):

    def setUp(self):
        self.email = "applicant@example.com"
        self.first_name = "Walter"
        self.last_name = "Applicant"
        self.password = "SecurePassword!2026"

        # --------------------------------------------------
        # SUBSCRIPTION PLAN FIXTURE
        # --------------------------------------------------

        unique = uuid4().hex[:10].upper()

        self.plan = SubscriptionPlan.objects.create(
            code=f"AUTH_{unique}",
            name="Authentication Test Plan",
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

        self.version.status = SubscriptionPlanVersion.Status.PUBLISHED
        self.version.save()

        # --------------------------------------------------
        # APPLICANT PLAN SELECTION
        # --------------------------------------------------

        self.selection = create_applicant_plan_selection(
            plan_version_id=self.version.id,
            currency="NGN",
        )

        self.selection_reference = self.selection.reference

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

        # --------------------------------------------------
        # VERIFIED EMAIL CHALLENGE
        # --------------------------------------------------

        self.challenge, self.otp = create_email_verification_challenge(
            self.email
        )

        self.challenge.verified_at = timezone.now()
        self.challenge.save(update_fields=["verified_at"])

    # --------------------------------------------------
    # REGISTRATION HELPER
    # --------------------------------------------------

    def register(self, selection_reference=None):

        if selection_reference is None:
            selection_reference = self.selection_reference

        return complete_applicant_registration(
            email=self.email,
            first_name=self.first_name,
            last_name=self.last_name,
            password=self.password,
            selection_reference=selection_reference,
        )

    # --------------------------------------------------
    # REGISTRATION TESTS
    # --------------------------------------------------

    def test_registration_creates_applicant_account(self):

        result = self.register()

        user = result["user"]

        self.assertIsInstance(user, User)
        self.assertEqual(user.email, self.email)
        self.assertEqual(user.first_name, self.first_name)
        self.assertEqual(user.last_name, self.last_name)
        self.assertTrue(user.email_verified)
        self.assertTrue(user.is_active)
        self.assertTrue(user.check_password(self.password))

        self.selection.refresh_from_db()

        self.assertEqual(user, self.selection.applicant)
        self.assertEqual(
            self.selection.status,
            ApplicantPlanSelection.Status.REGISTERED,
        )

    def test_registration_returns_jwt_tokens(self):

        result = self.register()

        self.assertTrue(result["access"])
        self.assertTrue(result["refresh"])

    def test_registration_consumes_verified_otp(self):

        self.register()

        self.challenge.refresh_from_db()

        self.assertIsNotNone(self.challenge.consumed_at)

    def test_registration_rejects_reused_otp(self):

        self.register()

        # Create a second pending selection for the same applicant.
        second_selection = create_applicant_plan_selection(
            plan_version_id=self.version.id,
            currency="NGN",
        )

        second_selection.applicant_email = self.email
        second_selection.status = (
            ApplicantPlanSelection.Status.REGISTRATION_PENDING
        )

        second_selection.save(
            update_fields=[
                "applicant_email",
                "status",
            ]
        )

        # The original OTP has already been consumed.
        with self.assertRaises(ValidationError):
            self.register(
                selection_reference=second_selection.reference
            )

        self.assertEqual(
            User.objects.filter(email=self.email).count(),
            1,
        )

    def test_registration_rejects_unverified_email(self):

        self.challenge.verified_at = None
        self.challenge.save(update_fields=["verified_at"])

        with self.assertRaises(ValidationError):
            self.register()

        self.assertFalse(
            User.objects.filter(email=self.email).exists()
        )

    def test_registration_rejects_expired_verification(self):

        self.challenge.expires_at = (
            timezone.now() - timedelta(minutes=1)
        )

        self.challenge.save(update_fields=["expires_at"])

        with self.assertRaises(ValidationError):
            self.register()

        self.assertFalse(
            User.objects.filter(email=self.email).exists()
        )

    def test_registration_rejects_existing_account(self):

        User.objects.create_user(
            email=self.email,
            password=self.password,
        )

        with self.assertRaises(ValidationError):
            self.register()

        self.assertEqual(
            User.objects.filter(email=self.email).count(),
            1,
        )

    def test_registration_normalises_email(self):

        result = complete_applicant_registration(
            email="  APPLICANT@EXAMPLE.COM  ",
            first_name=self.first_name,
            last_name=self.last_name,
            password=self.password,
            selection_reference=self.selection_reference,
        )

        self.assertEqual(
            result["user"].email,
            self.email,
        )