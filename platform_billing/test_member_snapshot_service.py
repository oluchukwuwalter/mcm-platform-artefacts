from datetime import date
from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from organisations.models import Organisation
from platform_billing.models import (
    Subscription,
    SubscriptionMemberSnapshot,
    SubscriptionOffer,
    SubscriptionPeriod,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)
from platform_billing.services.member_snapshot import (
    create_subscription_member_snapshot,
)
from platform_billing.services.testing import StaticBillableMemberCountAdapter


class SubscriptionMemberSnapshotServiceTests(TestCase):
    def setUp(self):
        unique = uuid4().hex[:12]
        self.organisation = Organisation.objects.create(
            legal_name=f"Snapshot Service Organisation {unique}",
            display_name=f"Snapshot Service {unique}",
            slug=f"snapshot-service-{unique}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )
        self.plan = SubscriptionPlan.objects.create(
            code=f"SNAP_{unique[:8].upper()}",
            name="Snapshot Service Plan",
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
        accepted_at = timezone.now()
        self.offer = SubscriptionOffer.objects.create(
            organisation=self.organisation,
            subscription=None,
            offer_number=f"SNAP-{uuid4().hex[:16].upper()}",
            purpose=SubscriptionOffer.Purpose.NEW,
            plan_version=self.plan_version,
            subscription_price=self.price,
            status=SubscriptionOffer.Status.ACCEPTED,
            proposed_start_date=date(2026, 11, 10),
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
                "plan_code": self.plan.code,
                "billing_interval": "ANNUAL",
            },
            issued_at=accepted_at,
            accepted_at=accepted_at,
        )
        self.period = SubscriptionPeriod.objects.create(
            subscription=self.subscription,
            offer=self.offer,
            period_number=1,
            plan_version=self.plan_version,
            status=SubscriptionPeriod.Status.PENDING_AGREEMENT,
            period_start=date(2026, 11, 10),
            period_end=date(2027, 11, 10),
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=1,
            maximum_members=100,
            contracted_annual_fee=Decimal("50000.00"),
        )

    def test_creates_snapshot_from_adapter_and_pricing_service(self):
        adapter = StaticBillableMemberCountAdapter(
            10,
            source_fingerprint="membership-v1:organisation-snapshot-001",
        )

        snapshot = create_subscription_member_snapshot(
            subscription_period_id=self.period.pk,
            adapter=adapter,
        )

        self.assertIsInstance(snapshot, SubscriptionMemberSnapshot)
        self.assertEqual(snapshot.subscription_period_id, self.period.pk)
        self.assertEqual(snapshot.snapshot_date, date(2026, 11, 10))
        self.assertEqual(snapshot.billable_member_count, 10)
        self.assertEqual(snapshot.price_per_member, Decimal("5000.00"))
        self.assertEqual(snapshot.minimum_annual_commitment, Decimal("0.00"))
        self.assertEqual(snapshot.calculated_annual_fee, Decimal("50000.00"))
        self.assertEqual(snapshot.currency, "NGN")
        self.assertEqual(snapshot.calculation_rule_version, "1.0")
        self.assertEqual(
            snapshot.source_fingerprint,
            "membership-v1:organisation-snapshot-001",
        )

    def test_passes_period_organisation_and_start_date_to_adapter(self):
        adapter = StaticBillableMemberCountAdapter(10)

        create_subscription_member_snapshot(
            subscription_period_id=self.period.pk,
            adapter=adapter,
        )

        self.assertEqual(adapter.calls, [{
            "organisation_id": self.organisation.pk,
            "snapshot_date": self.period.period_start,
        }])

    def test_rejects_live_count_different_from_accepted_offer_quote(self):
        adapter = StaticBillableMemberCountAdapter(11)

        with self.assertRaises(ValidationError) as context:
            create_subscription_member_snapshot(
                subscription_period_id=self.period.pk,
                adapter=adapter,
            )

        self.assertIn("billable_member_count", context.exception.message_dict)
        self.assertFalse(
            SubscriptionMemberSnapshot.objects.filter(
                subscription_period=self.period
            ).exists()
        )

    def test_does_not_create_snapshot_when_live_count_is_below_quote(self):
        adapter = StaticBillableMemberCountAdapter(9)

        with self.assertRaises(ValidationError):
            create_subscription_member_snapshot(
                subscription_period_id=self.period.pk,
                adapter=adapter,
            )

        self.assertEqual(SubscriptionMemberSnapshot.objects.count(), 0)

    def test_returns_existing_snapshot_without_requerying_adapter(self):
        first_adapter = StaticBillableMemberCountAdapter(10)
        first = create_subscription_member_snapshot(
            subscription_period_id=self.period.pk,
            adapter=first_adapter,
        )

        second_adapter = StaticBillableMemberCountAdapter(99)
        second = create_subscription_member_snapshot(
            subscription_period_id=self.period.pk,
            adapter=second_adapter,
        )

        self.assertEqual(second.pk, first.pk)
        self.assertEqual(second.billable_member_count, 10)
        self.assertEqual(second_adapter.calls, [])
        self.assertEqual(SubscriptionMemberSnapshot.objects.count(), 1)

    def test_rejects_non_uuid_period_identifier(self):
        adapter = StaticBillableMemberCountAdapter(10)

        with self.assertRaises(ValidationError):
            create_subscription_member_snapshot(
                subscription_period_id="not-a-uuid",
                adapter=adapter,
            )

    def test_rejects_unknown_period_identifier(self):
        adapter = StaticBillableMemberCountAdapter(10)

        with self.assertRaises(SubscriptionPeriod.DoesNotExist):
            create_subscription_member_snapshot(
                subscription_period_id=uuid4(),
                adapter=adapter,
            )

    def test_does_not_snapshot_a_live_count_above_plan_capacity(self):
        adapter = StaticBillableMemberCountAdapter(101)

        with self.assertRaises(ValidationError):
            create_subscription_member_snapshot(
                subscription_period_id=self.period.pk,
                adapter=adapter,
            )

        # The live count also differs from the immutable quoted count, so
        # reconciliation stops before a snapshot can be persisted.
        self.assertFalse(
            SubscriptionMemberSnapshot.objects.filter(
                subscription_period=self.period
            ).exists()
        )
