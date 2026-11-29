from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from organisations.models import Organisation

from platform_billing.models import (
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
    EntitlementDefinition,
    PlanEntitlement,
    Subscription,
    SubscriptionOffer,
    SubscriptionPeriod,
    SubscriptionMemberSnapshot,
    SubscriptionChange,
)

from platform_billing.services.pricing import (
    calculate_annual_fee,
    calculate_upgrade_proration,
)

class SubscriptionPlanTests(TestCase):

    def test_plan_can_be_created(self):
        plan = SubscriptionPlan.objects.create(
            code="STARTER",
            name="Starter",
        )

        self.assertEqual(plan.code, "STARTER")
        self.assertTrue(plan.is_active)

    def test_plan_code_is_normalised(self):
        plan = SubscriptionPlan.objects.create(
            code=" starter ",
            name="Starter",
        )

        self.assertEqual(plan.code, "STARTER")

    def test_plan_code_cannot_be_changed(self):
        plan = SubscriptionPlan.objects.create(
            code="STARTER",
            name="Starter",
        )

        plan.code = "NEW_CODE"

        with self.assertRaises(ValidationError):
            plan.save()

    def test_invalid_plan_code_is_rejected(self):
        plan = SubscriptionPlan(
            code="starter-plan",
            name="Starter",
        )

        with self.assertRaises(ValidationError):
            plan.save()


class SubscriptionPlanVersionTests(TestCase):

    def setUp(self):
        self.plan = SubscriptionPlan.objects.create(
            code="STARTER",
            name="Starter",
        )

    def create_version(
        self,
        version_number=1,
        status=SubscriptionPlanVersion.Status.DRAFT,
        minimum_members=1,
        maximum_members=100,
        effective_from=date(2026, 1, 1),
        effective_to=None,
    ):
        return SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=version_number,
            status=status,
            minimum_members=minimum_members,
            maximum_members=maximum_members,
            billing_interval=(
                SubscriptionPlanVersion.BillingInterval.ANNUAL
            ),
            effective_from=effective_from,
            effective_to=effective_to,
        )

    def test_draft_version_can_be_created(self):
        version = self.create_version()

        self.assertEqual(
            version.status,
            SubscriptionPlanVersion.Status.DRAFT,
        )
        self.assertEqual(version.minimum_members, 1)
        self.assertEqual(version.maximum_members, 100)

    def test_unlimited_capacity_can_be_created(self):
        version = self.create_version(maximum_members=None)

        self.assertIsNone(version.maximum_members)

    def test_maximum_members_cannot_be_less_than_minimum(self):
        version = SubscriptionPlanVersion(
            plan=self.plan,
            version_number=1,
            minimum_members=100,
            maximum_members=50,
            effective_from=date(2026, 1, 1),
        )

        with self.assertRaises(ValidationError):
            version.full_clean()

    def test_effective_end_must_be_after_start(self):
        version = SubscriptionPlanVersion(
            plan=self.plan,
            version_number=1,
            minimum_members=1,
            maximum_members=100,
            effective_from=date(2026, 1, 1),
            effective_to=date(2026, 1, 1),
        )

        with self.assertRaises(ValidationError):
            version.full_clean()

    def test_published_version_can_be_created(self):
        version = self.create_version(
            status=SubscriptionPlanVersion.Status.PUBLISHED,
        )

        self.assertEqual(
            version.status,
            SubscriptionPlanVersion.Status.PUBLISHED,
        )

    def test_overlapping_published_versions_are_rejected(self):
        self.create_version(
            version_number=1,
            status=SubscriptionPlanVersion.Status.PUBLISHED,
        )

        second_version = self.create_version(
            version_number=2,
            effective_from=date(2027, 1, 1),
        )

        second_version.status = SubscriptionPlanVersion.Status.PUBLISHED

        with self.assertRaises(ValidationError):
            second_version.save()

    def test_adjacent_published_periods_are_allowed(self):
        self.create_version(
            version_number=1,
            status=SubscriptionPlanVersion.Status.PUBLISHED,
            effective_to=date(2027, 1, 1),
        )

        second_version = self.create_version(
            version_number=2,
            status=SubscriptionPlanVersion.Status.PUBLISHED,
            effective_from=date(2027, 1, 1),
        )

        self.assertEqual(
            second_version.status,
            SubscriptionPlanVersion.Status.PUBLISHED,
        )

    def test_published_terms_cannot_be_changed(self):
        version = self.create_version(
            status=SubscriptionPlanVersion.Status.PUBLISHED,
        )

        version.minimum_members = 10

        with self.assertRaises(ValidationError):
            version.save()

    def test_published_version_can_be_closed_once(self):
        version = self.create_version(
            status=SubscriptionPlanVersion.Status.PUBLISHED,
        )

        version.effective_to = date(2027, 1, 1)
        version.save()

        version.refresh_from_db()

        self.assertEqual(
            version.effective_to,
            date(2027, 1, 1),
        )

    def test_published_version_end_date_cannot_be_changed_again(self):
        version = self.create_version(
            status=SubscriptionPlanVersion.Status.PUBLISHED,
            effective_to=date(2027, 1, 1),
        )

        version.effective_to = date(2027, 6, 1)

        with self.assertRaises(ValidationError):
            version.save()

    def test_published_version_cannot_return_to_draft(self):
        version = self.create_version(
            status=SubscriptionPlanVersion.Status.PUBLISHED,
        )

        version.status = SubscriptionPlanVersion.Status.DRAFT

        with self.assertRaises(ValidationError):
            version.save()

    def test_retired_version_cannot_be_modified(self):
        version = self.create_version(
            status=SubscriptionPlanVersion.Status.PUBLISHED,
        )

        version.status = SubscriptionPlanVersion.Status.RETIRED
        version.save()

        version.minimum_members = 10

        with self.assertRaises(ValidationError):
            version.save()

    def test_duplicate_version_number_is_rejected(self):
        self.create_version(version_number=1)

        duplicate = SubscriptionPlanVersion(
            plan=self.plan,
            version_number=1,
            minimum_members=1,
            maximum_members=100,
            effective_from=date(2027, 1, 1),
        )

        with self.assertRaises(ValidationError):
            duplicate.save()


class SubscriptionPriceTests(TestCase):

    def setUp(self):
        self.plan = SubscriptionPlan.objects.create(
            code="PROFESSIONAL",
            name="Professional",
        )

        self.version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=1,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=100,
            maximum_members=2000,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )

    def create_price(
        self,
        currency="NGN",
        price_per_member=Decimal("1000.00"),
        minimum_annual_commitment=Decimal("500000.00"),
        effective_from=date(2026, 1, 1),
        effective_to=None,
    ):
        return SubscriptionPrice.objects.create(
            plan_version=self.version,
            currency=currency,
            price_per_member=price_per_member,
            minimum_annual_commitment=minimum_annual_commitment,
            effective_from=effective_from,
            effective_to=effective_to,
        )

    def test_price_can_be_created(self):
        price = self.create_price()

        self.assertEqual(price.currency, "NGN")
        self.assertEqual(price.price_per_member, Decimal("1000.00"))
        self.assertEqual(
            price.minimum_annual_commitment,
            Decimal("500000.00"),
        )

    def test_currency_is_normalised(self):
        price = self.create_price(currency=" ngn ")

        self.assertEqual(price.currency, "NGN")

    def test_invalid_currency_format_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_price(currency="US")

    def test_negative_member_price_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_price(
                price_per_member=Decimal("-100.00")
            )

    def test_negative_minimum_commitment_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_price(
                minimum_annual_commitment=Decimal("-1.00")
            )

    def test_effective_end_must_be_after_start(self):
        with self.assertRaises(ValidationError):
            self.create_price(
                effective_from=date(2026, 1, 1),
                effective_to=date(2026, 1, 1),
            )

    def test_overlapping_prices_for_same_currency_are_rejected(self):
        self.create_price()

        with self.assertRaises(ValidationError):
            self.create_price(
                effective_from=date(2027, 1, 1),
            )

    def test_adjacent_pricing_periods_are_allowed(self):
        self.create_price(
            effective_from=date(2026, 1, 1),
            effective_to=date(2027, 1, 1),
        )

        second_price = self.create_price(
            effective_from=date(2027, 1, 1),
        )

        self.assertEqual(
            second_price.effective_from,
            date(2027, 1, 1),
        )

    def test_different_currencies_can_have_overlapping_periods(self):
        self.create_price(currency="NGN")

        usd_price = self.create_price(currency="USD")

        self.assertEqual(usd_price.currency, "USD")

