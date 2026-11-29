"""
API tests for the public subscription catalogue endpoint.
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone


from rest_framework.test import APIClient

from platform_billing.models import (
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)


class PublicSubscriptionCatalogueAPITests(TestCase):

    endpoint = "/api/v1/billing/catalogue/"

    def setUp(self):
        self.client = APIClient()
        self.unique = uuid4().hex[:10].upper()
        self.effective_date = date(2026, 11, 21)

        self.plan = SubscriptionPlan.objects.create(
            code=f"API_TEST_{self.unique}",
            name="API Test Plan",
            description="Test plan for catalogue API.",
            display_order=1,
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

    def get(self, params=None):
        return self.client.get(
            self.endpoint,
            params or {},
            HTTP_HOST="localhost",
        )

    def test_anonymous_user_can_access_catalogue(self):
        response = self.get({
            "currency": "NGN",
            "effective_date": "2026-11-21",
        })

        self.assertEqual(response.status_code, 200)

    def test_returns_expected_catalogue_structure(self):
        response = self.get({
            "currency": "NGN",
            "effective_date": "2026-11-21",
        })

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(data["currency"], "NGN")
        self.assertEqual(data["effective_date"], "2026-11-21")
        self.assertEqual(data["billing_interval"], "ANNUAL")
        self.assertEqual(data["count"], 1)
        self.assertEqual(len(data["results"]), 1)

        result = data["results"][0]

        self.assertEqual(result["plan"]["code"], self.plan.code)
        self.assertEqual(result["version"]["billing_interval"], "ANNUAL")
        self.assertEqual(result["pricing"]["currency"], "NGN")

    def test_missing_currency_returns_400(self):
        response = self.get()

        self.assertEqual(response.status_code, 400)

    def test_invalid_currency_returns_400(self):
        response = self.get({"currency": "NG"})

        self.assertEqual(response.status_code, 400)

    def test_currency_is_normalised_in_response(self):
        response = self.get({
            "currency": "ngn",
            "effective_date": "2026-11-21",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["currency"], "NGN")

    def test_invalid_effective_date_returns_400(self):
        response = self.get({
            "currency": "NGN",
            "effective_date": "21-11-2026",
        })

        self.assertEqual(response.status_code, 400)

    def test_post_method_is_not_allowed(self):
        response = self.client.post(
            self.endpoint,
            {"currency": "NGN"},
            format="json",
            HTTP_HOST="localhost",
        )

        self.assertEqual(response.status_code, 405)

    def test_default_effective_date_is_returned(self):
        response = self.get({"currency": "NGN"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["effective_date"],
            timezone.localdate().isoformat(),
        )