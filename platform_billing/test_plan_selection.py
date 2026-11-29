from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from platform_billing.models import (
    ApplicantPlanSelection,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)
from platform_billing.services.plan_selection import (
    create_applicant_plan_selection,
)


class ApplicantPlanSelectionTests(TestCase):

    def setUp(self):
        unique = uuid4().hex[:10].upper()

        self.plan = SubscriptionPlan.objects.create(
            code=f"SELECT_{unique}",
            name="Selection Test Plan",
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

        self.price = SubscriptionPrice.objects.create(
            plan_version=self.version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("50000.00"),
            effective_from=date(2026, 1, 1),
        )

        self.version.status = SubscriptionPlanVersion.Status.PUBLISHED
        self.version.save()

    def test_creates_valid_plan_selection(self):
        selection = create_applicant_plan_selection(
            plan_version_id=self.version.id,
            currency="NGN",
        )

        self.assertIsInstance(selection, ApplicantPlanSelection)
        self.assertEqual(selection.plan_version, self.version)
        self.assertEqual(selection.subscription_price, self.price)
        self.assertEqual(selection.currency, "NGN")
        self.assertEqual(selection.status, "SELECTED")
        self.assertIsNotNone(selection.reference)

    def test_generates_unique_selection_reference(self):
        first = create_applicant_plan_selection(
            plan_version_id=self.version.id,
            currency="NGN",
        )

        second = create_applicant_plan_selection(
            plan_version_id=self.version.id,
            currency="NGN",
        )

        self.assertNotEqual(first.reference, second.reference)

    def test_selection_expires_after_24_hours(self):
        before = timezone.now()

        selection = create_applicant_plan_selection(
            plan_version_id=self.version.id,
            currency="NGN",
        )

        after = timezone.now()

        self.assertGreaterEqual(
            selection.expires_at,
            before + timedelta(hours=24),
        )
        self.assertLessEqual(
            selection.expires_at,
            after + timedelta(hours=24),
        )

    def test_normalises_currency(self):
        selection = create_applicant_plan_selection(
            plan_version_id=self.version.id,
            currency="ngn",
        )

        self.assertEqual(selection.currency, "NGN")

    def test_rejects_invalid_currency(self):
        for currency in ["", "NG", "NGNA", "12A", None, 123]:
            with self.subTest(currency=currency):
                with self.assertRaises(ValidationError):
                    create_applicant_plan_selection(
                        plan_version_id=self.version.id,
                        currency=currency,
                    )

    def test_rejects_unpublished_plan_version(self):
        draft_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=2,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=10,
            maximum_members=500,
            billing_interval=(
                SubscriptionPlanVersion.BillingInterval.ANNUAL
            ),
            effective_from=date(2027, 1, 1),
        )

        with self.assertRaises(ValidationError):
            create_applicant_plan_selection(
                plan_version_id=draft_version.id,
                currency="NGN",
            )

    def test_rejects_inactive_plan(self):
        self.plan.is_active = False
        self.plan.save()

        with self.assertRaises(ValidationError):
            create_applicant_plan_selection(
                plan_version_id=self.version.id,
                currency="NGN",
            )

    def test_rejects_nonexistent_plan_version(self):
        with self.assertRaises(ValidationError):
            create_applicant_plan_selection(
                plan_version_id=uuid4(),
                currency="NGN",
            )

    def test_rejects_unavailable_currency(self):
        with self.assertRaises(ValidationError):
            create_applicant_plan_selection(
                plan_version_id=self.version.id,
                currency="GBP",
            )

    def test_rejects_expired_plan_version(self):
        self.version.effective_to = timezone.localdate()
        self.version.save()

        with self.assertRaises(ValidationError):
            create_applicant_plan_selection(
                plan_version_id=self.version.id,
                currency="NGN",
            )

    def test_rejects_expired_price(self):
        self.price.effective_to = timezone.localdate()
        self.price.save()

        with self.assertRaises(ValidationError):
            create_applicant_plan_selection(
                plan_version_id=self.version.id,
                currency="NGN",
            )

    def test_does_not_create_selection_when_validation_fails(self):
        before = ApplicantPlanSelection.objects.count()

        with self.assertRaises(ValidationError):
            create_applicant_plan_selection(
                plan_version_id=self.version.id,
                currency="GBP",
            )

        self.assertEqual(
            ApplicantPlanSelection.objects.count(),
            before,
        )