class EntitlementDefinitionTests(TestCase):

    def create_entitlement(
        self,
        key="CUSTOM_EMAIL",
        name="Custom Email",
        value_type=EntitlementDefinition.ValueType.BOOLEAN,
    ):
        return EntitlementDefinition.objects.create(
            key=key,
            name=name,
            value_type=value_type,
        )

    def test_entitlement_can_be_created(self):
        entitlement = self.create_entitlement()

        self.assertEqual(entitlement.key, "CUSTOM_EMAIL")
        self.assertEqual(entitlement.name, "Custom Email")
        self.assertEqual(
            entitlement.value_type,
            EntitlementDefinition.ValueType.BOOLEAN,
        )
        self.assertTrue(entitlement.is_active)

    def test_entitlement_key_is_normalised(self):
        entitlement = self.create_entitlement(
            key=" custom_email "
        )

        self.assertEqual(entitlement.key, "CUSTOM_EMAIL")

    def test_invalid_entitlement_key_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_entitlement(key="custom-email")

    def test_entitlement_key_cannot_be_changed(self):
        entitlement = self.create_entitlement()

        entitlement.key = "CUSTOM_DOMAIN"

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_invalid_value_type_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_entitlement(value_type="INVALID")

    def test_supported_value_types_are_available(self):
        expected = {
            "BOOLEAN",
            "INTEGER",
            "DECIMAL",
            "STRING",
            "JSON",
        }

        actual = {
            choice.value
            for choice in EntitlementDefinition.ValueType
        }

        self.assertEqual(actual, expected)

    def test_entitlement_can_be_deactivated(self):
        entitlement = self.create_entitlement()

        entitlement.is_active = False
        entitlement.save()

        entitlement.refresh_from_db()

        self.assertFalse(entitlement.is_active)

class PlanEntitlementTests(TestCase):

    def setUp(self):
        self.plan = SubscriptionPlan.objects.create(
            code="STARTER",
            name="Starter",
        )

        self.version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=1,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=100,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )

        self.definition = EntitlementDefinition.objects.create(
            key="CUSTOM_EMAIL",
            name="Custom Email",
            value_type=EntitlementDefinition.ValueType.BOOLEAN,
        )

    def test_boolean_entitlement_can_be_created(self):
        entitlement = PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=self.definition,
            value=False,
        )

        self.assertIs(entitlement.value, False)

    def test_integer_entitlement_accepts_integer(self):
        definition = EntitlementDefinition.objects.create(
            key="TEST_INTEGER",
            name="Test Integer",
            value_type=EntitlementDefinition.ValueType.INTEGER,
        )

        entitlement = PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=definition,
            value=100,
        )

        self.assertEqual(entitlement.value, 100)

    def test_integer_entitlement_rejects_boolean(self):
        definition = EntitlementDefinition.objects.create(
            key="TEST_INTEGER",
            name="Test Integer",
            value_type=EntitlementDefinition.ValueType.INTEGER,
        )

        with self.assertRaises(ValidationError):
            PlanEntitlement.objects.create(
                plan_version=self.version,
                entitlement_definition=definition,
                value=True,
            )

    def test_decimal_entitlement_accepts_decimal_string(self):
        definition = EntitlementDefinition.objects.create(
            key="TEST_DECIMAL",
            name="Test Decimal",
            value_type=EntitlementDefinition.ValueType.DECIMAL,
        )

        entitlement = PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=definition,
            value="1250.75",
        )

        self.assertEqual(entitlement.value, "1250.75")

    def test_decimal_entitlement_rejects_numeric_value(self):
        definition = EntitlementDefinition.objects.create(
            key="TEST_DECIMAL",
            name="Test Decimal",
            value_type=EntitlementDefinition.ValueType.DECIMAL,
        )

        with self.assertRaises(ValidationError):
            PlanEntitlement.objects.create(
                plan_version=self.version,
                entitlement_definition=definition,
                value=1250.75,
            )

    def test_string_entitlement_accepts_string(self):
        definition = EntitlementDefinition.objects.create(
            key="TEST_STRING",
            name="Test String",
            value_type=EntitlementDefinition.ValueType.STRING,
        )

        entitlement = PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=definition,
            value="enabled",
        )

        self.assertEqual(entitlement.value, "enabled")

    def test_json_entitlement_accepts_object(self):
        definition = EntitlementDefinition.objects.create(
            key="TEST_JSON",
            name="Test JSON",
            value_type=EntitlementDefinition.ValueType.JSON,
        )

        expected = {
            "enabled": True,
            "configuration": {
                "limit": 100,
            },
        }

        entitlement = PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=definition,
            value=expected,
        )

        self.assertEqual(entitlement.value, expected)

    def test_inactive_definition_cannot_be_assigned(self):
        self.definition.is_active = False
        self.definition.save()

        with self.assertRaises(ValidationError):
            PlanEntitlement.objects.create(
                plan_version=self.version,
                entitlement_definition=self.definition,
                value=False,
            )

    def test_duplicate_plan_entitlement_is_rejected(self):
        PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=self.definition,
            value=False,
        )

        with self.assertRaises(ValidationError):
            PlanEntitlement.objects.create(
                plan_version=self.version,
                entitlement_definition=self.definition,
                value=True,
            )

    def test_published_plan_entitlement_cannot_be_modified(self):
        entitlement = PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=self.definition,
            value=False,
        )

        self.version.status = SubscriptionPlanVersion.Status.PUBLISHED
        self.version.save()

        entitlement.value = True

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_published_plan_entitlement_cannot_be_deleted(self):
        entitlement = PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=self.definition,
            value=False,
        )

        self.version.status = SubscriptionPlanVersion.Status.PUBLISHED
        self.version.save()

        with self.assertRaises(ValidationError):
            entitlement.delete()

    def test_retired_plan_entitlement_cannot_be_modified(self):
        entitlement = PlanEntitlement.objects.create(
            plan_version=self.version,
            entitlement_definition=self.definition,
            value=False,
        )

        self.version.status = SubscriptionPlanVersion.Status.RETIRED
        self.version.save()

        entitlement.value = True

        with self.assertRaises(ValidationError):
            entitlement.save()


# ============================================================
# SUBSCRIPTION MODEL TESTS
# ============================================================

