from datetime import date
from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from organisations.models import Organisation
from platform_billing.models import (
    EntitlementDefinition,
    PlanEntitlement,
    Subscription,
    SubscriptionChange,
    SubscriptionEntitlement,
    SubscriptionOffer,
    SubscriptionPeriod,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)


class SubscriptionEntitlementTests(TestCase):
    """Tests for effective-dated subscription entitlement history."""

    def setUp(self):
        unique = uuid4().hex[:10].upper()
        accepted_at = timezone.now()

        self.organisation = Organisation.objects.create(
            legal_name=f"Entitlement Test Organisation {unique}",
            display_name=f"Entitlement Test {unique}",
            slug=f"entitlement-test-{unique.lower()}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )

        self.plan = SubscriptionPlan.objects.create(
            code=f"ENTITLEMENT_{unique}",
            name="Entitlement Test Plan",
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
            started_at=accepted_at,
        )

        initial_offer = SubscriptionOffer.objects.create(
            organisation=self.organisation,
            offer_number=f"ENT-BASE-{uuid4().hex[:12].upper()}",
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

        self.period = SubscriptionPeriod.objects.create(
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

        self.definition = EntitlementDefinition.objects.create(
            key=f"CUSTOM_EMAIL_{unique}",
            name="Custom email domain",
            value_type=EntitlementDefinition.ValueType.BOOLEAN,
            description="Whether the organisation can use a custom email domain.",
        )

        self.current_plan_entitlement = PlanEntitlement.objects.create(
            plan_version=self.current_version,
            entitlement_definition=self.definition,
            value=False,
        )
        self.target_plan_entitlement = PlanEntitlement.objects.create(
            plan_version=self.target_version,
            entitlement_definition=self.definition,
            value=True,
        )

        self.effective_date = date(2026, 7, 1)
        self.upgrade_offer = SubscriptionOffer.objects.create(
            organisation=self.organisation,
            subscription=self.subscription,
            offer_number=f"ENT-UP-{uuid4().hex[:12].upper()}",
            purpose=SubscriptionOffer.Purpose.UPGRADE,
            plan_version=self.target_version,
            subscription_price=self.target_price,
            status=SubscriptionOffer.Status.ACCEPTED,
            proposed_start_date=self.effective_date,
            quoted_member_count=10,
            currency="NGN",
            price_per_member=Decimal("7000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=1,
            maximum_members=500,
            quoted_annual_fee=Decimal("70000.00"),
            quoted_charge_amount=Decimal("10082.19"),
            pricing_rule_version="1.0",
            plan_terms_snapshot={"plan_code": self.plan.code},
            issued_at=accepted_at,
            accepted_at=accepted_at,
        )

        self.change = SubscriptionChange.objects.create(
            subscription=self.subscription,
            source_period=self.period,
            offer=self.upgrade_offer,
            change_type=SubscriptionChange.ChangeType.UPGRADE,
            target_plan_version=self.target_version,
            status=SubscriptionChange.Status.DRAFT,
            requested_at=accepted_at,
            effective_date=self.effective_date,
        )

    def build_entitlement(self, **overrides):
        data = {
            "subscription_period": self.period,
            "plan_version": self.current_version,
            "entitlement_definition": self.definition,
            "source_subscription_change": None,
            "value": False,
            "effective_from": self.period.period_start,
            "effective_to": None,
        }
        data.update(overrides)
        return SubscriptionEntitlement(**data)

    def apply_upgrade(self):
        """Move the positive-charge upgrade through its permitted states."""
        self.change.status = SubscriptionChange.Status.AGREEMENT_PENDING
        self.change.save()

        self.change.status = SubscriptionChange.Status.PENDING_PAYMENT
        self.change.save()

        self.change.status = SubscriptionChange.Status.APPLIED
        self.change.applied_at = timezone.now()
        self.change.save()
        self.change.refresh_from_db()
        return self.change

    def build_upgrade_entitlement(self, **overrides):
        data = {
            "subscription_period": self.period,
            "plan_version": self.target_version,
            "entitlement_definition": self.definition,
            "source_subscription_change": self.change,
            "value": True,
            "effective_from": self.effective_date,
            "effective_to": None,
        }
        data.update(overrides)
        return SubscriptionEntitlement(**data)

    def test_valid_initial_entitlement_can_be_created(self):
        entitlement = self.build_entitlement()
        entitlement.save()

        self.assertEqual(entitlement.plan_version, self.current_version)
        self.assertEqual(entitlement.value, False)
        self.assertIsNone(entitlement.source_subscription_change)

    def test_entitlement_has_uuid_primary_key(self):
        entitlement = self.build_entitlement()
        entitlement.save()

        self.assertEqual(entitlement._meta.pk.get_internal_type(), "UUIDField")

    def test_initial_entitlement_must_use_original_period_plan_version(self):
        entitlement = self.build_entitlement(
            plan_version=self.target_version,
            value=True,
        )

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_initial_entitlement_must_start_on_period_start(self):
        entitlement = self.build_entitlement(
            effective_from=date(2026, 1, 2),
        )

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_entitlement_start_must_be_before_period_end(self):
        entitlement = self.build_entitlement(
            effective_from=self.period.period_end,
        )

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_entitlement_end_must_be_later_than_start(self):
        entitlement = self.build_entitlement(
            effective_to=self.period.period_start,
        )

        with self.assertRaises(ValidationError):
            entitlement.clean()

    def test_entitlement_end_cannot_exceed_period_end(self):
        entitlement = self.build_entitlement(
            effective_to=date(2027, 1, 2),
        )

        with self.assertRaises(ValidationError):
            entitlement.clean()

    def test_new_entitlement_must_start_open_ended(self):
        entitlement = self.build_entitlement(
            effective_to=date(2026, 12, 31),
        )

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_entitlement_value_must_match_plan_configuration(self):
        entitlement = self.build_entitlement(value=True)

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_entitlement_requires_a_configured_plan_definition(self):
        other_definition = EntitlementDefinition.objects.create(
            key=f"UNCONFIGURED_{uuid4().hex[:8].upper()}",
            name="Unconfigured capability",
            value_type=EntitlementDefinition.ValueType.BOOLEAN,
        )
        entitlement = self.build_entitlement(
            entitlement_definition=other_definition,
        )

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_upgrade_entitlement_requires_applied_change(self):
        entitlement = self.build_upgrade_entitlement()

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_valid_upgrade_entitlement_can_be_created_after_applied_change(self):
        self.apply_upgrade()
        entitlement = self.build_upgrade_entitlement()
        entitlement.save()

        self.assertEqual(entitlement.source_subscription_change, self.change)
        self.assertEqual(entitlement.effective_from, self.effective_date)
        self.assertEqual(entitlement.plan_version, self.target_version)

    def test_upgrade_entitlement_must_start_on_change_effective_date(self):
        self.apply_upgrade()
        entitlement = self.build_upgrade_entitlement(
            effective_from=date(2026, 7, 2),
        )

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_upgrade_entitlement_must_use_change_target_plan_version(self):
        self.apply_upgrade()
        entitlement = self.build_upgrade_entitlement(
            plan_version=self.current_version,
            value=False,
        )

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_old_entitlement_can_be_closed_at_applied_upgrade_date(self):
        old_entitlement = self.build_entitlement()
        old_entitlement.save()
        self.apply_upgrade()

        old_entitlement.effective_to = self.effective_date
        old_entitlement.save()

        self.assertEqual(
            SubscriptionEntitlement.objects.get(pk=old_entitlement.pk).effective_to,
            self.effective_date,
        )

    def test_old_entitlement_cannot_be_closed_without_applied_upgrade(self):
        old_entitlement = self.build_entitlement()
        old_entitlement.save()
        old_entitlement.effective_to = self.effective_date

        with self.assertRaises(ValidationError):
            old_entitlement.save()

    def test_old_and_replacement_entitlements_can_be_adjacent_without_overlap(self):
        old_entitlement = self.build_entitlement()
        old_entitlement.save()
        self.apply_upgrade()

        old_entitlement.effective_to = self.effective_date
        old_entitlement.save()

        replacement = self.build_upgrade_entitlement()
        replacement.save()

        self.assertEqual(
            SubscriptionEntitlement.objects.filter(
                subscription_period=self.period,
                entitlement_definition=self.definition,
            ).count(),
            2,
        )

    def test_entitlements_for_same_period_and_definition_cannot_overlap(self):
        self.build_entitlement().save()
        duplicate = self.build_entitlement()

        with self.assertRaises(ValidationError):
            duplicate.save()

    def test_historical_entitlement_value_is_immutable(self):
        entitlement = self.build_entitlement()
        entitlement.save()
        entitlement.value = True

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_historical_entitlement_identity_is_immutable(self):
        entitlement = self.build_entitlement()
        entitlement.save()
        entitlement.plan_version = self.target_version

        with self.assertRaises(ValidationError):
            entitlement.save()

    def test_entitlement_cannot_be_deleted(self):
        entitlement = self.build_entitlement()
        entitlement.save()

        with self.assertRaises(ValidationError):
            entitlement.delete()

    def test_database_exclusion_constraint_rejects_bulk_overlap(self):
        first = self.build_entitlement()
        first.save()

        overlapping = self.build_entitlement(
            effective_from=date(2026, 2, 1),
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                SubscriptionEntitlement.objects.bulk_create([overlapping])
