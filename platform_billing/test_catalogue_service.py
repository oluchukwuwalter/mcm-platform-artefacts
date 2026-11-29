"""
Tests for the public subscription catalogue service.
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import TestCase

from platform_billing.models import (
    EntitlementDefinition,
    PlanEntitlement,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)
from platform_billing.services.catalogue_service import (
    get_public_subscription_catalogue,
)


class PublicSubscriptionCatalogueTests(TestCase):

    def setUp(self):
        unique = uuid4().hex[:10].upper()

        self.effective_date = date(2026, 11, 21)

        self.plan = SubscriptionPlan.objects.create(
            code=f"CATALOGUE_{unique}",
            name="Catalogue Test Plan",
            description="Test plan for public catalogue.",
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

        self.price = SubscriptionPrice.objects.create(
            plan_version=self.version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("50000.00"),
            effective_from=date(2026, 1, 1),
        )

        self.web_access = EntitlementDefinition.objects.create(
            key=f"WEB_ACCESS_{unique}",
            name="Web access",
            value_type=EntitlementDefinition.ValueType.BOOLEAN,
            description="Access to the organisation web portal.",
            is_active=True,
        )

        self.member_limit = EntitlementDefinition.objects.create(
            key=f"MEMBER_LIMIT_{unique}",
            name="Member limit",
            value_type=EntitlementDefinition.ValueType.INTEGER,
            description="Maximum number of registered members.",
            is_active=True,
        )

        PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=self.web_access,
            value=True,
        )

        PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=self.member_limit,
            value=500,
        )

        self.version.status = SubscriptionPlanVersion.Status.PUBLISHED
        self.version.save()

    # ========================================================
    # BASIC CATALOGUE RETRIEVAL
    # ========================================================

    def test_returns_active_published_plan_with_effective_price(self):

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        self.assertEqual(len(catalogue), 1)

        result = catalogue[0]

        self.assertEqual(
            result["plan"]["code"],
            self.plan.code,
        )

        self.assertEqual(
            result["version"]["version_number"],
            1,
        )

        self.assertEqual(
            result["version"]["billing_interval"],
            "ANNUAL",
        )

        self.assertEqual(
            result["pricing"]["currency"],
            "NGN",
        )

    def test_returns_membership_limits(self):

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        version = catalogue[0]["version"]

        self.assertEqual(version["minimum_members"], 10)
        self.assertEqual(version["maximum_members"], 500)

    def test_returns_unlimited_membership_capacity(self):
        unique = uuid4().hex[:10].upper()

        unlimited_plan = SubscriptionPlan.objects.create(
            code=f"UNLIMITED_{unique}",
            name="Unlimited Membership Plan",
            is_active=True,
        )

        unlimited_version = SubscriptionPlanVersion.objects.create(
            plan=unlimited_plan,
            version_number=1,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=None,
            billing_interval=(
                SubscriptionPlanVersion.BillingInterval.ANNUAL
            ),
            effective_from=date(2026, 1, 1),
        )

        SubscriptionPrice.objects.create(
            plan_version=unlimited_version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )

        unlimited_version.status = (
            SubscriptionPlanVersion.Status.PUBLISHED
        )
        unlimited_version.save()

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        result = next(
            item for item in catalogue
            if item["plan"]["code"] == unlimited_plan.code
        )

        self.assertIsNone(
            result["version"]["maximum_members"]
        )

    # ========================================================
    # PRICING
    # ========================================================

    def test_returns_correct_annual_pricing(self):

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        pricing = catalogue[0]["pricing"]

        self.assertEqual(
            pricing["price_per_member"],
            Decimal("5000.00"),
        )

        self.assertEqual(
            pricing["minimum_annual_commitment"],
            Decimal("50000.00"),
        )

    def test_excludes_plan_without_requested_currency(self):

        catalogue = get_public_subscription_catalogue(
            currency="GBP",
            effective_date=self.effective_date,
        )

        self.assertEqual(catalogue, [])

    def test_currency_is_normalised(self):

        catalogue = get_public_subscription_catalogue(
            currency="ngn",
            effective_date=self.effective_date,
        )

        self.assertEqual(len(catalogue), 1)
        self.assertEqual(
            catalogue[0]["pricing"]["currency"],
            "NGN",
        )

    def test_rejects_invalid_currency(self):

        invalid_currencies = [
            "",
            "NG",
            "NGNA",
            "12A",
            None,
            123,
        ]

        for currency in invalid_currencies:
            with self.subTest(currency=currency):
                with self.assertRaises(ValidationError):
                    get_public_subscription_catalogue(
                        currency=currency,
                        effective_date=self.effective_date,
                    )

    # ========================================================
    # EFFECTIVE DATE FILTERING
    # ========================================================

    def test_excludes_plan_version_before_effective_date(self):

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=date(2025, 12, 31),
        )

        self.assertEqual(catalogue, [])

    def test_includes_plan_version_on_effective_start_date(self):

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=date(2026, 1, 1),
        )

        self.assertEqual(len(catalogue), 1)

    def test_excludes_plan_version_on_exclusive_end_date(self):

        self.version.effective_to = date(2026, 11, 21)
        self.version.save()

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=date(2026, 11, 21),
        )

        self.assertEqual(catalogue, [])

    def test_excludes_price_before_effective_date(self):

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=date(2025, 12, 31),
        )

        self.assertEqual(catalogue, [])

    def test_excludes_price_on_exclusive_end_date(self):

        self.price.effective_to = date(2026, 11, 21)
        self.price.save()

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=date(2026, 11, 21),
        )

        self.assertEqual(catalogue, [])

    def test_includes_price_on_effective_start_date(self):

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=date(2026, 1, 1),
        )

        self.assertEqual(len(catalogue), 1)

    def test_rejects_datetime_as_effective_date(self):

        from datetime import datetime

        with self.assertRaises(ValidationError):
            get_public_subscription_catalogue(
                currency="NGN",
                effective_date=datetime(2026, 11, 21, 10, 0),
            )

    def test_rejects_string_as_effective_date(self):

        with self.assertRaises(ValidationError):
            get_public_subscription_catalogue(
                currency="NGN",
                effective_date="2026-11-21",
            )

    # ========================================================
    # PLAN VISIBILITY
    # ========================================================

    def test_excludes_inactive_plan(self):

        self.plan.is_active = False
        self.plan.save()

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        self.assertEqual(catalogue, [])

    def test_excludes_draft_plan_version(self):

        self.version.status = SubscriptionPlanVersion.Status.RETIRED
        self.version.save()

        new_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=2,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=10,
            maximum_members=500,
            billing_interval=(
                SubscriptionPlanVersion.BillingInterval.ANNUAL
            ),
            effective_from=date(2026, 1, 1),
        )

        SubscriptionPrice.objects.create(
            plan_version=new_version,
            currency="NGN",
            price_per_member=Decimal("6000.00"),
            minimum_annual_commitment=Decimal("60000.00"),
            effective_from=date(2026, 1, 1),
        )

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        self.assertEqual(catalogue, [])

    # ========================================================
    # ENTITLEMENTS
    # ========================================================

    def test_returns_active_plan_entitlements(self):

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        entitlements = catalogue[0]["entitlements"]

        self.assertEqual(len(entitlements), 2)

        entitlement_map = {
            item["key"]: item
            for item in entitlements
        }

        self.assertTrue(
            entitlement_map[self.web_access.key]["value"]
        )

        self.assertEqual(
            entitlement_map[self.member_limit.key]["value"],
            500,
        )

    def test_excludes_inactive_entitlement_definition(self):

        self.web_access.is_active = False
        self.web_access.save()

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        entitlements = catalogue[0]["entitlements"]

        entitlement_keys = {
            item["key"]
            for item in entitlements
        }

        self.assertNotIn(
            self.web_access.key,
            entitlement_keys,
        )

        self.assertIn(
            self.member_limit.key,
            entitlement_keys,
        )

    def test_plan_without_entitlements_is_returned(self):

        PlanEntitlement.objects.filter(
            plan_version=self.version,
        ).delete()

        catalogue = get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        self.assertEqual(len(catalogue), 1)
        self.assertEqual(catalogue[0]["entitlements"], [])

    # ========================================================
    # READ-ONLY BEHAVIOUR
    # ========================================================

    def test_catalogue_retrieval_does_not_modify_database(self):

        before = {
            "plans": SubscriptionPlan.objects.count(),
            "versions": SubscriptionPlanVersion.objects.count(),
            "prices": SubscriptionPrice.objects.count(),
            "entitlements": PlanEntitlement.objects.count(),
        }

        get_public_subscription_catalogue(
            currency="NGN",
            effective_date=self.effective_date,
        )

        after = {
            "plans": SubscriptionPlan.objects.count(),
            "versions": SubscriptionPlanVersion.objects.count(),
            "prices": SubscriptionPrice.objects.count(),
            "entitlements": PlanEntitlement.objects.count(),
        }

        self.assertEqual(before, after)