from datetime import date
from decimal import Decimal
from uuid import uuid4

from rest_framework import status
from rest_framework.test import APITestCase

from platform_billing.models import (
    ApplicantPlanSelection,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)


class ApplicantPlanSelectionAPITests(APITestCase):

    def setUp(self):
        unique = uuid4().hex[:10].upper()

        self.plan = SubscriptionPlan.objects.create(
            code=f"API_{unique}",
            name="API Selection Test Plan",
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

        self.url = "/api/v1/billing/plan-selections/"

    def test_successful_plan_selection(self):
        response = self.client.post(
            self.url,
            {
                "plan_version_id": str(self.version.id),
                "currency": "NGN",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertIn("reference", response.data)
        self.assertEqual(response.data["status"], "SELECTED")
        self.assertEqual(
            response.data["plan"]["name"],
            self.plan.name,
        )
        self.assertEqual(
            response.data["billing"]["currency"],
            "NGN",
        )

        self.assertEqual(
            ApplicantPlanSelection.objects.count(),
            1,
        )

    def test_selection_returns_correct_price(self):
        response = self.client.post(
            self.url,
            {
                "plan_version_id": str(self.version.id),
                "currency": "NGN",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.assertEqual(
            Decimal(response.data["billing"]["price_per_member"]),
            Decimal("5000.00"),
        )

        self.assertEqual(
            Decimal(
                response.data["billing"]["minimum_annual_commitment"]
            ),
            Decimal("50000.00"),
        )

    def test_selection_does_not_trust_client_supplied_price(self):
        response = self.client.post(
            self.url,
            {
                "plan_version_id": str(self.version.id),
                "currency": "NGN",
                "price_per_member": "1.00",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.assertEqual(
            Decimal(response.data["billing"]["price_per_member"]),
            Decimal("5000.00"),
        )

    def test_missing_plan_version_id(self):
        response = self.client.post(
            self.url,
            {"currency": "NGN"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_missing_currency(self):
        response = self.client.post(
            self.url,
            {"plan_version_id": str(self.version.id)},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_invalid_plan_version_id(self):
        response = self.client.post(
            self.url,
            {
                "plan_version_id": str(uuid4()),
                "currency": "NGN",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_unavailable_currency(self):
        response = self.client.post(
            self.url,
            {
                "plan_version_id": str(self.version.id),
                "currency": "GBP",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            ApplicantPlanSelection.objects.count(),
            0,
        )

    def test_unpublished_plan_version(self):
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

        response = self.client.post(
            self.url,
            {
                "plan_version_id": str(draft_version.id),
                "currency": "NGN",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_selection_is_publicly_accessible(self):
        response = self.client.post(
            self.url,
            {
                "plan_version_id": str(self.version.id),
                "currency": "NGN",
            },
            format="json",
        )

        self.assertNotEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

        self.assertNotEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )