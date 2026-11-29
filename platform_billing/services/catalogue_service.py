"""
Platform Billing Subscription Catalogue Service.

Provides read-only access to published subscription plans,
effective annual prices and active plan entitlements.

This module does not create or modify subscriptions, offers,
invoices, payments or other billing records.
"""

import re
from datetime import date, datetime

from django.core.exceptions import ValidationError
from django.db.models import Prefetch, Q
from django.utils import timezone

from platform_billing.models import (
    EntitlementDefinition,
    PlanEntitlement,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)


# ============================================================
# INPUT VALIDATION
# ============================================================

def _validate_currency(currency):
    """Validate and normalise a three-letter ISO currency code."""

    if not isinstance(currency, str):
        raise ValidationError({
            "currency": "A valid three-letter currency code is required."
        })

    currency = currency.strip().upper()

    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValidationError({
            "currency": (
                "Currency must be a three-letter uppercase ISO code."
            )
        })

    return currency


def _validate_effective_date(effective_date):
    """Require a date, excluding datetime values."""

    if (
        not isinstance(effective_date, date)
        or isinstance(effective_date, datetime)
    ):
        raise ValidationError({
            "effective_date": "A valid date is required."
        })


# ============================================================
# SUBSCRIPTION CATALOGUE
# ============================================================

def get_public_subscription_catalogue(
    currency,
    effective_date=None,
):
    """
    Retrieve the currently available public subscription plans.

    Args:
        currency (str):
            Three-letter ISO currency code, e.g. NGN, GBP or USD.

        effective_date (date, optional):
            Date used to determine effective plan versions and prices.
            Defaults to the current local date.

    Returns:
        list[dict]:
            Published plans with effective annual prices and
            active entitlements.

    Behaviour:
        - Only active plans are returned.
        - Only published and effective plan versions are returned.
        - Only effective prices in the requested currency are returned.
        - Only active entitlement definitions are included.
        - Plans without an effective price are excluded.
        - No currency conversion is performed.
        - No database records are created or modified.
    """

    currency = _validate_currency(currency)

    if effective_date is None:
        effective_date = timezone.localdate()

    _validate_effective_date(effective_date)

    # --------------------------------------------------------
    # EFFECTIVE PRICE QUERYSET
    # --------------------------------------------------------

    effective_prices = (
        SubscriptionPrice.objects
        .filter(
            currency=currency,
            effective_from__lte=effective_date,
        )
        .filter(
            Q(effective_to__isnull=True)
            | Q(effective_to__gt=effective_date)
        )
        .order_by("effective_from")
    )

    # --------------------------------------------------------
    # ACTIVE PLAN ENTITLEMENTS
    # --------------------------------------------------------

    active_entitlements = (
        PlanEntitlement.objects
        .select_related("entitlement_definition")
        .filter(
            entitlement_definition__is_active=True,
        )
        .order_by("entitlement_definition__key")
    )

    # --------------------------------------------------------
    # EFFECTIVE PUBLISHED PLAN VERSIONS
    # --------------------------------------------------------

    plan_versions = (
        SubscriptionPlanVersion.objects
        .filter(
            plan__is_active=True,
            status=SubscriptionPlanVersion.Status.PUBLISHED,
            billing_interval=(
                SubscriptionPlanVersion.BillingInterval.ANNUAL
            ),
            effective_from__lte=effective_date,
        )
        .filter(
            Q(effective_to__isnull=True)
            | Q(effective_to__gt=effective_date)
        )
        .select_related("plan")
        .prefetch_related(
            Prefetch(
                "prices",
                queryset=effective_prices,
                to_attr="effective_prices",
            ),
            Prefetch(
                "entitlements",
                queryset=active_entitlements,
                to_attr="active_entitlements",
            ),
        )
        .order_by(
            "plan__display_order",
            "plan__name",
            "version_number",
        )
    )

    # --------------------------------------------------------
    # BUILD PUBLIC CATALOGUE RESPONSE
    # --------------------------------------------------------

    catalogue = []

    for version in plan_versions:

        prices = version.effective_prices

        # A plan version must have an effective price in the
        # requested currency before it can be publicly offered.
        if not prices:
            continue

        # Defensive protection against ambiguous pricing.
        if len(prices) > 1:
            raise ValidationError({
                "pricing": (
                    f"Multiple effective {currency} prices exist "
                    f"for plan version {version.pk}."
                )
            })

        price = prices[0]

        entitlements = [
            {
                "key": item.entitlement_definition.key,
                "name": item.entitlement_definition.name,
                "description": (
                    item.entitlement_definition.description
                ),
                "value_type": (
                    item.entitlement_definition.value_type
                ),
                "value": item.value,
            }
            for item in version.active_entitlements
        ]

        catalogue.append({
            "plan": {
                "id": str(version.plan_id),
                "code": version.plan.code,
                "name": version.plan.name,
                "description": version.plan.description,
                "display_order": version.plan.display_order,
            },
            "version": {
                "id": str(version.pk),
                "version_number": version.version_number,
                "billing_interval": version.billing_interval,
                "minimum_members": version.minimum_members,
                "maximum_members": version.maximum_members,
                "effective_from": version.effective_from,
                "effective_to": version.effective_to,
            },
            "pricing": {
                "currency": price.currency,
                "price_per_member": price.price_per_member,
                "minimum_annual_commitment": (
                    price.minimum_annual_commitment
                ),
                "effective_from": price.effective_from,
                "effective_to": price.effective_to,
            },
            "entitlements": entitlements,
        })

    return catalogue