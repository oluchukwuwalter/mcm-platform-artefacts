"""Transactional lifecycle services for subscription entitlements.

These services snapshot plan-version entitlements into an annual
SubscriptionPeriod and apply effective-dated entitlement changes when a
SubscriptionChange has reached APPLIED.
"""

from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction

from platform_billing.models import (
    PlanEntitlement,
    SubscriptionChange,
    SubscriptionEntitlement,
    SubscriptionPeriod,
)


def _require_uuid(value, field_name):
    if not isinstance(value, UUID):
        raise ValidationError({field_name: "A valid UUID is required."})


def _plan_entitlements(plan_version_id):
    """Return the configured entitlement rows for one plan version."""
    return list(
        PlanEntitlement.objects
        .select_related("entitlement_definition")
        .filter(plan_version_id=plan_version_id)
        .order_by("entitlement_definition_id")
    )


def _assert_entitlement_rows_match_plan(rows, plan_rows, *, description):
    """Reject incomplete, duplicated, or altered entitlement snapshots."""
    expected = {
        row.entitlement_definition_id: row.value
        for row in plan_rows
    }
    actual = {
        row.entitlement_definition_id: row.value
        for row in rows
    }

    if len(rows) != len(actual) or actual != expected:
        raise ValidationError({
            "entitlements": (
                f"The {description} do not match the configured entitlements "
                "for the applicable plan version."
            )
        })


def create_initial_subscription_entitlements(*, subscription_period_id):
    """Create or return the immutable commencement entitlement snapshot.

    The service locks the SubscriptionPeriod, copies every PlanEntitlement
    from the period's original plan version, and creates open-ended records
    beginning on the period start date. Repeated calls return the existing
    commencement records after verifying that the complete snapshot exists.

    Args:
        subscription_period_id: UUID of the SubscriptionPeriod.

    Returns:
        list[SubscriptionEntitlement]: Commencement entitlement records.

    Raises:
        ValidationError: If the identifier is invalid, the period is not
            active, or an existing entitlement snapshot is inconsistent.
        SubscriptionPeriod.DoesNotExist: If the period does not exist.
    """
    _require_uuid(subscription_period_id, "subscription_period_id")

    with transaction.atomic():
        period = (
            SubscriptionPeriod.objects
            .select_for_update()
            .select_related("plan_version")
            .get(pk=subscription_period_id)
        )

        if period.status != SubscriptionPeriod.Status.ACTIVE:
            raise ValidationError({
                "subscription_period": (
                    "Initial entitlements can only be created for an active "
                    "subscription period."
                )
            })

        configured_rows = _plan_entitlements(period.plan_version_id)
        existing_rows = list(
            SubscriptionEntitlement.objects
            .filter(
                subscription_period_id=period.pk,
                source_subscription_change__isnull=True,
            )
            .select_related("entitlement_definition")
            .order_by("entitlement_definition_id")
        )

        if existing_rows:
            _assert_entitlement_rows_match_plan(
                existing_rows,
                configured_rows,
                description="commencement entitlement snapshot",
            )
            for row in existing_rows:
                if (
                    row.plan_version_id != period.plan_version_id
                    or row.effective_from != period.period_start
                ):
                    raise ValidationError({
                        "entitlements": (
                            "The existing commencement entitlement snapshot "
                            "has inconsistent plan or effective-date details."
                        )
                    })
            return existing_rows

        # An empty commencement catalogue legitimately creates no rows.
        # There is therefore no persistent row to act as an idempotency marker;
        # returning an empty list remains correct even after a later upgrade.
        if not configured_rows:
            return []

        # A partial or later entitlement history must not be mistaken for a
        # missing commencement snapshot and silently repaired.
        if SubscriptionEntitlement.objects.filter(
            subscription_period_id=period.pk
        ).exists():
            raise ValidationError({
                "entitlements": (
                    "Entitlement history already exists for this period, but "
                    "its commencement snapshot is missing. Manual reconciliation "
                    "is required before creating initial entitlements."
                )
            })

        created_rows = []
        for configured in configured_rows:
            entitlement = SubscriptionEntitlement(
                subscription_period=period,
                plan_version_id=period.plan_version_id,
                entitlement_definition=configured.entitlement_definition,
                source_subscription_change=None,
                value=configured.value,
                effective_from=period.period_start,
                effective_to=None,
            )
            entitlement.save()
            created_rows.append(entitlement)

        return created_rows


