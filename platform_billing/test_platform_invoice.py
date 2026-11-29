"""Tests for platform invoice headers, lines, tax snapshots and invariants."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from organisations.models import Organisation
from platform_billing.models import (
    PlatformInvoice,
    PlatformInvoiceLine,
    PlatformInvoiceTaxLine,
    PlatformTaxPolicyVersion,
    PlatformTaxRule,
    Subscription,
    SubscriptionChange,
    SubscriptionChangeSnapshot,
    SubscriptionOffer,
    SubscriptionPeriod,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)


class PlatformInvoiceModelTests(TestCase):
    def setUp(self):
        token = uuid4().hex[:10].upper()
        self.token = token
        self.User = get_user_model()

        self.organisation = Organisation.objects.create(
            legal_name=f"Platform Invoice Organisation {token}",
            display_name=f"Platform Invoice {token}",
            slug=f"platform-invoice-{token.lower()}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )

        self.plan = SubscriptionPlan.objects.create(
            code=f"INVOICE_{token}",
            name="Platform Invoice Test Plan",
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

        self.user = self.User.objects.create(
            email=f"invoice-creator-{token.lower()}@example.com",
            is_active=True,
        )
        self.reviewer = self.User.objects.create(
            email=f"invoice-reviewer-{token.lower()}@example.com",
            is_active=True,
        )

        self.accepted_at = timezone.now()
        self.subscription = Subscription.objects.create(
            organisation=self.organisation,
            status=Subscription.Status.ACTIVE,
            started_at=self.accepted_at,
        )

        self.new_offer = self.make_offer(
            purpose=SubscriptionOffer.Purpose.NEW,
            plan_version=self.current_version,
            price=self.current_price,
            subscription=None,
            offer_prefix="NEW",
            proposed_start_date=date(2026, 1, 1),
            price_per_member=Decimal("5000.00"),
            maximum_members=100,
            annual_fee=Decimal("50000.00"),
            charge_amount=Decimal("50000.00"),
        )

        self.period = SubscriptionPeriod.objects.create(
            subscription=self.subscription,
            offer=self.new_offer,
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
            activated_at=self.accepted_at,
        )

    def make_offer(
        self,
        *,
        purpose,
        plan_version,
        price,
        subscription,
        offer_prefix,
        proposed_start_date,
        price_per_member,
        maximum_members,
        annual_fee,
        charge_amount,
    ):
        return SubscriptionOffer.objects.create(
            organisation=self.organisation,
            subscription=subscription,
            offer_number=f"PI-{offer_prefix}-{uuid4().hex[:12].upper()}",
            purpose=purpose,
            plan_version=plan_version,
            subscription_price=price,
            status=SubscriptionOffer.Status.ACCEPTED,
            proposed_start_date=proposed_start_date,
            quoted_member_count=10,
            currency="NGN",
            price_per_member=price_per_member,
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=1,
            maximum_members=maximum_members,
            quoted_annual_fee=annual_fee,
            quoted_charge_amount=charge_amount,
            pricing_rule_version="1.0",
            plan_terms_snapshot={"plan_code": self.plan.code},
            issued_at=self.accepted_at,
            accepted_at=self.accepted_at,
        )

    def build_invoice(self, **overrides):
        """Build a DRAFT header; source details are attached to invoice lines."""
        overrides.pop("offer", None)
        selected_change = overrides.pop("subscription_change", None)
        selected_period = overrides.pop("subscription_period", self.period)
        if selected_change is not None and selected_period is None:
            selected_period = selected_change.source_period

        if "tax_amount" in overrides:
            overrides.setdefault("tax_total", overrides.pop("tax_amount"))
            overrides.pop("tax_amount", None)
        if "total_amount" in overrides:
            overrides.setdefault("total", overrides.pop("total_amount"))
            overrides.pop("total_amount", None)

        explicit_total = "total" in overrides
        data = {
            "organisation": self.organisation,
            "subscription": self.subscription,
            "subscription_period": selected_period,
            "invoice_number": f"INV-{self.token}-{uuid4().hex[:8].upper()}",
            "purpose": PlatformInvoice.Purpose.NEW_SUBSCRIPTION,
            "currency": "NGN",
            "subtotal": Decimal("50000.00"),
            "discount_total": Decimal("0.00"),
            "tax_total": Decimal("0.00"),
            "total": Decimal("50000.00"),
            "status": PlatformInvoice.Status.DRAFT,
            "created_by": self.user,
        }
        data.update(overrides)
        if not explicit_total:
            data["total"] = (
                data["subtotal"] - data["discount_total"] + data["tax_total"]
            )
        return PlatformInvoice(**data)

    def build_invoice_line(
        self,
        invoice,
        *,
        period=None,
        change=None,
        subtotal=None,
        discount=None,
        tax=None,
        description="Annual subscription charge",
    ):
        # Ordinary subscription and renewal lines inherit the period from
        # the invoice header unless a test explicitly supplies another period.
        # Upgrade lines instead reference the SubscriptionChange.
        if change is None and period is None:
            period = invoice.subscription_period

        subtotal = invoice.subtotal if subtotal is None else subtotal
        discount = invoice.discount_total if discount is None else discount
        tax = invoice.tax_total if tax is None else tax
        return PlatformInvoiceLine(
            invoice=invoice,
            subscription_period=period if change is None else None,
            subscription_change=change,
            description=description,
            quantity=Decimal("1.00"),
            unit_amount=subtotal,
            line_subtotal=subtotal,
            discount_amount=discount,
            tax_amount=tax,
            line_total=subtotal - discount + tax,
        )

    def save_period_line(self, invoice, **line_overrides):
        invoice.save()
        line = self.build_invoice_line(invoice, **line_overrides)
        line.save()
        return line

    def issue_invoice(self, invoice, *, due_in_days=30):
        """Issue an invoice after its lines and any tax snapshots exist."""
        invoice.status = PlatformInvoice.Status.ISSUED
        invoice.issued_at = timezone.now()
        invoice.due_at = invoice.issued_at + timedelta(days=due_in_days)
        invoice.save()
        return invoice

    def build_renewal_period(self):
        renewal_offer = self.make_offer(
            purpose=SubscriptionOffer.Purpose.RENEWAL,
            plan_version=self.current_version,
            price=self.current_price,
            subscription=self.subscription,
            offer_prefix="RENEWAL",
            proposed_start_date=date(2027, 1, 1),
            price_per_member=Decimal("5000.00"),
            maximum_members=100,
            annual_fee=Decimal("50000.00"),
            charge_amount=Decimal("50000.00"),
        )
        renewal_period = SubscriptionPeriod.objects.create(
            subscription=self.subscription,
            offer=renewal_offer,
            period_number=2,
            plan_version=self.current_version,
            status=SubscriptionPeriod.Status.PENDING_AGREEMENT,
            period_start=date(2027, 1, 1),
            period_end=date(2028, 1, 1),
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            minimum_members=1,
            maximum_members=100,
            contracted_annual_fee=Decimal("50000.00"),
        )
        return renewal_offer, renewal_period

    def build_upgrade_change(self, *, create_snapshot=True, charge="10082.19"):
        charge_amount = Decimal(charge)
        upgrade_offer = self.make_offer(
            purpose=SubscriptionOffer.Purpose.UPGRADE,
            plan_version=self.target_version,
            price=self.target_price,
            subscription=self.subscription,
            offer_prefix="UPGRADE",
            proposed_start_date=date(2026, 7, 1),
            price_per_member=Decimal("7000.00"),
            maximum_members=500,
            annual_fee=Decimal("70000.00"),
            charge_amount=charge_amount,
        )
        change = SubscriptionChange.objects.create(
            subscription=self.subscription,
            source_period=self.period,
            offer=upgrade_offer,
            change_type=SubscriptionChange.ChangeType.UPGRADE,
            target_plan_version=self.target_version,
            status=SubscriptionChange.Status.DRAFT,
            requested_at=self.accepted_at,
            effective_date=date(2026, 7, 1),
        )
        if create_snapshot:
            snapshot = SubscriptionChangeSnapshot(
                subscription_change=change,
                snapshot_date=date(2026, 7, 1),
                billable_member_count=10,
                current_annualised_fee=Decimal("50000.00"),
                target_annual_fee=Decimal("70000.00"),
                annual_fee_difference=Decimal("20000.00"),
                remaining_days=184,
                total_period_days=365,
                prorated_upgrade_charge=charge_amount,
                currency="NGN",
                calculation_rule_version="1.0",
                source_fingerprint="c" * 64,
            )
            snapshot.save()
        return upgrade_offer, change

    def create_published_tax_rule(self):
        policy = PlatformTaxPolicyVersion.objects.create(
            code=f"TAX-{self.token}",
            version_number=1,
            jurisdiction_code="NG",
            status=PlatformTaxPolicyVersion.Status.DRAFT,
            effective_from=date(2026, 1, 1),
        )
        rule = PlatformTaxRule.objects.create(
            tax_policy_version=policy,
            tax_type_code="VAT",
            service_classification_code="PLATFORM_SUBSCRIPTION",
            tax_treatment_code="STANDARD",
            tax_rate=Decimal("0.150000"),
            is_tax_inclusive=False,
            is_active=True,
        )
        policy.status = PlatformTaxPolicyVersion.Status.PUBLISHED
        policy.approval_reference = f"APPROVAL-{self.token}"
        policy.approved_by = self.reviewer
        policy.approved_at = timezone.now()
        policy.save()
        return policy, rule

    def add_tax_snapshot(self, invoice, invoice_line, tax_rule, tax_amount):
        tax_line = PlatformInvoiceTaxLine(
            invoice=invoice,
            invoice_line=invoice_line,
            tax_rule=tax_rule,
            tax_type_code="VAT",
            tax_jurisdiction="NG",
            tax_rate=Decimal("0.150000"),
            taxable_amount=Decimal("50000.00"),
            tax_amount=tax_amount,
            is_tax_inclusive=False,
            calculation_policy_version="1.0",
        )
        tax_line.save()
        return tax_line

    def test_valid_new_subscription_invoice_can_be_created(self):
        invoice = self.build_invoice()
        self.save_period_line(invoice)
        self.assertIsNotNone(invoice.pk)
        self.assertEqual(invoice.status, PlatformInvoice.Status.DRAFT)
        self.assertEqual(invoice.total, Decimal("50000.00"))
        self.assertEqual(invoice.lines.count(), 1)

    def test_invoice_has_uuid_primary_key(self):
        invoice = self.build_invoice()
        invoice.save()
        self.assertEqual(invoice._meta.pk.get_internal_type(), "UUIDField")

    def test_invoice_number_must_be_unique(self):
        first = self.build_invoice()
        first.save()
        duplicate = self.build_invoice(invoice_number=first.invoice_number)
        with self.assertRaises(ValidationError):
            duplicate.save()

    def test_invoice_currency_is_normalised(self):
        invoice = self.build_invoice(currency=" ngn ")
        invoice.save()
        self.assertEqual(invoice.currency, "NGN")

    def test_new_invoice_must_match_period_offer_purpose(self):
        invoice = self.build_invoice(purpose=PlatformInvoice.Purpose.RENEWAL)
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_invoice_organisation_must_match_subscription_organisation(self):
        other_org = Organisation.objects.create(
            legal_name=f"Other Invoice Organisation {uuid4().hex[:8]}",
            display_name=f"Other Invoice {uuid4().hex[:8]}",
            slug=f"other-invoice-{uuid4().hex[:12]}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )
        invoice = self.build_invoice(organisation=other_org)
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_invoice_subscription_must_belong_to_organisation(self):
        other_org = Organisation.objects.create(
            legal_name=f"Other Subscription Organisation {uuid4().hex[:8]}",
            display_name=f"Other Subscription {uuid4().hex[:8]}",
            slug=f"other-subscription-{uuid4().hex[:12]}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )
        other_subscription = Subscription.objects.create(
            organisation=other_org,
            status=Subscription.Status.ACTIVE,
            started_at=timezone.now(),
        )
        invoice = self.build_invoice(subscription=other_subscription)
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_new_invoice_requires_subscription_period(self):
        invoice = self.build_invoice(subscription_period=None)
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_invoice_header_subtotal_must_reconcile_to_lines(self):
        invoice = self.build_invoice(subtotal=Decimal("49000.00"))
        invoice.save()
        self.build_invoice_line(
            invoice,
            subtotal=Decimal("50000.00"),
            discount=Decimal("0.00"),
            tax=Decimal("0.00"),
        ).save()
        with self.assertRaises(ValidationError):
            self.issue_invoice(invoice)

    def test_invoice_currency_must_match_subscription_period(self):
        invoice = self.build_invoice(currency="USD")
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_invoice_total_must_equal_subtotal_minus_discount_plus_tax(self):
        invoice = self.build_invoice(
            tax_amount=Decimal("7500.00"),
            total_amount=Decimal("50000.00"),
        )
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_valid_tax_amount_is_included_in_total_and_tax_snapshots(self):
        policy, rule = self.create_published_tax_rule()
        invoice = self.build_invoice(
            tax_policy_version=policy,
            tax_amount=Decimal("7500.00"),
            total_amount=Decimal("57500.00"),
        )
        invoice.save()
        line = self.build_invoice_line(invoice)
        line.save()
        self.add_tax_snapshot(invoice, line, rule, Decimal("7500.00"))
        self.issue_invoice(invoice)
        self.assertEqual(invoice.total, Decimal("57500.00"))
        self.assertEqual(invoice.tax_lines.count(), 1)

    def test_valid_renewal_invoice_can_be_created(self):
        _, renewal_period = self.build_renewal_period()
        invoice = self.build_invoice(
            subscription_period=renewal_period,
            purpose=PlatformInvoice.Purpose.RENEWAL,
        )
        self.save_period_line(invoice)
        self.assertEqual(invoice.purpose, PlatformInvoice.Purpose.RENEWAL)
        self.assertEqual(invoice.subscription_period_id, renewal_period.pk)

    def test_renewal_period_must_belong_to_invoice_subscription(self):
        _, renewal_period = self.build_renewal_period()
        other_org = Organisation.objects.create(
            legal_name=f"Renewal Other Organisation {uuid4().hex[:8]}",
            display_name=f"Renewal Other {uuid4().hex[:8]}",
            slug=f"renewal-other-{uuid4().hex[:12]}",
            organisation_type="ASSOCIATION",
            default_currency="NGN",
        )
        other_subscription = Subscription.objects.create(
            organisation=other_org,
            status=Subscription.Status.ACTIVE,
            started_at=timezone.now(),
        )
        invoice = self.build_invoice(
            subscription_period=renewal_period,
            subscription=other_subscription,
            organisation=other_org,
            purpose=PlatformInvoice.Purpose.RENEWAL,
        )
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_valid_upgrade_invoice_uses_prorated_snapshot_charge(self):
        _, change = self.build_upgrade_change()
        invoice = self.build_invoice(
            subscription_change=change,
            purpose=PlatformInvoice.Purpose.UPGRADE,
            subtotal=Decimal("10082.19"),
            total_amount=Decimal("10082.19"),
        )
        invoice.save()
        line = self.build_invoice_line(
            invoice,
            change=change,
            subtotal=Decimal("10082.19"),
            discount=Decimal("0.00"),
            tax=Decimal("0.00"),
            description="Prorated subscription upgrade",
        )
        line.save()
        self.assertEqual(invoice.subtotal, Decimal("10082.19"))
        self.assertEqual(line.subscription_change_id, change.pk)

    def test_upgrade_invoice_requires_change_snapshot(self):
        _, change = self.build_upgrade_change(create_snapshot=False)
        invoice = self.build_invoice(
            subscription_change=change,
            purpose=PlatformInvoice.Purpose.UPGRADE,
            subtotal=Decimal("10082.19"),
            total_amount=Decimal("10082.19"),
        )
        invoice.save()
        line = self.build_invoice_line(
            invoice,
            change=change,
            subtotal=Decimal("10082.19"),
            discount=Decimal("0.00"),
            tax=Decimal("0.00"),
        )
        with self.assertRaises(ValidationError):
            line.save()

    def test_upgrade_invoice_line_subtotal_must_match_prorated_snapshot(self):
        _, change = self.build_upgrade_change()
        invoice = self.build_invoice(
            subscription_change=change,
            purpose=PlatformInvoice.Purpose.UPGRADE,
            subtotal=Decimal("10000.00"),
            total_amount=Decimal("10000.00"),
        )
        invoice.save()
        line = self.build_invoice_line(
            invoice,
            change=change,
            subtotal=Decimal("10000.00"),
            discount=Decimal("0.00"),
            tax=Decimal("0.00"),
        )
        with self.assertRaises(ValidationError):
            line.save()

    def test_upgrade_invoice_line_must_reference_change_not_period(self):
        _, change = self.build_upgrade_change()
        invoice = self.build_invoice(
            subscription_change=change,
            purpose=PlatformInvoice.Purpose.UPGRADE,
            subtotal=Decimal("10082.19"),
            total_amount=Decimal("10082.19"),
        )
        invoice.save()
        line = self.build_invoice_line(
            invoice,
            period=self.period,
            subtotal=Decimal("10082.19"),
            discount=Decimal("0.00"),
            tax=Decimal("0.00"),
        )
        with self.assertRaises(ValidationError):
            line.save()

    def test_invoice_line_cannot_reference_period_and_change_together(self):
        _, change = self.build_upgrade_change()
        invoice = self.build_invoice(
            subscription_change=change,
            purpose=PlatformInvoice.Purpose.UPGRADE,
            subtotal=Decimal("10082.19"),
            total_amount=Decimal("10082.19"),
        )
        invoice.save()
        line = PlatformInvoiceLine(
            invoice=invoice,
            subscription_period=self.period,
            subscription_change=change,
            description="Invalid dual-source line",
            quantity=Decimal("1.00"),
            unit_amount=Decimal("10082.19"),
            line_subtotal=Decimal("10082.19"),
            discount_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            line_total=Decimal("10082.19"),
        )
        with self.assertRaises(ValidationError):
            line.save()

    def test_draft_invoice_cannot_have_issue_or_due_dates(self):
        invoice = self.build_invoice(
            issued_at=timezone.now(),
            due_at=timezone.now() + timedelta(days=1),
        )
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_draft_invoice_can_be_issued_after_lines_are_saved(self):
        invoice = self.build_invoice()
        self.save_period_line(invoice)
        self.issue_invoice(invoice)
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, PlatformInvoice.Status.ISSUED)
        self.assertIsNotNone(invoice.issued_at)
        self.assertIsNotNone(invoice.due_at)

    def test_issued_invoice_requires_due_timestamp(self):
        invoice = self.build_invoice()
        self.save_period_line(invoice)
        invoice.status = PlatformInvoice.Status.ISSUED
        invoice.issued_at = timezone.now()
        invoice.due_at = None
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_invoice_due_timestamp_cannot_precede_issue_timestamp(self):
        invoice = self.build_invoice()
        self.save_period_line(invoice)
        issued_at = timezone.now()
        invoice.status = PlatformInvoice.Status.ISSUED
        invoice.issued_at = issued_at
        invoice.due_at = issued_at - timedelta(days=1)
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_issued_invoice_financial_fields_are_immutable(self):
        invoice = self.build_invoice()
        self.save_period_line(invoice)
        self.issue_invoice(invoice)
        invoice.subtotal = Decimal("51000.00")
        invoice.total = Decimal("51000.00")
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_draft_invoice_can_be_voided_with_reason_and_actor(self):
        invoice = self.build_invoice()
        invoice.save()
        invoice.status = PlatformInvoice.Status.VOID
        invoice.voided_at = timezone.now()
        invoice.voided_by = self.reviewer
        invoice.void_reason = "Created in error before issue."
        invoice.save()
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, PlatformInvoice.Status.VOID)
        self.assertEqual(invoice.voided_by_id, self.reviewer.pk)

    def test_issued_invoice_can_be_voided_with_reason_and_actor(self):
        invoice = self.build_invoice()
        self.save_period_line(invoice)
        self.issue_invoice(invoice)
        invoice.status = PlatformInvoice.Status.VOID
        invoice.voided_at = timezone.now()
        invoice.voided_by = self.reviewer
        invoice.void_reason = "Duplicate invoice replaced by a corrected invoice."
        invoice.save()
        invoice.refresh_from_db()
        self.assertEqual(invoice.status, PlatformInvoice.Status.VOID)

    def test_void_invoice_requires_actor_and_reason(self):
        invoice = self.build_invoice()
        invoice.save()
        invoice.status = PlatformInvoice.Status.VOID
        invoice.voided_at = timezone.now()
        invoice.void_reason = "Invalid invoice."
        # No voided_by actor is provided.
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_void_invoice_history_is_immutable(self):
        invoice = self.build_invoice()
        invoice.save()
        invoice.status = PlatformInvoice.Status.VOID
        invoice.voided_at = timezone.now()
        invoice.voided_by = self.reviewer
        invoice.void_reason = "Created in error."
        invoice.save()
        invoice.void_reason = "Changed reason."
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_void_invoice_cannot_be_reissued(self):
        invoice = self.build_invoice()
        invoice.save()
        invoice.status = PlatformInvoice.Status.VOID
        invoice.voided_at = timezone.now()
        invoice.voided_by = self.reviewer
        invoice.void_reason = "Created in error."
        invoice.save()
        invoice.status = PlatformInvoice.Status.ISSUED
        invoice.issued_at = timezone.now()
        invoice.due_at = timezone.now() + timedelta(days=1)
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_invoice_cannot_be_deleted(self):
        invoice = self.build_invoice()
        invoice.save()
        with self.assertRaises(ValidationError):
            invoice.delete()

    def test_zero_value_upgrade_invoice_is_supported(self):
        zero_target_version = SubscriptionPlanVersion.objects.create(
            plan=self.plan,
            version_number=3,
            status=SubscriptionPlanVersion.Status.DRAFT,
            minimum_members=1,
            maximum_members=500,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            effective_from=date(2026, 1, 1),
        )
        zero_target_price = SubscriptionPrice.objects.create(
            plan_version=zero_target_version,
            currency="NGN",
            price_per_member=Decimal("5000.00"),
            minimum_annual_commitment=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
        )
        zero_offer = self.make_offer(
            purpose=SubscriptionOffer.Purpose.UPGRADE,
            plan_version=zero_target_version,
            price=zero_target_price,
            subscription=self.subscription,
            offer_prefix="ZERO-UPGRADE",
            proposed_start_date=date(2026, 7, 1),
            price_per_member=Decimal("5000.00"),
            maximum_members=500,
            annual_fee=Decimal("50000.00"),
            charge_amount=Decimal("0.00"),
        )
        zero_change = SubscriptionChange.objects.create(
            subscription=self.subscription,
            source_period=self.period,
            offer=zero_offer,
            change_type=SubscriptionChange.ChangeType.UPGRADE,
            target_plan_version=zero_target_version,
            status=SubscriptionChange.Status.DRAFT,
            requested_at=self.accepted_at,
            effective_date=date(2026, 7, 1),
        )
        SubscriptionChangeSnapshot(
            subscription_change=zero_change,
            snapshot_date=date(2026, 7, 1),
            billable_member_count=10,
            current_annualised_fee=Decimal("50000.00"),
            target_annual_fee=Decimal("50000.00"),
            annual_fee_difference=Decimal("0.00"),
            remaining_days=184,
            total_period_days=365,
            prorated_upgrade_charge=Decimal("0.00"),
            currency="NGN",
            calculation_rule_version="1.0",
            source_fingerprint="d" * 64,
        ).save()

        invoice = self.build_invoice(
            subscription_change=zero_change,
            purpose=PlatformInvoice.Purpose.UPGRADE,
            subtotal=Decimal("0.00"),
            total_amount=Decimal("0.00"),
        )
        invoice.save()
        line = self.build_invoice_line(
            invoice,
            change=zero_change,
            subtotal=Decimal("0.00"),
            discount=Decimal("0.00"),
            tax=Decimal("0.00"),
            description="Zero-value upgrade amendment",
        )
        line.save()
        self.assertEqual(invoice.total, Decimal("0.00"))
        self.assertEqual(invoice.lines.count(), 1)

    def test_invoice_cannot_be_issued_without_lines(self):
        invoice = self.build_invoice()
        invoice.save()
        invoice.status = PlatformInvoice.Status.ISSUED
        invoice.issued_at = timezone.now()
        invoice.due_at = invoice.issued_at + timedelta(days=30)
        with self.assertRaises(ValidationError):
            invoice.save()

    def test_invoice_line_becomes_immutable_after_issue(self):
        invoice = self.build_invoice()
        line = self.save_period_line(invoice)
        self.issue_invoice(invoice)
        line.description = "Changed after issue"
        with self.assertRaises(ValidationError):
            line.save()

    def test_invoice_line_cannot_be_deleted_after_issue(self):
        invoice = self.build_invoice()
        line = self.save_period_line(invoice)
        self.issue_invoice(invoice)
        with self.assertRaises(ValidationError):
            line.delete()

    def test_invoice_tax_line_must_reconcile_with_header_and_line(self):
        invoice = self.build_invoice(
            tax_amount=Decimal("7500.00"),
            total_amount=Decimal("57500.00"),
        )
        invoice.save()
        self.build_invoice_line(invoice).save()
        # The header and line carry tax, but there is no tax calculation snapshot.
        with self.assertRaises(ValidationError):
            self.issue_invoice(invoice)

    def test_same_subscription_change_cannot_be_invoiced_twice(self):
        _, change = self.build_upgrade_change()
        first = self.build_invoice(
            subscription_change=change,
            purpose=PlatformInvoice.Purpose.UPGRADE,
            subtotal=Decimal("10082.19"),
            total_amount=Decimal("10082.19"),
        )
        first.save()
        self.build_invoice_line(
            first,
            change=change,
            subtotal=Decimal("10082.19"),
            discount=Decimal("0.00"),
            tax=Decimal("0.00"),
        ).save()

        second = self.build_invoice(
            subscription_change=change,
            purpose=PlatformInvoice.Purpose.UPGRADE,
            subtotal=Decimal("10082.19"),
            total_amount=Decimal("10082.19"),
        )
        second.save()
        duplicate_line = self.build_invoice_line(
            second,
            change=change,
            subtotal=Decimal("10082.19"),
            discount=Decimal("0.00"),
            tax=Decimal("0.00"),
        )
        with self.assertRaises(ValidationError):
            duplicate_line.save()

    def test_duplicate_live_subscription_invoice_period_is_rejected(self):
        first = self.build_invoice()
        first.save()
        second = self.build_invoice()
        with self.assertRaises(ValidationError):
            second.save()
