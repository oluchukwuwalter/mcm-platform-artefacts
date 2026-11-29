from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User, EmailVerificationChallenge
from platform_billing.models import ApplicantPlanSelection


def complete_applicant_registration(
    *,
    email,
    first_name,
    last_name,
    password,
    selection_reference,
):
    """
    Create an applicant account using a verified email
    and an associated subscription plan selection.

    Account creation, plan association and OTP consumption
    happen within the same database transaction.
    """

    email = email.strip().lower()
    expired_selection = False
    result = None

    with transaction.atomic():

        # Lock the selected plan.
        selection = (
            ApplicantPlanSelection.objects
            .select_for_update()
            .filter(
                reference=selection_reference,
                applicant_email=email,
                status=ApplicantPlanSelection.Status.REGISTRATION_PENDING,
            )
            .first()
        )

        if selection is None:
            raise ValidationError(
                "The subscription plan selection is invalid or is not associated with this email address."
            )

        if selection.expires_at <= timezone.now():
            selection.status = ApplicantPlanSelection.Status.EXPIRED
            selection.save(update_fields=["status"])
            expired_selection = True

        else:
            # Lock the latest verified, unused registration challenge.
            challenge = (
                EmailVerificationChallenge.objects
                .select_for_update()
                .filter(
                    email=email,
                    purpose=EmailVerificationChallenge.Purpose.REGISTRATION,
                    verified_at__isnull=False,
                    consumed_at__isnull=True,
                )
                .order_by("-created_at")
                .first()
            )

            if challenge is None:
                raise ValidationError(
                    "Email verification is required before account creation."
                )

            if challenge.expires_at <= timezone.now():
                raise ValidationError(
                    "Email verification has expired. Please verify your email again."
                )

            # Prevent duplicate applicant accounts.
            if User.objects.filter(email=email).exists():
                raise ValidationError(
                    "An account with this email address already exists."
                )

            # Create the applicant account.
            user = User.objects.create_user(
                email=email,
                password=password,
                first_name=first_name.strip(),
                last_name=last_name.strip(),
                is_active=True,
                email_verified=True,
            )

            # Associate the selected plan with the applicant.
            selection.applicant = user
            selection.status = ApplicantPlanSelection.Status.REGISTERED
            selection.registered_at = timezone.now()

            selection.save(
                update_fields=[
                    "applicant",
                    "status",
                    "registered_at",
                ]
            )

            # Consume the verified challenge.
            challenge.consumed_at = timezone.now()
            challenge.save(update_fields=["consumed_at"])

            # Generate JWT authentication tokens.
            refresh = RefreshToken.for_user(user)

            result = {
                "user": user,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "selection": selection,
            }

    # Raise after the transaction commits so EXPIRED is preserved.
    if expired_selection:
        raise ValidationError(
            "The selected subscription plan has expired. Please select a plan again."
        )

    return result


def issue_authentication_tokens(user):
    """
    Generate JWT access and refresh tokens for an authenticated user.
    """

    if not user.is_active:
        raise ValidationError(
            "This account is not active."
        )

    if not user.email_verified:
        raise ValidationError(
            "Email verification is required."
        )

    refresh = RefreshToken.for_user(user)

    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
    }

def applicant_authentication_rule(user):
    """
    Allow JWT authentication only for active applicants
    whose email addresses have been verified.
    """
    return bool(
        user is not None
        and user.is_active
        and user.email_verified
    )