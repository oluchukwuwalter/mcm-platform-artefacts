from datetime import date
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.core.exceptions import ValidationError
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
from platform_billing.services.entitlement_service import (
    apply_subscription_change_entitlements,
    create_initial_subscription_entitlements,
)


class SubscriptionEntitlementLifecycleServiceTests(TestCase):
    def setUp(self):
        unique = uuid4().hex[:10].upper()
        self.organisation = Organisation.objects.create(
            legal_name=f"Entitlement Service Organisation {unique}",
            display_name=f"Entitlement Service {unique}",
            slug=f"entitlement-service-{unique.lower()}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )

        self.plan = SubscriptionPlan.objects.create(
            code=f"ENTSVC_{unique}",
            name="Entitlement Service Test Plan",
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

        accepted_at = timezone.now()
        self.subscription = Subscription.objects.create(
            organisation=self.organisation,
            status=Subscription.Status.ACTIVE,
            started_at=accepted_at,
        )

        initial_offer = SubscriptionOffer.objects.create(
            organisation=self.organisation,
            offer_number=f"ES-BASE-{uuid4().hex[:12].upper()}",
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

        self.effective_date = date(2026, 7, 1)
        self.upgrade_offer = SubscriptionOffer.objects.create(
            organisation=self.organisation,
            subscription=self.subscription,
            offer_number=f"ES-UP-{uuid4().hex[:12].upper()}",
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

        self.web_access = EntitlementDefinition.objects.create(
            key=f"WEB_ACCESS_{unique}",
            name="Web access",
            value_type=EntitlementDefinition.ValueType.BOOLEAN,
        )
        self.member_limit = EntitlementDefinition.objects.create(
            key=f"MEMBER_LIMIT_{unique}",
            name="Member limit",
            value_type=EntitlementDefinition.ValueType.INTEGER,
        )
        self.advanced_reports = EntitlementDefinition.objects.create(
            key=f"ADV_REPORTS_{unique}",
            name="Advanced reports",
            value_type=EntitlementDefinition.ValueType.BOOLEAN,
        )

    def configure_current_entitlements(self):
        PlanEntitlement.objects.create(
            plan_version=self.current_version,
            entitlement_definition=self.web_access,
            value=True,
        )
        PlanEntitlement.objects.create(
            plan_version=self.current_version,
            entitlement_definition=self.member_limit,
            value=100,
        )

    def configure_target_entitlements(self, *, include_advanced=True):
        PlanEntitlement.objects.create(
            plan_version=self.target_version,
            entitlement_definition=self.web_access,
            value=True,
        )
        PlanEntitlement.objects.create(
            plan_version=self.target_version,
            entitlement_definition=self.member_limit,
            value=500,
        )
        if include_advanced:
            PlanEntitlement.objects.create(
                plan_version=self.target_version,
                entitlement_definition=self.advanced_reports,
                value=True,
            )

    def mark_change_applied(self):
        self.change.status = SubscriptionChange.Status.AGREEMENT_PENDING
        self.change.save()
        self.change.status = SubscriptionChange.Status.PENDING_PAYMENT
        self.change.save()
        self.change.status = SubscriptionChange.Status.APPLIED
        self.change.applied_at = timezone.now()
        self.change.save()
        self.change.refresh_from_db()

    def test_initial_entitlements_are_copied_from_original_plan_version(self):
        self.configure_current_entitlements()

        rows = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {row.entitlement_definition_id: row.value for row in rows},
            {
                self.web_access.pk: True,
                self.member_limit.pk: 100,
            },
        )
        self.assertTrue(all(row.plan_version_id == self.current_version.pk for row in rows))
        self.assertTrue(all(row.source_subscription_change_id is None for row in rows))
        self.assertTrue(all(row.effective_from == self.period.period_start for row in rows))
        self.assertTrue(all(row.effective_to is None for row in rows))

    def test_initial_entitlement_creation_is_idempotent(self):
        self.configure_current_entitlements()

        first = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        second = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )

        self.assertEqual([row.pk for row in first], [row.pk for row in second])
        self.assertEqual(
            SubscriptionEntitlement.objects.filter(
                subscription_period=self.period
            ).count(),
            2,
        )

    def test_initial_snapshot_remains_idempotent_after_a_later_upgrade(self):
        self.configure_current_entitlements()
        self.configure_target_entitlements()
        first = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        self.mark_change_applied()
        apply_subscription_change_entitlements(
            subscription_change_id=self.change.pk
        )

        repeated = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )

        self.assertEqual([row.pk for row in first], [row.pk for row in repeated])
        self.assertTrue(all(row.effective_to == self.effective_date for row in repeated))

    def test_empty_commencement_snapshot_remains_valid_after_upgrade(self):
        PlanEntitlement.objects.create(
            plan_version=self.target_version,
            entitlement_definition=self.advanced_reports,
            value=True,
        )
        initial = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        self.mark_change_applied()
        target = apply_subscription_change_entitlements(
            subscription_change_id=self.change.pk
        )
        repeated = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )

        self.assertEqual(initial, [])
        self.assertEqual(len(target), 1)
        self.assertEqual(repeated, [])

    def test_initial_entitlement_service_rejects_invalid_uuid(self):
        with self.assertRaises(ValidationError):
            create_initial_subscription_entitlements(
                subscription_period_id="not-a-uuid"
            )

    def test_initial_entitlement_service_rejects_partial_existing_snapshot(self):
        self.configure_current_entitlements()
        SubscriptionEntitlement.objects.create(
            subscription_period=self.period,
            plan_version=self.current_version,
            entitlement_definition=self.web_access,
            value=True,
            effective_from=self.period.period_start,
        )

        with self.assertRaises(ValidationError):
            create_initial_subscription_entitlements(
                subscription_period_id=self.period.pk
            )

    def test_empty_initial_entitlement_set_is_repeatable(self):
        first = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        second = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )

        self.assertEqual(first, [])
        self.assertEqual(second, [])

    def test_upgrade_requires_applied_subscription_change(self):
        self.configure_current_entitlements()

        with self.assertRaises(ValidationError):
            apply_subscription_change_entitlements(
                subscription_change_id=self.change.pk
            )

    def test_upgrade_rejects_invalid_uuid(self):
        with self.assertRaises(ValidationError):
            apply_subscription_change_entitlements(
                subscription_change_id="not-a-uuid"
            )

    def test_upgrade_requires_commencement_entitlements_to_exist(self):
        self.configure_current_entitlements()
        self.configure_target_entitlements()
        self.mark_change_applied()

        with self.assertRaises(ValidationError):
            apply_subscription_change_entitlements(
                subscription_change_id=self.change.pk
            )

    def test_applied_upgrade_closes_old_and_creates_target_entitlements(self):
        self.configure_current_entitlements()
        self.configure_target_entitlements()
        old_rows = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        self.mark_change_applied()

        new_rows = apply_subscription_change_entitlements(
            subscription_change_id=self.change.pk
        )

        self.assertEqual(len(old_rows), 2)
        self.assertEqual(len(new_rows), 3)
        for old_row in old_rows:
            old_row.refresh_from_db()
            self.assertEqual(old_row.effective_to, self.effective_date)
        self.assertEqual(
            {row.entitlement_definition_id: row.value for row in new_rows},
            {
                self.web_access.pk: True,
                self.member_limit.pk: 500,
                self.advanced_reports.pk: True,
            },
        )
        self.assertTrue(all(row.plan_version_id == self.target_version.pk for row in new_rows))
        self.assertTrue(all(row.source_subscription_change_id == self.change.pk for row in new_rows))
        self.assertTrue(all(row.effective_from == self.effective_date for row in new_rows))
        self.assertTrue(all(row.effective_to is None for row in new_rows))

    def test_applied_upgrade_is_idempotent(self):
        self.configure_current_entitlements()
        self.configure_target_entitlements()
        create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        self.mark_change_applied()

        first = apply_subscription_change_entitlements(
            subscription_change_id=self.change.pk
        )
        second = apply_subscription_change_entitlements(
            subscription_change_id=self.change.pk
        )

        self.assertEqual([row.pk for row in first], [row.pk for row in second])
        self.assertEqual(
            SubscriptionEntitlement.objects.filter(
                subscription_period=self.period
            ).count(),
            5,
        )

    def test_upgrade_can_remove_entitlements_in_target_plan(self):
        self.configure_current_entitlements()
        PlanEntitlement.objects.create(
            plan_version=self.target_version,
            entitlement_definition=self.web_access,
            value=True,
        )
        create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        self.mark_change_applied()

        new_rows = apply_subscription_change_entitlements(
            subscription_change_id=self.change.pk
        )

        self.assertEqual(len(new_rows), 1)
        self.assertEqual(new_rows[0].entitlement_definition_id, self.web_access.pk)
        self.assertEqual(
            SubscriptionEntitlement.objects.filter(
                subscription_period=self.period,
                effective_to=self.effective_date,
            ).count(),
            2,
        )

    def test_upgrade_to_plan_with_no_entitlements_is_idempotent(self):
        self.configure_current_entitlements()
        create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        self.mark_change_applied()

        first = apply_subscription_change_entitlements(
            subscription_change_id=self.change.pk
        )
        second = apply_subscription_change_entitlements(
            subscription_change_id=self.change.pk
        )

        self.assertEqual(first, [])
        self.assertEqual(second, [])
        self.assertEqual(
            SubscriptionEntitlement.objects.filter(
                subscription_period=self.period,
                effective_to=self.effective_date,
            ).count(),
            2,
        )
        self.assertFalse(
            SubscriptionEntitlement.objects.filter(
                subscription_period=self.period,
                effective_to__isnull=True,
            ).exists()
        )

    def test_upgrade_transition_is_atomic_when_replacement_creation_fails(self):
        self.configure_current_entitlements()
        self.configure_target_entitlements()
        old_rows = create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        self.mark_change_applied()
        original_save = SubscriptionEntitlement.save

        def fail_new_upgrade_record(instance, *args, **kwargs):
            if instance._state.adding and instance.source_subscription_change_id:
                raise RuntimeError("Simulated replacement write failure")
            return original_save(instance, *args, **kwargs)

        with patch.object(
            SubscriptionEntitlement,
            "save",
            new=fail_new_upgrade_record,
        ):
            with self.assertRaises(RuntimeError):
                apply_subscription_change_entitlements(
                    subscription_change_id=self.change.pk
                )

        for old_row in old_rows:
            old_row.refresh_from_db()
            self.assertIsNone(old_row.effective_to)
        self.assertFalse(
            SubscriptionEntitlement.objects.filter(
                source_subscription_change=self.change
            ).exists()
        )

    def test_upgrade_rejects_open_entitlement_set_from_wrong_plan_version(self):
        self.configure_current_entitlements()
        self.configure_target_entitlements()
        self.mark_change_applied()

        with self.assertRaises(ValidationError):
            apply_subscription_change_entitlements(
                subscription_change_id=self.change.pk
            )

    def test_upgrade_service_returns_target_records_only(self):
        self.configure_current_entitlements()
        self.configure_target_entitlements()
        create_initial_subscription_entitlements(
            subscription_period_id=self.period.pk
        )
        self.mark_change_applied()

        result = apply_subscription_change_entitlements(
            subscription_change_id=self.change.pk
        )

        self.assertTrue(
            all(row.source_subscription_change_id == self.change.pk for row in result)
        )
        self.assertFalse(
            any(row.source_subscription_change_id is None for row in result)
        )
