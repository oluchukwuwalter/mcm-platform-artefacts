"""
Platform Billing Pricing Services.

This module contains independent commercial pricing calculations.

It does not create invoices, update subscriptions, process payments,
or perform database operations.
"""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError


# ============================================================
# PRICING CONSTANTS
# ============================================================

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


# ============================================================
# INTERNAL VALIDATION HELPERS
# ============================================================

def _to_decimal(value, field_name):
    """
    Convert a numeric value to Decimal safely.

    Rejects invalid, non-finite and negative monetary values.
    """

    if value is None or isinstance(value, bool):
        raise ValidationError({
            field_name: "A valid monetary amount is required."
        })

    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({
            field_name: "The monetary amount is invalid."
        })

    if not amount.is_finite():
        raise ValidationError({
            field_name: "The monetary amount must be finite."
        })

    if amount < ZERO:
        raise ValidationError({
            field_name: "The monetary amount cannot be negative."
        })

    return amount


def _validate_member_count(member_count):
    """Require a positive integer membership count."""

    if (
        isinstance(member_count, bool)
        or not isinstance(member_count, int)
        or member_count < 1
    ):
        raise ValidationError({
            "member_count": (
                "Membership count must be a positive integer."
            )
        })


def _validate_date(value, field_name):
    """Require a date rather than a datetime or string."""

    if (
        not isinstance(value, date)
        or isinstance(value, datetime)
    ):
        raise ValidationError({
            field_name: "A valid date is required."
        })


def _round_money(amount):
    """Round a monetary result to two decimal places."""

    return amount.quantize(
        CENT,
        rounding=ROUND_HALF_UP,
    )


# ============================================================
# 1. ANNUAL SUBSCRIPTION FEE
# ============================================================

def calculate_annual_fee(
    member_count,
    price_per_member,
    minimum_annual_commitment,
):
    """
    Calculate the annual organisation subscription fee.

    Approved formula:

        MAX(
            member_count * annual_price_per_member,
            minimum_annual_commitment
        )

    Returns:
        Decimal: Annual subscription fee.

    All monetary inputs must be denominated in the same currency.
    """

    _validate_member_count(member_count)

    unit_price = _to_decimal(
        price_per_member,
        "price_per_member",
    )

    minimum_commitment = _to_decimal(
        minimum_annual_commitment,
        "minimum_annual_commitment",
    )

    membership_fee = Decimal(member_count) * unit_price

    annual_fee = max(
        membership_fee,
        minimum_commitment,
    )

    return _round_money(annual_fee)


# ============================================================
# 2. PRORATED UPGRADE CHARGE
# ============================================================

def calculate_upgrade_proration(
    current_annual_fee,
    new_annual_fee,
    period_start,
    period_end,
    effective_date,
):
    """
    Calculate the prorated incremental subscription charge.

    Approved formula:

        MAX(0, new_annual_fee - current_annual_fee)
        * remaining_days / total_period_days

    The billing period uses an inclusive start and exclusive end.

    A zero additional charge is valid. Whether the requested plan
    change is an eligible upgrade is determined by the lifecycle
    service, not this calculation function.
    """

    current_fee = _to_decimal(
        current_annual_fee,
        "current_annual_fee",
    )

    new_fee = _to_decimal(
        new_annual_fee,
        "new_annual_fee",
    )

    _validate_date(period_start, "period_start")
    _validate_date(period_end, "period_end")
    _validate_date(effective_date, "effective_date")

    if period_end <= period_start:
        raise ValidationError({
            "period_end": (
                "Billing period end must be later than its start."
            )
        })

    if not period_start <= effective_date < period_end:
        raise ValidationError({
            "effective_date": (
                "Upgrade effective date must fall within the "
                "current subscription billing period."
            )
        })

    total_period_days = (period_end - period_start).days
    remaining_days = (period_end - effective_date).days

    annual_fee_difference = max(
        ZERO,
        new_fee - current_fee,
    )

    prorated_charge = (
        annual_fee_difference
        * Decimal(remaining_days)
        / Decimal(total_period_days)
    )

    return _round_money(prorated_charge)