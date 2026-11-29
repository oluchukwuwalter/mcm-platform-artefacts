import logging
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from access_control.permissions import has_organisation_permission
from documents.models import FileAsset
from documents.services.file_asset_service import FileAssetService
from organisations.models import Organisation
from platform_billing.models import (
    PlatformPayment,
    PlatformPaymentEvent,
)


logger = logging.getLogger(__name__)


def submit_platform_payment(
    *,
    organisation,
    user,
    payment_reference,
    method,
    amount,
    currency,
    paid_at,
    uploaded_evidence,
    file_asset_service=None,
):
    """
    Submit an organisation payment with private financial evidence.

    Payment, evidence registration and the submission audit event
    are committed in one database transaction.

    If payment or event persistence fails after physical upload,
    the physical file is removed as a compensating action.

    Returns:
        PlatformPayment: The newly submitted payment.

    Raises:
        PermissionDenied: If the user lacks either required permission.
        ValidationError: If the submission data is invalid.
    """

    # 1. Validate the authenticated user.
    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        raise PermissionDenied(
            "An active authenticated user is required."
        )

    # 2. Validate organisation ownership.
    if (
        not isinstance(organisation, Organisation)
        or organisation.pk is None
    ):
        raise ValidationError({
            "organisation": "A saved organisation instance is required."
        })

    # 3. Check both required organisation permissions.
    if not has_organisation_permission(
        user=user,
        organisation=organisation,
        permission_code="billing.payment.submit",
    ):
        raise PermissionDenied(
            "You do not have permission to submit platform payments."
        )

    if not has_organisation_permission(
        user=user,
        organisation=organisation,
        permission_code="documents.upload",
    ):
        raise PermissionDenied(
            "You do not have permission to upload payment evidence."
        )

    # 4. Validate the payment reference.
    if not isinstance(payment_reference, str):
        raise ValidationError({
            "payment_reference": "A valid payment reference is required."
        })

    payment_reference = payment_reference.strip()

    if not payment_reference or len(payment_reference) > 120:
        raise ValidationError({
            "payment_reference": (
                "Payment reference must contain between 1 and 120 characters."
            )
        })

    if PlatformPayment.objects.filter(
        organisation=organisation,
        payment_reference=payment_reference,
    ).exists():
        raise ValidationError({
            "payment_reference": (
                "This payment reference already exists for the organisation."
            )
        })

    # 5. Validate the payment method.
    method = str(method).strip().upper()

    if method not in PlatformPayment.Method.values:
        raise ValidationError({
            "method": "The selected payment method is invalid."
        })

    # 6. Validate the monetary amount.
    try:
        amount = Decimal(str(amount))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({
            "amount": "A valid decimal payment amount is required."
        })

    if not amount.is_finite() or amount <= Decimal("0.00"):
        raise ValidationError({
            "amount": "Payment amount must be greater than zero."
        })

    # 7. Validate currency.
    if not isinstance(currency, str):
        raise ValidationError({
            "currency": "A valid three-letter currency code is required."
        })

    currency = currency.strip().upper()

    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValidationError({
            "currency": "Currency must be a three-letter uppercase code."
        })

    # 8. Validate the payment date.
    if not isinstance(paid_at, datetime):
        raise ValidationError({
            "paid_at": "A valid payment date and time are required."
        })

    if timezone.is_naive(paid_at):
        raise ValidationError({
            "paid_at": "The payment date and time must include a timezone."
        })

    # 9. Validate uploaded evidence presence.
    if uploaded_evidence is None:
        raise ValidationError({
            "evidence_file": "Payment evidence is required."
        })

    asset_service = file_asset_service or FileAssetService()

    storage_key = None

    try:
        # 10. Coordinate evidence, payment and event persistence.
        with transaction.atomic():

            # The existing document service performs file validation,
            # storage, registration and documents.upload authorisation.
            file_asset = asset_service.upload_and_register_file(
                uploaded_file=uploaded_evidence,
                user=user,
                organisation=organisation,
                category=FileAsset.Category.FINANCIAL_DOCUMENT,
            )

            storage_key = file_asset.storage_key

            # 11. Lock and revalidate the evidence record before linking it.
            locked_file = FileAsset.objects.select_for_update().get(
                pk=file_asset.pk
            )

            if locked_file.organisation_id != organisation.pk:
                raise ValidationError({
                    "evidence_file": (
                        "Payment evidence must belong to the same organisation."
                    )
                })

            if locked_file.category != FileAsset.Category.FINANCIAL_DOCUMENT:
                raise ValidationError({
                    "evidence_file": (
                        "Payment evidence must be a financial document."
                    )
                })

            if locked_file.visibility != FileAsset.Visibility.PRIVATE:
                raise ValidationError({
                    "evidence_file": (
                        "Payment evidence must remain private."
                    )
                })

            if locked_file.status != FileAsset.Status.ACTIVE:
                raise ValidationError({
                    "evidence_file": (
                        "Payment evidence must be active."
                    )
                })

            # 12. Create the payment in pending verification status.
            payment = PlatformPayment(
                organisation=organisation,
                payment_reference=payment_reference,
                method=method,
                status=PlatformPayment.Status.PENDING_VERIFICATION,
                amount=amount,
                currency=currency,
                paid_at=paid_at,
                evidence_file=locked_file,
                submitted_by=user,
            )
            payment.save()

            # 13. Record the submission event in the same transaction.
            event = PlatformPaymentEvent(
                payment=payment,
                allocation=None,
                event_type=(
                    PlatformPaymentEvent.EventType.PAYMENT_SUBMITTED
                ),
                actor=user,
                amount=payment.amount,
                currency=payment.currency,
                note="Payment submitted for verification.",
                metadata={
                    "payment_reference": payment.payment_reference,
                    "method": payment.method,
                },
            )
            event.save()

        return payment

    except Exception:
        # 14. The database transaction has rolled back.
        # Remove the physical upload if it was successfully registered.
        if storage_key:
            try:
                asset_service.upload_service.storage_service.delete_physical_file(
                    storage_key
                )
            except Exception:
                logger.exception(
                    "Payment evidence cleanup failed after submission "
                    "rollback. Storage key: %s",
                    storage_key,
                )

        raise