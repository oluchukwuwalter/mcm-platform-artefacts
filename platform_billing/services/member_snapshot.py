"""Create immutable annual billable-member snapshots for subscription periods.

This service is the integration boundary between platform billing's commercial
records and the future memberships app. It consumes only an aggregate adapter
result; it never imports membership models or stores member-level personal data.
"""

from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction

from platform_billing.models import (
    SubscriptionMemberSnapshot,
    SubscriptionOffer,
    SubscriptionPeriod,
)
from platform_billing.services.member_count import resolve_billable_member_count
from platform_billing.services.pricing import calculate_annual_fee


def create_subscription_member_snapshot(*, subscription_period_id, adapter):
    """Create or return the immutable billable-member snapshot for a period.

    Repeated calls are idempotent: once a snapshot exists, it is returned
    without re-querying the adapter or rewriting historical commercial data.
    For a new snapshot, the live adapter count must exactly match the accepted
    offer's quoted count before the snapshot is persisted.

    Args:
        subscription_period_id: UUID of the annual SubscriptionPeriod.
        adapter: BillableMemberCountAdapter implementation.

    Returns:
        SubscriptionMemberSnapshot: The existing or newly created snapshot.

    Raises:
        ValidationError: If the period identifier, offer reconciliation,
            member count, or commercial calculation is invalid.
        SubscriptionPeriod.DoesNotExist: If the period does not exist.
    """

    if not isinstance(subscription_period_id, UUID):
        raise ValidationError({
            "subscription_period_id": "A valid subscription period UUID is required."
        })

    with transaction.atomic():
        # Lock the parent period so two callers cannot create competing
        # snapshots through this service at the same time.
        period = (
            SubscriptionPeriod.objects
            .select_for_update()
            .select_related("subscription", "subscription__organisation", "offer")
            .get(pk=subscription_period_id)
        )

        existing_snapshot = (
            SubscriptionMemberSnapshot.objects
            .filter(subscription_period_id=period.pk)
            .first()
        )
        if existing_snapshot is not None:
            return existing_snapshot

        offer = period.offer
        if offer.status != SubscriptionOffer.Status.ACCEPTED:
            raise ValidationError({
                "offer": "A member snapshot requires an accepted subscription offer."
            })

        if offer.purpose not in (
            SubscriptionOffer.Purpose.NEW,
            SubscriptionOffer.Purpose.RENEWAL,
        ):
            raise ValidationError({
                "offer": "Only NEW and RENEWAL offers can create annual member snapshots."
            })

        member_result = resolve_billable_member_count(
            adapter,
            organisation_id=period.subscription.organisation_id,
            snapshot_date=period.period_start,
        )

        if member_result.billable_member_count != offer.quoted_member_count:
            raise ValidationError({
                "billable_member_count": (
                    "The live billable-member count does not match the accepted "
                    "offer's quoted member count. The period cannot be activated "
                    "from this offer; issue a replacement offer and agreement."
                )
            })

        annual_fee = calculate_annual_fee(
            member_result.billable_member_count,
            period.price_per_member,
            period.minimum_annual_commitment,
        )

        # The snapshot model's clean() enforces the period's capacity, price,
        # minimum commitment, approved fee formula and contracted-fee match.
        snapshot = SubscriptionMemberSnapshot(
            subscription_period=period,
            snapshot_date=period.period_start,
            billable_member_count=member_result.billable_member_count,
            price_per_member=period.price_per_member,
            minimum_annual_commitment=period.minimum_annual_commitment,
            calculated_annual_fee=annual_fee,
            currency=period.currency,
            calculation_rule_version=offer.pricing_rule_version,
            source_fingerprint=member_result.source_fingerprint,
        )
        snapshot.save()
        return snapshot