class SubscriptionTests(TestCase):

    def create_organisation(self, suffix="one"):
        return Organisation.objects.create(
            legal_name=f"Test Association {suffix}",
            display_name=f"Test Association {suffix}",
            slug=f"test-association-{suffix}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )

    def test_subscription_can_be_created(self):
        organisation = self.create_organisation()

        subscription = Subscription.objects.create(
            organisation=organisation,
        )

        self.assertEqual(
            subscription.status,
            Subscription.Status.PENDING,
        )

        self.assertEqual(
            subscription.organisation,
            organisation,
        )

    def test_subscription_has_uuid_primary_key(self):
        organisation = self.create_organisation()

        subscription = Subscription.objects.create(
            organisation=organisation,
        )

        self.assertIsNotNone(subscription.id)
        self.assertEqual(
            subscription._meta.pk.get_internal_type(),
            "UUIDField",
        )

    def test_all_supported_subscription_statuses_are_valid(self):
        for index, status in enumerate(Subscription.Status.values):
            organisation = self.create_organisation(
                suffix=f"status-{index}"
            )

            subscription = Subscription.objects.create(
                organisation=organisation,
                status=status,
            )

            self.assertEqual(subscription.status, status)

    def test_invalid_subscription_status_is_rejected(self):
        organisation = self.create_organisation()

        subscription = Subscription(
            organisation=organisation,
            status="INVALID",
        )

        with self.assertRaises(ValidationError):
            subscription.save()

    def test_only_one_subscription_per_organisation(self):
        organisation = self.create_organisation()

        Subscription.objects.create(
            organisation=organisation,
        )

        duplicate = Subscription(
            organisation=organisation,
        )

        with self.assertRaises(ValidationError):
            duplicate.save()

    def test_subscription_end_cannot_precede_start(self):
        organisation = self.create_organisation()

        started_at = timezone.now()

        subscription = Subscription(
            organisation=organisation,
            started_at=started_at,
            ended_at=started_at - timedelta(days=1),
        )

        with self.assertRaises(ValidationError):
            subscription.save()

    def test_subscription_end_can_equal_start(self):
        organisation = self.create_organisation()

        timestamp = timezone.now()

        subscription = Subscription.objects.create(
            organisation=organisation,
            started_at=timestamp,
            ended_at=timestamp,
        )

        self.assertEqual(
            subscription.started_at,
            subscription.ended_at,
        )

    def test_organisation_cannot_be_deleted_with_subscription(self):
        organisation = self.create_organisation()

        Subscription.objects.create(
            organisation=organisation,
        )

        with self.assertRaises(ProtectedError):
            organisation.delete()


# ============================================================
# SUBSCRIPTION OFFER TESTS
# ============================================================

class SubscriptionOfferTests(TestCase):

    def setUp(self):
        self.organisation = self.create_organisation()

        self.plan = SubscriptionPlan.objects.create(
            code="OFFER_TEST",
            name="Offer Test Plan",
        )

        self.plan_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=1,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=100,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )

        self.price = SubscriptionPrice.objects.create(
            plan_version=self.plan_version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )

    def create_organisation(self):
        unique = uuid4().hex[:12]

        return Organisation.objects.create(
            legal_name=f"Offer Test Organisation {unique}",
            display_name=f"Offer Test {unique}",
            slug=f"offer-test-{unique}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )

    def create_subscription(self, organisation=None):
        return Subscription.objects.create(
            organisation=organisation or self.organisation,
            status=Subscription.Status.ACTIVE,
        )

    def build_offer(self, **overrides):
        data = {
            "organisation": self.organisation,
            "subscription": None,
            "offer_number": f"OFF-{uuid4().hex[:16].upper()}",
            "purpose": SubscriptionOffer.Purpose.NEW,
            "plan_version": self.plan_version,
            "subscription_price": self.price,
            "status": SubscriptionOffer.Status.DRAFT,
            "proposed_start_date": date(2026, 1, 1),
            "quoted_member_count": 10,
            "currency": "NGN",
            "price_per_member": Decimal("5000.00"),
            "minimum_annual_commitment": Decimal("0.00"),
            "minimum_members": 1,
            "maximum_members": 100,
            "pricing_rule_version": "1.0",
            "plan_terms_snapshot": {
                "plan_code": "OFFER_TEST",
                "billing_interval": "ANNUAL",
            },
        }

        data.update(overrides)

        calculated_fee = max(
            Decimal(data["quoted_member_count"])
            * data["price_per_member"],
            data["minimum_annual_commitment"],
        )

        data.setdefault("quoted_annual_fee", calculated_fee)
        data.setdefault("quoted_charge_amount", calculated_fee)

        return SubscriptionOffer(**data)

    def test_valid_new_offer_can_be_created(self):
        offer = self.build_offer()
        offer.save()

        self.assertEqual(
            offer.purpose,
            SubscriptionOffer.Purpose.NEW,
        )
        self.assertEqual(
            offer.quoted_annual_fee,
            Decimal("50000.00"),
        )

    def test_new_offer_cannot_reference_existing_subscription(self):
        subscription = self.create_subscription()

        offer = self.build_offer(subscription=subscription)

        with self.assertRaises(ValidationError):
            offer.save()

    def test_renewal_offer_requires_subscription(self):
        offer = self.build_offer(
            purpose=SubscriptionOffer.Purpose.RENEWAL,
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_valid_renewal_offer_can_be_created(self):
        subscription = self.create_subscription()

        offer = self.build_offer(
            purpose=SubscriptionOffer.Purpose.RENEWAL,
            subscription=subscription,
        )

        offer.save()

        self.assertEqual(
            offer.purpose,
            SubscriptionOffer.Purpose.RENEWAL,
        )

    def test_upgrade_offer_requires_subscription(self):
        offer = self.build_offer(
            purpose=SubscriptionOffer.Purpose.UPGRADE,
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_subscription_must_belong_to_same_organisation(self):
        another_organisation = self.create_organisation()
        subscription = self.create_subscription(another_organisation)

        offer = self.build_offer(
            purpose=SubscriptionOffer.Purpose.RENEWAL,
            subscription=subscription,
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_price_must_belong_to_selected_plan_version(self):
        another_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=2,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=200,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )

        another_price = SubscriptionPrice.objects.create(
            plan_version=another_version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )

        offer = self.build_offer(subscription_price=another_price)

        with self.assertRaises(ValidationError):
            offer.save()

    def test_offer_currency_must_match_selected_price(self):
        offer = self.build_offer(currency="USD")

        with self.assertRaises(ValidationError):
            offer.save()

    def test_price_snapshot_must_match_selected_price(self):
        offer = self.build_offer(
            price_per_member=Decimal("6000.00"),
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_commitment_snapshot_must_match_selected_price(self):
        offer = self.build_offer(
            minimum_annual_commitment=Decimal("100000.00"),
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_minimum_members_snapshot_must_match_plan_version(self):
        offer = self.build_offer(minimum_members=5)

        with self.assertRaises(ValidationError):
            offer.save()

    def test_maximum_members_snapshot_must_match_plan_version(self):
        offer = self.build_offer(maximum_members=200)

        with self.assertRaises(ValidationError):
            offer.save()

    def test_start_date_must_be_within_plan_period(self):
        offer = self.build_offer(
            proposed_start_date=date(2025, 12, 31),
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_start_date_must_be_within_price_period(self):
        later_price = SubscriptionPrice.objects.create(
            plan_version=self.plan_version,
            currency="USD",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            effective_from=date(2027, 1, 1),
        )

        offer = self.build_offer(
            subscription_price=later_price,
            currency="USD",
            proposed_start_date=date(2026, 6, 1),
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_member_count_cannot_be_below_minimum(self):
        offer = self.build_offer(quoted_member_count=0)

        with self.assertRaises(ValidationError):
            offer.save()

    def test_member_count_cannot_exceed_maximum(self):
        offer = self.build_offer(quoted_member_count=101)

        with self.assertRaises(ValidationError):
            offer.save()

    def test_annual_fee_must_match_pricing_formula(self):
        offer = self.build_offer(
            quoted_annual_fee=Decimal("10000.00"),
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_new_offer_charge_must_equal_annual_fee(self):
        offer = self.build_offer(
            quoted_charge_amount=Decimal("25000.00"),
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_upgrade_offer_can_have_prorated_charge(self):
        subscription = self.create_subscription()

        offer = self.build_offer(
            purpose=SubscriptionOffer.Purpose.UPGRADE,
            subscription=subscription,
            quoted_charge_amount=Decimal("12500.00"),
        )

        offer.save()

        self.assertEqual(
            offer.quoted_charge_amount,
            Decimal("12500.00"),
        )

    def test_issued_offer_requires_issue_timestamp(self):
        offer = self.build_offer(
            status=SubscriptionOffer.Status.ISSUED,
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_expiry_must_follow_issue_timestamp(self):
        issued_at = timezone.now()

        offer = self.build_offer(
            status=SubscriptionOffer.Status.ISSUED,
            issued_at=issued_at,
            expires_at=issued_at - timedelta(days=1),
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_accepted_offer_requires_acceptance_timestamp(self):
        issued_at = timezone.now()

        offer = self.build_offer(
            status=SubscriptionOffer.Status.ACCEPTED,
            issued_at=issued_at,
        )

        with self.assertRaises(ValidationError):
            offer.save()

    def test_issued_offer_commercial_terms_are_immutable(self):
        offer = self.build_offer()
        offer.save()

        offer.status = SubscriptionOffer.Status.ISSUED
        offer.issued_at = timezone.now()
        offer.save()

        offer.price_per_member = Decimal("6000.00")

        with self.assertRaises(ValidationError):
            offer.save()

    def test_accepted_offer_is_terminal(self):
        issued_at = timezone.now()

        offer = self.build_offer(
            status=SubscriptionOffer.Status.ACCEPTED,
            issued_at=issued_at,
            accepted_at=issued_at,
        )
        offer.save()

        offer.status = SubscriptionOffer.Status.WITHDRAWN

        with self.assertRaises(ValidationError):
            offer.save()

    def test_offer_number_must_be_unique(self):
        offer = self.build_offer()
        offer.save()

        duplicate = self.build_offer(
            offer_number=offer.offer_number,
        )

        with self.assertRaises(ValidationError):
            duplicate.save()


# ============================================================
# PRICING SERVICE TESTS
# ============================================================

class PricingServiceTests(SimpleTestCase):

    # --------------------------------------------------------
    # ANNUAL SUBSCRIPTION FEE
    # --------------------------------------------------------

    def test_calculates_annual_fee_from_member_count(self):
        result = calculate_annual_fee(
            10,
            Decimal("5000.00"),
            Decimal("0.00"),
        )

        self.assertEqual(result, Decimal("50000.00"))

    def test_minimum_commitment_overrides_member_calculation(self):
        result = calculate_annual_fee(
            10,
            Decimal("1000.00"),
            Decimal("500000.00"),
        )

        self.assertEqual(result, Decimal("500000.00"))

    def test_member_calculation_overrides_minimum_commitment(self):
        result = calculate_annual_fee(
            200,
            Decimal("5000.00"),
            Decimal("100000.00"),
        )

        self.assertEqual(result, Decimal("1000000.00"))

    def test_zero_pricing_returns_zero(self):
        result = calculate_annual_fee(
            10,
            Decimal("0.00"),
            Decimal("0.00"),
        )

        self.assertEqual(result, Decimal("0.00"))

    def test_accepts_string_monetary_values(self):
        result = calculate_annual_fee(
            10,
            "5000.00",
            "0.00",
        )

        self.assertEqual(result, Decimal("50000.00"))

    def test_rejects_zero_member_count(self):
        with self.assertRaises(ValidationError):
            calculate_annual_fee(
                0,
                Decimal("5000.00"),
                Decimal("0.00"),
            )

    def test_rejects_boolean_member_count(self):
        with self.assertRaises(ValidationError):
            calculate_annual_fee(
                True,
                Decimal("5000.00"),
                Decimal("0.00"),
            )

    def test_rejects_non_integer_member_count(self):
        with self.assertRaises(ValidationError):
            calculate_annual_fee(
                10.5,
                Decimal("5000.00"),
                Decimal("0.00"),
            )

    def test_rejects_negative_member_price(self):
        with self.assertRaises(ValidationError):
            calculate_annual_fee(
                10,
                Decimal("-5000.00"),
                Decimal("0.00"),
            )

    def test_rejects_invalid_monetary_value(self):
        with self.assertRaises(ValidationError):
            calculate_annual_fee(
                10,
                "invalid",
                Decimal("0.00"),
            )

    def test_rejects_non_finite_monetary_value(self):
        with self.assertRaises(ValidationError):
            calculate_annual_fee(
                10,
                Decimal("NaN"),
                Decimal("0.00"),
            )

    # --------------------------------------------------------
    # UPGRADE PRORATION
    # --------------------------------------------------------

    def test_calculates_prorated_upgrade_charge(self):
        result = calculate_upgrade_proration(
            current_annual_fee=Decimal("100000.00"),
            new_annual_fee=Decimal("150000.00"),
            period_start=date(2026, 1, 1),
            period_end=date(2027, 1, 1),
            effective_date=date(2026, 7, 1),
        )

        self.assertEqual(result, Decimal("25205.48"))

    def test_upgrade_on_period_start_charges_full_difference(self):
        result = calculate_upgrade_proration(
            current_annual_fee=Decimal("100000.00"),
            new_annual_fee=Decimal("150000.00"),
            period_start=date(2026, 1, 1),
            period_end=date(2027, 1, 1),
            effective_date=date(2026, 1, 1),
        )

        self.assertEqual(result, Decimal("50000.00"))

    def test_rejects_effective_date_at_period_end(self):
        with self.assertRaises(ValidationError):
            calculate_upgrade_proration(
                current_annual_fee=Decimal("100000.00"),
                new_annual_fee=Decimal("150000.00"),
                period_start=date(2026, 1, 1),
                period_end=date(2027, 1, 1),
                effective_date=date(2027, 1, 1),
            )

    def test_rejects_effective_date_before_period_start(self):
        with self.assertRaises(ValidationError):
            calculate_upgrade_proration(
                current_annual_fee=Decimal("100000.00"),
                new_annual_fee=Decimal("150000.00"),
                period_start=date(2026, 1, 1),
                period_end=date(2027, 1, 1),
                effective_date=date(2025, 12, 31),
            )

    def test_rejects_zero_length_billing_period(self):
        with self.assertRaises(ValidationError):
            calculate_upgrade_proration(
                current_annual_fee=Decimal("100000.00"),
                new_annual_fee=Decimal("150000.00"),
                period_start=date(2026, 1, 1),
                period_end=date(2026, 1, 1),
                effective_date=date(2026, 1, 1),
            )

    def test_lower_target_fee_produces_zero_additional_charge(self):
        result = calculate_upgrade_proration(
            current_annual_fee=Decimal("150000.00"),
            new_annual_fee=Decimal("100000.00"),
            period_start=date(2026, 1, 1),
            period_end=date(2027, 1, 1),
            effective_date=date(2026, 7, 1),
        )

        self.assertEqual(result, Decimal("0.00"))

    def test_unchanged_annual_fee_produces_zero_charge(self):
        result = calculate_upgrade_proration(
            current_annual_fee=Decimal("100000.00"),
            new_annual_fee=Decimal("100000.00"),
            period_start=date(2026, 1, 1),
            period_end=date(2027, 1, 1),
            effective_date=date(2026, 7, 1),
        )

        self.assertEqual(result, Decimal("0.00"))

    def test_upgrade_charge_uses_half_up_rounding(self):
        result = calculate_upgrade_proration(
            current_annual_fee=Decimal("100.00"),
            new_annual_fee=Decimal("101.01"),
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 3),
            effective_date=date(2026, 1, 2),
        )

        self.assertEqual(result, Decimal("0.51"))

    def test_rejects_datetime_as_billing_date(self):
        with self.assertRaises(ValidationError):
            calculate_upgrade_proration(
                current_annual_fee=Decimal("100000.00"),
                new_annual_fee=Decimal("150000.00"),
                period_start=datetime(2026, 1, 1),
                period_end=date(2027, 1, 1),
                effective_date=date(2026, 7, 1),
            )

    def test_rejects_negative_annual_fee(self):
        with self.assertRaises(ValidationError):
            calculate_upgrade_proration(
                current_annual_fee=Decimal("-100000.00"),
                new_annual_fee=Decimal("150000.00"),
                period_start=date(2026, 1, 1),
                period_end=date(2027, 1, 1),
                effective_date=date(2026, 7, 1),
            )
# ============================================================
# SUBSCRIPTION PERIOD TESTS
# ============================================================

class SubscriptionPeriodTests(TestCase):

    def setUp(self):
        self.organisation = self.create_organisation()

        self.plan = SubscriptionPlan.objects.create(
            code="PERIOD_TEST",
            name="Period Test Plan",
        )

        self.plan_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=1,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=100,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )

        self.price = SubscriptionPrice.objects.create(
            plan_version=self.plan_version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )

        self.subscription = Subscription.objects.create(
            organisation=self.organisation,
            status=Subscription.Status.PENDING,
        )

    def create_organisation(self):
        unique = uuid4().hex[:12]

        return Organisation.objects.create(
            legal_name=f"Period Test Organisation {unique}",
            display_name=f"Period Test {unique}",
            slug=f"period-test-{unique}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )

    def annual_end_date(self, start_date):
        try:
            return start_date.replace(
                year=start_date.year + 1
            )
        except ValueError:
            return start_date.replace(
                year=start_date.year + 1,
                day=28,
            )

    def build_offer(
        self,
        purpose=SubscriptionOffer.Purpose.NEW,
        subscription=None,
        organisation=None,
        proposed_start_date=date(2026, 1, 1),
        plan_version=None,
    ):
        plan_version = plan_version or self.plan_version

        issued_at = timezone.now()

        return SubscriptionOffer.objects.create(
            organisation=organisation or self.organisation,
            subscription=subscription,
            offer_number=f"PER-{uuid4().hex[:16].upper()}",
            purpose=purpose,
            plan_version=plan_version,
            subscription_price=(
                self.price
                if plan_version.pk == self.plan_version.pk
                else SubscriptionPrice.objects.create(
                    plan_version=plan_version,
                    currency="NGN",
                    price_per_member=Decimal("5000.00"),
                    minimum_annual_commitment=Decimal("0.00"),
                    effective_from=date(2026, 1, 1),
                )
            ),
            status=SubscriptionOffer.Status.ACCEPTED,
            proposed_start_date=proposed_start_date,
            quoted_member_count=10,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=plan_version.minimum_members,
            maximum_members=plan_version.maximum_members,
            quoted_annual_fee=Decimal("50000.00"),
            quoted_charge_amount=(
                Decimal("50000.00")
                if purpose != SubscriptionOffer.Purpose.UPGRADE
                else Decimal("12500.00")
            ),
            pricing_rule_version="1.0",
            plan_terms_snapshot={
                "plan_code": plan_version.plan.code,
                "billing_interval": "ANNUAL",
            },
            issued_at=issued_at,
            accepted_at=issued_at,
        )

    def build_period(self, **overrides):
        offer = overrides.pop("offer", None)
        period_start = overrides.pop("period_start", None)

        if offer is None:
            offer = self.build_offer()

        if period_start is None:
            period_start = offer.proposed_start_date

        data = {
            "subscription": self.subscription,
            "offer": offer,
            "period_number": 1,
            "plan_version": offer.plan_version,
            "status": SubscriptionPeriod.Status.PENDING_AGREEMENT,
            "period_start": period_start,
            "period_end": self.annual_end_date(period_start),
            "currency": offer.currency,
            "price_per_member": offer.price_per_member,
            "minimum_annual_commitment": (
                offer.minimum_annual_commitment
            ),
            "minimum_members": offer.minimum_members,
            "maximum_members": offer.maximum_members,
            "contracted_annual_fee": offer.quoted_annual_fee,
        }

        data.update(overrides)

        return SubscriptionPeriod(**data)

    # --------------------------------------------------------
    # CREATION AND OFFER RELATIONSHIPS
    # --------------------------------------------------------

    def test_valid_new_subscription_period_can_be_created(self):
        period = self.build_period()
        period.save()

        self.assertEqual(period.period_number, 1)
        self.assertEqual(
            period.status,
            SubscriptionPeriod.Status.PENDING_AGREEMENT,
        )

    def test_valid_renewal_period_can_be_created(self):
        first_period = self.build_period()
        first_period.save()

        renewal_offer = self.build_offer(
            purpose=SubscriptionOffer.Purpose.RENEWAL,
            subscription=self.subscription,
            proposed_start_date=date(2027, 1, 1),
        )

        renewal_period = self.build_period(
            offer=renewal_offer,
            period_number=2,
        )

        renewal_period.save()

        self.assertEqual(renewal_period.period_number, 2)

    def test_upgrade_offer_cannot_create_subscription_period(self):
        upgrade_offer = self.build_offer(
            purpose=SubscriptionOffer.Purpose.UPGRADE,
            subscription=self.subscription,
        )

        period = self.build_period(offer=upgrade_offer)

        with self.assertRaises(ValidationError):
            period.save()

    def test_offer_and_subscription_must_belong_to_same_organisation(self):
        another_organisation = self.create_organisation()

        offer = self.build_offer(
            organisation=another_organisation,
        )

        period = self.build_period(offer=offer)

        with self.assertRaises(ValidationError):
            period.save()

    def test_period_start_must_match_offer_start_date(self):
        offer = self.build_offer()

        period = self.build_period(
            offer=offer,
            period_start=date(2026, 2, 1),
        )

        with self.assertRaises(ValidationError):
            period.save()

    def test_plan_version_must_match_offer(self):
        another_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=2,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=200,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )

        offer = self.build_offer()

        period = self.build_period(
            offer=offer,
            plan_version=another_version,
        )

        with self.assertRaises(ValidationError):
            period.save()

    # --------------------------------------------------------
    # COMMERCIAL SNAPSHOT VALIDATION
    # --------------------------------------------------------

    def test_currency_must_match_offer(self):
        period = self.build_period(currency="USD")

        with self.assertRaises(ValidationError):
            period.save()

    def test_price_snapshot_must_match_offer(self):
        period = self.build_period(
            price_per_member=Decimal("6000.00"),
        )

        with self.assertRaises(ValidationError):
            period.save()

    def test_commitment_snapshot_must_match_offer(self):
        period = self.build_period(
            minimum_annual_commitment=Decimal("100000.00"),
        )

        with self.assertRaises(ValidationError):
            period.save()

    def test_minimum_members_snapshot_must_match_offer(self):
        period = self.build_period(minimum_members=5)

        with self.assertRaises(ValidationError):
            period.save()

    def test_maximum_members_snapshot_must_match_offer(self):
        period = self.build_period(maximum_members=200)

        with self.assertRaises(ValidationError):
            period.save()

    def test_contracted_fee_must_match_offer(self):
        period = self.build_period(
            contracted_annual_fee=Decimal("40000.00"),
        )

        with self.assertRaises(ValidationError):
            period.save()

    # --------------------------------------------------------
    # ANNUAL PERIOD DATE VALIDATION
    # --------------------------------------------------------

    def test_period_end_must_follow_start(self):
        period = self.build_period(
            period_end=date(2026, 1, 1),
        )

        with self.assertRaises(ValidationError):
            period.save()

    def test_period_must_cover_exactly_one_calendar_year(self):
        period = self.build_period(
            period_end=date(2026, 12, 31),
        )

        with self.assertRaises(ValidationError):
            period.save()

    def test_leap_year_period_ends_on_february_28(self):
        start_date = date(2028, 2, 29)

        offer = self.build_offer(
            proposed_start_date=start_date,
        )

        period = self.build_period(
            offer=offer,
            period_start=start_date,
            period_end=date(2029, 2, 28),
        )

        period.save()

        self.assertEqual(
            period.period_end,
            date(2029, 2, 28),
        )

    # --------------------------------------------------------
    # PERIOD NUMBERING
    # --------------------------------------------------------

    def test_first_period_must_be_numbered_one(self):
        period = self.build_period(period_number=1)
        period.save()

        self.assertEqual(period.period_number, 1)

    def test_new_period_numbers_must_be_sequential(self):
        period = self.build_period()
        period.save()

        renewal_offer = self.build_offer(
            purpose=SubscriptionOffer.Purpose.RENEWAL,
            subscription=self.subscription,
            proposed_start_date=date(2027, 1, 1),
        )

        invalid_period = self.build_period(
            offer=renewal_offer,
            period_number=3,
        )

        with self.assertRaises(ValidationError):
            invalid_period.save()

    def test_historical_period_status_can_be_updated(self):
        period = self.build_period()
        period.save()

        period.status = SubscriptionPeriod.Status.CANCELLED
        period.save()

        period.refresh_from_db()

        self.assertEqual(
            period.status,
            SubscriptionPeriod.Status.CANCELLED,
        )

    # --------------------------------------------------------
    # COMMERCIAL IMMUTABILITY
    # --------------------------------------------------------

    def test_period_commercial_terms_cannot_be_changed(self):
        period = self.build_period()
        period.save()

        period.contracted_annual_fee = Decimal("60000.00")

        with self.assertRaises(ValidationError):
            period.save()

    def test_period_currency_is_normalised(self):
        period = self.build_period(currency="ngn")
        period.save()

        self.assertEqual(period.currency, "NGN")

    # --------------------------------------------------------
    # ACTIVE PERIOD VALIDATION
    # --------------------------------------------------------

    def test_active_period_requires_activation_timestamp(self):
        period = self.build_period(
            status=SubscriptionPeriod.Status.ACTIVE,
        )

        with self.assertRaises(ValidationError):
            period.save()

    def test_subscription_cannot_have_two_active_periods(self):
        first_period = self.build_period(
            status=SubscriptionPeriod.Status.ACTIVE,
            activated_at=timezone.now(),
        )
        first_period.save()

        renewal_offer = self.build_offer(
            purpose=SubscriptionOffer.Purpose.RENEWAL,
            subscription=self.subscription,
            proposed_start_date=date(2027, 1, 1),
        )

        second_period = self.build_period(
            offer=renewal_offer,
            period_number=2,
            status=SubscriptionPeriod.Status.ACTIVE,
            activated_at=timezone.now(),
        )

        with self.assertRaises(ValidationError):
            second_period.save()

    # --------------------------------------------------------
    # GRACE PERIOD VALIDATION
    # --------------------------------------------------------

    def test_grace_expiry_must_follow_past_due_timestamp(self):
        timestamp = timezone.now()

        period = self.build_period(
            past_due_at=timestamp,
            grace_expires_at=timestamp,
        )

        with self.assertRaises(ValidationError):
            period.save()

    # --------------------------------------------------------
    # HISTORICAL PROTECTION
    # --------------------------------------------------------

    def test_subscription_period_cannot_be_deleted(self):
        period = self.build_period()
        period.save()

        with self.assertRaises(ValidationError):
            period.delete()



# ============================================================
# SUBSCRIPTION MEMBER SNAPSHOT TESTS
# ============================================================

class SubscriptionMemberSnapshotTests(TestCase):

    def setUp(self):
        unique = uuid4().hex[:12]

        self.organisation = Organisation.objects.create(
            legal_name=f"Snapshot Test Organisation {unique}",
            display_name=f"Snapshot Test {unique}",
            slug=f"snapshot-test-{unique}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )

        self.plan = SubscriptionPlan.objects.create(
            code="SNAPSHOT_TEST",
            name="Snapshot Test Plan",
        )

        self.plan_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=1,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=100,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )

        self.price = SubscriptionPrice.objects.create(
            plan_version=self.plan_version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )

        self.subscription = Subscription.objects.create(
            organisation=self.organisation,
            status=Subscription.Status.PENDING,
        )

        issued_at = timezone.now()
        offer = SubscriptionOffer.objects.create(
            organisation=self.organisation,
            offer_number=f"SNP-{uuid4().hex[:16].upper()}",
            purpose=SubscriptionOffer.Purpose.NEW,
            plan_version=self.plan_version,
            subscription_price=self.price,
            status=SubscriptionOffer.Status.ACCEPTED,
            proposed_start_date=date(2026, 1, 1),
            quoted_member_count=10,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=1,
            maximum_members=100,
            quoted_annual_fee=Decimal("50000.00"),
            quoted_charge_amount=Decimal("50000.00"),
            pricing_rule_version="1.0",
            plan_terms_snapshot={
                "plan_code": "SNAPSHOT_TEST",
                "billing_interval": "ANNUAL",
            },
            issued_at=issued_at,
            accepted_at=issued_at,
        )

        self.period = SubscriptionPeriod.objects.create(
            subscription=self.subscription,
            offer=offer,
            period_number=1,
            plan_version=self.plan_version,
            status=SubscriptionPeriod.Status.PENDING_AGREEMENT,
            period_start=date(2026, 1, 1),
            period_end=date(2027, 1, 1),
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=1,
            maximum_members=100,
            contracted_annual_fee=Decimal("50000.00"),
        )

    def build_snapshot(self, **overrides):
        data = {
            "subscription_period": self.period,
            "snapshot_date": date(2026, 1, 1),
            "billable_member_count": 10,
            "price_per_member": Decimal("5000.00"),
            "minimum_annual_commitment": Decimal("0.00"),
            "calculated_annual_fee": Decimal("50000.00"),
            "currency": "NGN",
            "calculation_rule_version": "1.0",
            "source_fingerprint": "a" * 64,
        }
        data.update(overrides)
        return SubscriptionMemberSnapshot(**data)

    def test_valid_member_snapshot_can_be_created(self):
        snapshot = self.build_snapshot()
        snapshot.save()

        self.assertEqual(snapshot.billable_member_count, 10)
        self.assertEqual(
            snapshot.calculated_annual_fee,
            Decimal("50000.00"),
        )

    def test_snapshot_has_uuid_primary_key(self):
        snapshot = self.build_snapshot()
        snapshot.save()

        self.assertEqual(
            snapshot._meta.pk.get_internal_type(),
            "UUIDField",
        )

    def test_calculation_timestamp_is_created(self):
        snapshot = self.build_snapshot()
        snapshot.save()

        self.assertIsNotNone(snapshot.calculated_at)

    def test_currency_is_normalised(self):
        snapshot = self.build_snapshot(currency=" ngn ")
        snapshot.save()

        self.assertEqual(snapshot.currency, "NGN")

    def test_snapshot_date_must_match_period_start(self):
        snapshot = self.build_snapshot(snapshot_date=date(2026, 1, 2))

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_currency_must_match_period(self):
        snapshot = self.build_snapshot(currency="USD")

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_member_price_must_match_period(self):
        snapshot = self.build_snapshot(
            price_per_member=Decimal("6000.00"),
        )

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_minimum_commitment_must_match_period(self):
        snapshot = self.build_snapshot(
            minimum_annual_commitment=Decimal("1000.00"),
        )

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_member_count_must_meet_plan_minimum(self):
        snapshot = self.build_snapshot(billable_member_count=0)

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_member_count_cannot_exceed_plan_capacity(self):
        snapshot = self.build_snapshot(billable_member_count=101)

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_annual_fee_must_match_member_count_formula(self):
        snapshot = self.build_snapshot(
            calculated_annual_fee=Decimal("40000.00"),
        )

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_annual_fee_must_match_period_contract(self):
        snapshot = self.build_snapshot(
            billable_member_count=12,
            calculated_annual_fee=Decimal("60000.00"),
        )

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_negative_member_price_is_rejected(self):
        snapshot = self.build_snapshot(
            price_per_member=Decimal("-1.00"),
        )

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_negative_commitment_is_rejected(self):
        snapshot = self.build_snapshot(
            minimum_annual_commitment=Decimal("-1.00"),
        )

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_negative_calculated_fee_is_rejected(self):
        snapshot = self.build_snapshot(
            calculated_annual_fee=Decimal("-1.00"),
        )

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_invalid_currency_is_rejected(self):
        snapshot = self.build_snapshot(currency="N1")

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_calculation_rule_version_is_required(self):
        snapshot = self.build_snapshot(calculation_rule_version="")

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_source_fingerprint_is_required(self):
        snapshot = self.build_snapshot(source_fingerprint="")

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_only_one_snapshot_can_exist_per_period(self):
        first = self.build_snapshot()
        first.save()

        duplicate = self.build_snapshot()

        with self.assertRaises(ValidationError):
            duplicate.save()

    def test_snapshot_is_immutable(self):
        snapshot = self.build_snapshot()
        snapshot.save()

        snapshot.billable_member_count = 11
        snapshot.calculated_annual_fee = Decimal("55000.00")

        with self.assertRaises(ValidationError):
            snapshot.save()

    def test_snapshot_cannot_be_deleted(self):
        snapshot = self.build_snapshot()
        snapshot.save()

        with self.assertRaises(ValidationError):
            snapshot.delete()



# ============================================================
# 10. SUBSCRIPTION CHANGE TESTS
# ============================================================

class SubscriptionChangeTests(TestCase):

    def setUp(self):
        self.organisation = Organisation.objects.create(
            legal_name=f"Change Test Organisation {uuid4().hex[:10]}",
            display_name=f"Change Test {uuid4().hex[:10]}",
            slug=f"change-test-{uuid4().hex[:12]}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )

        self.plan = SubscriptionPlan.objects.create(
            code=f"CHANGE_{uuid4().hex[:8].upper()}",
            name="Change Test Plan",
        )

        self.current_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=1,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=100,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )

        self.target_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=2,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=500,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )

        self.current_price = SubscriptionPrice.objects.create(
            plan_version=self.current_version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )

        self.target_price = SubscriptionPrice.objects.create(
            plan_version=self.target_version,
            currency="NGN",
            price_per_member=Decimal("7000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )

        self.subscription = Subscription.objects.create(
            organisation=self.organisation,
            status=Subscription.Status.ACTIVE,
            started_at=timezone.now(),
        )

        accepted_at = timezone.now()
        initial_offer = SubscriptionOffer.objects.create(
            organisation=self.organisation,
            offer_number=f"CHG-BASE-{uuid4().hex[:12].upper()}",
            purpose=SubscriptionOffer.Purpose.NEW,
            plan_version=self.current_version,
            subscription_price=self.current_price,
            status=SubscriptionOffer.Status.ACCEPTED,
            proposed_start_date=date(2026, 1, 1),
            quoted_member_count=10,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=1,
            maximum_members=100,
            quoted_annual_fee=Decimal("50000.00"),
            quoted_charge_amount=Decimal("50000.00"),
            pricing_rule_version="1.0",
            plan_terms_snapshot={"plan_code": self.plan.code},
            issued_at=accepted_at,
            accepted_at=accepted_at,
        )

        self.source_period = SubscriptionPeriod.objects.create(
            subscription=self.subscription,
            offer=initial_offer,
            period_number=1,
            plan_version=self.current_version,
            status=SubscriptionPeriod.Status.ACTIVE,
            period_start=date(2026, 1, 1),
            period_end=date(2027, 1, 1),
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=1,
            maximum_members=100,
            contracted_annual_fee=Decimal("50000.00"),
            activated_at=accepted_at,
        )

        self.upgrade_offer = self.build_upgrade_offer()

    def build_upgrade_offer(self, **overrides):
        now = timezone.now()
        data = {
            "organisation": self.organisation,
            "subscription": self.subscription,
            "offer_number": f"CHG-UP-{uuid4().hex[:12].upper()}",
            "purpose": SubscriptionOffer.Purpose.UPGRADE,
            "plan_version": self.target_version,
            "subscription_price": self.target_price,
            "status": SubscriptionOffer.Status.ACCEPTED,
            "proposed_start_date": date(2026, 7, 1),
            "quoted_member_count": 10,
            "currency": "NGN",
            "price_per_member": Decimal("7000.00"),
            "minimum_annual_commitment": Decimal("0.00"),
            "minimum_members": 1,
            "maximum_members": 500,
            "quoted_annual_fee": Decimal("70000.00"),
            "quoted_charge_amount": Decimal("10000.00"),
            "pricing_rule_version": "1.0",
            "plan_terms_snapshot": {"plan_code": self.plan.code},
            "issued_at": now,
            "accepted_at": now,
        }
        data.update(overrides)
        return SubscriptionOffer.objects.create(**data)

    def build_change(self, **overrides):
        data = {
            "subscription": self.subscription,
            "source_period": self.source_period,
            "offer": self.upgrade_offer,
            "change_type": SubscriptionChange.ChangeType.UPGRADE,
            "target_plan_version": self.target_version,
            "status": SubscriptionChange.Status.DRAFT,
            "requested_at": timezone.now(),
            "effective_date": date(2026, 7, 1),
        }
        data.update(overrides)
        return SubscriptionChange(**data)

    def test_upgrade_change_can_be_created(self):
        change = self.build_change()
        change.save()

        self.assertEqual(change.change_type, "UPGRADE")
        self.assertEqual(change.status, SubscriptionChange.Status.DRAFT)

    def test_change_has_uuid_primary_key(self):
        change = self.build_change()
        change.save()

        self.assertEqual(
            change._meta.pk.get_internal_type(),
            "UUIDField",
        )

    def test_supported_change_type_is_upgrade_only(self):
        self.assertEqual(
            SubscriptionChange.ChangeType.values,
            ["UPGRADE"],
        )

    def test_non_upgrade_change_type_is_rejected(self):
        change = self.build_change(change_type="DOWNGRADE")

        with self.assertRaises(ValidationError):
            change.save()

    def test_offer_must_be_upgrade_offer(self):
        non_upgrade_offer = SubscriptionOffer.objects.create(
            organisation=self.organisation,
            subscription=self.subscription,
            offer_number=f"CHG-RN-{uuid4().hex[:12].upper()}",
            purpose=SubscriptionOffer.Purpose.RENEWAL,
            plan_version=self.target_version,
            subscription_price=self.target_price,
            status=SubscriptionOffer.Status.ACCEPTED,
            proposed_start_date=date(2026, 7, 1),
            quoted_member_count=10,
            currency="NGN",
            price_per_member=Decimal("7000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=1,
            maximum_members=500,
            quoted_annual_fee=Decimal("70000.00"),
            quoted_charge_amount=Decimal("70000.00"),
            pricing_rule_version="1.0",
            plan_terms_snapshot={"plan_code": "CHANGE_TEST","billing_interval": "ANNUAL",},
            issued_at=timezone.now(),
            accepted_at=timezone.now(),
        )
        change = self.build_change(offer=non_upgrade_offer)

        with self.assertRaises(ValidationError):
            change.save()

    def test_offer_must_reference_selected_subscription(self):
        other_org = Organisation.objects.create(
            legal_name="Other Change Organisation",
            display_name="Other Change Organisation",
            slug=f"other-change-{uuid4().hex[:8]}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )
        other_subscription = Subscription.objects.create(
            organisation=other_org,
            status=Subscription.Status.ACTIVE,
        )
        change = self.build_change(subscription=other_subscription)

        with self.assertRaises(ValidationError):
            change.save()

    def test_source_period_must_belong_to_subscription(self):
        other_org = Organisation.objects.create(
            legal_name="Other Period Organisation",
            display_name="Other Period Organisation",
            slug=f"other-period-{uuid4().hex[:8]}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )
        other_subscription = Subscription.objects.create(
            organisation=other_org,
            status=Subscription.Status.ACTIVE,
        )
        change = self.build_change(
            subscription=other_subscription,
            source_period=self.source_period,
        )

        with self.assertRaises(ValidationError):
            change.save()

    def test_source_period_must_be_active(self):
        self.source_period.status = SubscriptionPeriod.Status.CANCELLED
        self.source_period.save()

        change = self.build_change()

        with self.assertRaises(ValidationError):
            change.save()

    def test_subscription_must_be_active(self):
        self.subscription.status = Subscription.Status.SUSPENDED
        self.subscription.save()

        change = self.build_change()

        with self.assertRaises(ValidationError):
            change.save()

    def test_target_version_must_match_offer(self):
        change = self.build_change(target_plan_version=self.current_version)

        with self.assertRaises(ValidationError):
            change.save()

    def test_target_version_must_differ_from_current_version(self):
        same_version_offer = self.build_upgrade_offer(
            plan_version=self.current_version,
            subscription_price=self.current_price,
            price_per_member=Decimal("5000.00"),
            quoted_annual_fee=Decimal("50000.00"),
            quoted_charge_amount=Decimal("0.00"),
            maximum_members=100,
        )
        change = self.build_change(
            offer=same_version_offer,
            target_plan_version=self.current_version,
        )

        with self.assertRaises(ValidationError):
            change.save()

    def test_effective_date_must_be_within_active_period(self):
        change = self.build_change(effective_date=date(2027, 1, 1))

        with self.assertRaises(ValidationError):
            change.save()

    def test_effective_date_must_match_offer(self):
        change = self.build_change(effective_date=date(2026, 8, 1))

        with self.assertRaises(ValidationError):
            change.save()

    def test_effective_date_must_be_within_target_version_dates(self):
        self.target_version.effective_from = date(2026, 8, 1)
        self.target_version.save()

        change = self.build_change(effective_date=date(2026, 7, 1))

        with self.assertRaises(ValidationError):
            change.save()

    def test_applied_change_requires_effective_date_and_timestamp(self):
        change = self.build_change()
        change.save()

        change.status = SubscriptionChange.Status.AGREEMENT_PENDING
        change.save()
        change.status = SubscriptionChange.Status.PENDING_PAYMENT
        change.save()
        change.status = SubscriptionChange.Status.APPLIED
        change.applied_at = None

        with self.assertRaises(ValidationError):
            change.save()

    def test_applied_change_can_be_saved_after_payment_stage(self):
        change = self.build_change()
        change.save()

        change.status = SubscriptionChange.Status.AGREEMENT_PENDING
        change.save()
        change.status = SubscriptionChange.Status.PENDING_PAYMENT
        change.save()
        change.status = SubscriptionChange.Status.APPLIED
        change.applied_at = timezone.now()
        change.save()

        self.assertEqual(change.status, SubscriptionChange.Status.APPLIED)

    def test_non_applied_change_cannot_have_applied_timestamp(self):
        change = self.build_change(applied_at=timezone.now())

        with self.assertRaises(ValidationError):
            change.save()

    def test_status_transition_from_draft_to_agreement_pending(self):
        change = self.build_change()
        change.save()

        change.status = SubscriptionChange.Status.AGREEMENT_PENDING
        change.save()

        self.assertEqual(
            change.status,
            SubscriptionChange.Status.AGREEMENT_PENDING,
        )

    def test_status_transition_from_agreement_pending_to_payment(self):
        change = self.build_change(
            status=SubscriptionChange.Status.AGREEMENT_PENDING,
        )
        change.save()

        change.status = SubscriptionChange.Status.PENDING_PAYMENT
        change.save()

        self.assertEqual(
            change.status,
            SubscriptionChange.Status.PENDING_PAYMENT,
        )

    def test_zero_charge_upgrade_can_apply_after_agreement(self):
        zero_charge_offer = self.build_upgrade_offer(
            quoted_charge_amount=Decimal("0.00"),
        )
        change = self.build_change(
            offer=zero_charge_offer,
            status=SubscriptionChange.Status.AGREEMENT_PENDING,
        )
        change.save()

        change.status = SubscriptionChange.Status.APPLIED
        change.applied_at = timezone.now()
        change.save()

        self.assertEqual(change.status, SubscriptionChange.Status.APPLIED)

    def test_positive_charge_cannot_skip_payment_stage(self):
        change = self.build_change(
            status=SubscriptionChange.Status.AGREEMENT_PENDING,
        )
        change.save()

        change.status = SubscriptionChange.Status.APPLIED
        change.applied_at = timezone.now()

        with self.assertRaises(ValidationError):
            change.save()

    def test_change_cannot_be_created_already_applied(self):
        change = self.build_change(
            status=SubscriptionChange.Status.APPLIED,
            applied_at=timezone.now(),
        )

        with self.assertRaises(ValidationError):
            change.save()

    def test_invalid_status_transition_is_rejected(self):
        change = self.build_change()
        change.save()

        change.status = SubscriptionChange.Status.APPLIED
        change.applied_at = timezone.now()

        with self.assertRaises(ValidationError):
            change.save()

    def test_applied_change_is_terminal(self):
        change = self.build_change()
        change.save()

        change.status = SubscriptionChange.Status.AGREEMENT_PENDING
        change.save()
        change.status = SubscriptionChange.Status.PENDING_PAYMENT
        change.save()
        change.status = SubscriptionChange.Status.APPLIED
        change.applied_at = timezone.now()
        change.save()

        change.status = SubscriptionChange.Status.CANCELLED

        with self.assertRaises(ValidationError):
            change.save()

    def test_identity_fields_are_immutable(self):
        change = self.build_change()
        change.save()

        change.target_plan_version = self.current_version

        with self.assertRaises(ValidationError):
            change.save()

    def test_effective_date_cannot_be_changed_once_set(self):
        change = self.build_change()
        change.save()

        change.effective_date = date(2026, 8, 1)

        with self.assertRaises(ValidationError):
            change.save()

    def test_change_cannot_be_deleted(self):
        change = self.build_change()
        change.save()

        with self.assertRaises(ValidationError):
            change.delete()

