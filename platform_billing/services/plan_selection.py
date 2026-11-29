from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from platform_billing.models import (
    ApplicantPlanSelection,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)


@transaction.atomic
def create_applicant_plan_selection(*, plan_version_id, currency):
    """
    Create a temporary applicant subscription plan selection.

    The plan and price are validated against the published,
    currently effective subscription catalogue.
    """

    if not isinstance(currency, str):
        raise ValidationError("A valid currency is required.")

    currency = currency.strip().upper()

    if len(currency) != 3 or not currency.isalpha() or not currency.isupper():
        raise ValidationError(
            "Currency must be a three-letter uppercase ISO code."
        )

    today = timezone.localdate()

    plan_version = (
        SubscriptionPlanVersion.objects
        .select_related("plan")
        .filter(
            pk=plan_version_id,
            status=SubscriptionPlanVersion.Status.PUBLISHED,
            billing_interval=SubscriptionPlanVersion.BillingInterval.ANNUAL,
            plan__is_active=True,
            effective_from__lte=today,
        )
        .filter(
            models_q_effective_to(today)
        )
        .first()
    )

    if plan_version is None:
        raise ValidationError(
            "The selected subscription plan is unavailable."
        )

    prices = SubscriptionPrice.objects.filter(
        plan_version=plan_version,
        currency=currency,
        effective_from__lte=today,
    ).filter(
        models_q_price_effective_to(today)
    )

    if prices.count() == 0:
        raise ValidationError(
            "No effective price is available for this plan and currency."
        )

    if prices.count() > 1:
        raise ValidationError(
            "Multiple effective prices exist for this plan and currency."
        )

    price = prices.first()

    selection = ApplicantPlanSelection.objects.create(
        plan_version=plan_version,
        subscription_price=price,
        currency=currency,
        expires_at=timezone.now() + timedelta(hours=24),
    )

    return selection


def models_q_effective_to(today):
    from django.db.models import Q

    return Q(effective_to__isnull=True) | Q(effective_to__gt=today)


def models_q_price_effective_to(today):
    from django.db.models import Q

    return Q(effective_to__isnull=True) | Q(effective_to__gt=today)