def apply_subscription_change_entitlements(*, subscription_change_id):
    """Apply an APPLIED upgrade to the period's effective-dated entitlements.

    The service locks the source period and change, verifies that the current
    open entitlement set matches the plan version in force immediately before
    the upgrade, closes those records at the upgrade date, and creates the
    target plan version's entitlement records from that date onward.

    All changes occur in one database transaction. If any validation or write
    fails, both the closures and replacement records are rolled back.

    Calls are idempotent: a complete set of records already originating from
    this SubscriptionChange is returned after reconciliation. An upgrade to a
    plan version with no configured entitlements is also safely repeatable
    when the previous entitlement records have already been closed at its
    effective date.

    Args:
        subscription_change_id: UUID of an APPLIED SubscriptionChange.

    Returns:
        list[SubscriptionEntitlement]: The target-version entitlement records.

    Raises:
        ValidationError: If the change is not APPLIED, its chronology or
            current entitlement state is invalid, or snapshots are inconsistent.
        SubscriptionChange.DoesNotExist: If the change does not exist.
        SubscriptionPeriod.DoesNotExist: If its source period does not exist.
    """
    _require_uuid(subscription_change_id, "subscription_change_id")

    # The source period identifier is immutable on SubscriptionChange. Read
    # it first so every lifecycle service can lock rows in period-then-change
    # order and reduce the risk of deadlocks.
    period_id = (
        SubscriptionChange.objects
        .values_list("source_period_id", flat=True)
        .get(pk=subscription_change_id)
    )

    with transaction.atomic():
        period = (
            SubscriptionPeriod.objects
            .select_for_update()
            .select_related("plan_version")
            .get(pk=period_id)
        )
        change = (
            SubscriptionChange.objects
            .select_for_update()
            .select_related("target_plan_version")
            .get(pk=subscription_change_id)
        )

        if change.status != SubscriptionChange.Status.APPLIED:
            raise ValidationError({
                "subscription_change": (
                    "Only an APPLIED subscription change can update entitlements."
                )
            })

        if change.source_period_id != period.pk:
            raise ValidationError({
                "source_period": "The subscription change does not belong to the locked period."
            })

        if period.status != SubscriptionPeriod.Status.ACTIVE:
            raise ValidationError({
                "source_period": (
                    "An entitlement upgrade can only be applied to an active "
                    "subscription period."
                )
            })

        if change.effective_date is None:
            raise ValidationError({
                "effective_date": "An applied subscription change requires an effective date."
            })

        target_plan_rows = _plan_entitlements(change.target_plan_version_id)
        existing_target_rows = list(
            SubscriptionEntitlement.objects
            .filter(
                subscription_period_id=period.pk,
                source_subscription_change_id=change.pk,
            )
            .select_related("entitlement_definition")
            .order_by("entitlement_definition_id")
        )

        if existing_target_rows:
            _assert_entitlement_rows_match_plan(
                existing_target_rows,
                target_plan_rows,
                description="upgrade entitlement snapshot",
            )
            for row in existing_target_rows:
                if (
                    row.plan_version_id != change.target_plan_version_id
                    or row.effective_from != change.effective_date
                    or row.effective_to is not None
                ):
                    raise ValidationError({
                        "entitlements": (
                            "The existing upgrade entitlement snapshot has "
                            "inconsistent plan or effective-date details."
                        )
                    })
            return existing_target_rows

        # A later upgrade must not already have modified this period's
        # entitlement timeline before an earlier upgrade is processed.
        later_processed_change_exists = (
            SubscriptionEntitlement.objects
            .filter(
                subscription_period_id=period.pk,
                source_subscription_change__status=SubscriptionChange.Status.APPLIED,
                source_subscription_change__effective_date__gt=change.effective_date,
            )
            .exists()
        ) or (
            SubscriptionEntitlement.objects
            .filter(
                subscription_period_id=period.pk,
                effective_to__gt=change.effective_date,
            )
            .exists()
        )
        if later_processed_change_exists:
            raise ValidationError({
                "effective_date": (
                    "Subscription entitlement upgrades must be processed in "
                    "effective-date order. A later upgrade has already changed "
                    "this period's entitlement history."
                )
            })

        same_date_change_exists = (
            SubscriptionChange.objects
            .filter(
                source_period_id=period.pk,
                status=SubscriptionChange.Status.APPLIED,
                effective_date=change.effective_date,
            )
            .exclude(pk=change.pk)
            .exists()
        )
        if same_date_change_exists:
            raise ValidationError({
                "effective_date": (
                    "Only one applied subscription upgrade may take effect "
                    "on a given date within a subscription period."
                )
            })

        previous_change = (
            SubscriptionChange.objects
            .filter(
                source_period_id=period.pk,
                status=SubscriptionChange.Status.APPLIED,
                effective_date__lt=change.effective_date,
            )
            .order_by("-effective_date", "-applied_at")
            .first()
        )
        current_plan_version_id = (
            previous_change.target_plan_version_id
            if previous_change is not None
            else period.plan_version_id
        )

        if change.target_plan_version_id == current_plan_version_id:
            raise ValidationError({
                "target_plan_version": (
                    "The upgrade target is already the plan version in force "
                    "immediately before this effective date."
                )
            })

        current_plan_rows = _plan_entitlements(current_plan_version_id)
        open_rows = list(
            SubscriptionEntitlement.objects
            .filter(
                subscription_period_id=period.pk,
                effective_to__isnull=True,
            )
            .select_related("entitlement_definition")
            .order_by("entitlement_definition_id")
        )

        # Detect a previously processed upgrade to a plan with zero configured
        # entitlements. The closed predecessor rows are its history marker.
        already_closed_predecessors = SubscriptionEntitlement.objects.filter(
            subscription_period_id=period.pk,
            plan_version_id=current_plan_version_id,
            effective_to=change.effective_date,
        ).exists()
        if not target_plan_rows and already_closed_predecessors and not open_rows:
            return []

        _assert_entitlement_rows_match_plan(
            open_rows,
            current_plan_rows,
            description="currently effective entitlement set",
        )
        for row in open_rows:
            if row.plan_version_id != current_plan_version_id:
                raise ValidationError({
                    "entitlements": (
                        "An open entitlement belongs to a plan version that is "
                        "not currently in force. Process earlier upgrades first."
                    )
                })
            if row.effective_from >= change.effective_date:
                raise ValidationError({
                    "effective_date": (
                        "The upgrade effective date must be later than the "
                        "start date of every entitlement it replaces."
                    )
                })

        # Close first, then insert replacements. The [start, end) PostgreSQL
        # exclusion constraint permits adjacent ranges but rejects overlap.
        # transaction.atomic() protects the complete transition.
        for row in open_rows:
            row.effective_to = change.effective_date
            row.save()

        created_rows = []
        for configured in target_plan_rows:
            entitlement = SubscriptionEntitlement(
                subscription_period=period,
                plan_version_id=change.target_plan_version_id,
                entitlement_definition=configured.entitlement_definition,
                source_subscription_change=change,
                value=configured.value,
                effective_from=change.effective_date,
                effective_to=None,
            )
            entitlement.save()
            created_rows.append(entitlement)

        return created_rows
