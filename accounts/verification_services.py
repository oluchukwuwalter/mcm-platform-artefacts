
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from accounts.models import (
    EmailVerificationChallenge,
    EmailOTPRequestLimit,
)


OTP_LENGTH = 6
OTP_EXPIRY_MINUTES = 10
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 60
OTP_MAX_REQUESTS_PER_HOUR = 3


def normalise_email(email):
    return email.strip().lower()


def generate_otp():
    """Generate a cryptographically secure six-digit OTP."""
    return f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"


@transaction.atomic
def create_email_verification_challenge(
    email,
    purpose=EmailVerificationChallenge.Purpose.REGISTRATION,
):
    """
    Create an OTP challenge for a specific purpose.

    Security controls:
    - Maximum 3 requests per email and purpose per hour.
    - Minimum 60 seconds between requests.
    - Previous active challenges for the same purpose are invalidated.
    - Request limits are enforced using database row locking.
    """

    email = normalise_email(email)
    now = timezone.now()

    EmailOTPRequestLimit.objects.get_or_create(
        email=email,
        purpose=purpose,
        defaults={
            "window_started_at": now,
            "request_count": 0,
            "last_requested_at": now,
        },
    )

    request_limit = (
        EmailOTPRequestLimit.objects
        .select_for_update()
        .get(email=email, purpose=purpose)
    )

    window_expiry = (
        request_limit.window_started_at
        + timedelta(hours=1)
    )

    if now >= window_expiry:
        request_limit.window_started_at = now
        request_limit.request_count = 0

    if request_limit.request_count > 0:
        resend_available_at = (
            request_limit.last_requested_at
            + timedelta(seconds=OTP_RESEND_SECONDS)
        )

        if now < resend_available_at:
            raise ValidationError(
                "Please wait before requesting another verification code."
            )

    if request_limit.request_count >= OTP_MAX_REQUESTS_PER_HOUR:
        raise ValidationError(
            "The maximum number of verification requests has been reached. Please try again later."
        )

    request_limit.request_count += 1
    request_limit.last_requested_at = now

    request_limit.save(
        update_fields=[
            "window_started_at",
            "request_count",
            "last_requested_at",
            "updated_at",
        ]
    )

    EmailVerificationChallenge.objects.filter(
        email=email,
        purpose=purpose,
        verified_at__isnull=True,
        consumed_at__isnull=True,
    ).update(consumed_at=now)

    otp = generate_otp()

    challenge = EmailVerificationChallenge.objects.create(
        email=email,
        purpose=purpose,
        code_hash=make_password(otp),
        expires_at=now + timedelta(minutes=OTP_EXPIRY_MINUTES),
    )

    return challenge, otp


def verify_email_otp(
    *,
    email,
    otp,
    purpose=EmailVerificationChallenge.Purpose.REGISTRATION,
):
    """
    Verify an OTP belonging to a specific purpose.

    Failed attempts and expired challenges are persisted.
    Successful verification marks the challenge as verified.
    """

    email = normalise_email(email)
    now = timezone.now()
    error_message = None
    verified_challenge = None

    with transaction.atomic():

        challenge = (
            EmailVerificationChallenge.objects
            .select_for_update()
            .filter(
                email=email,
                purpose=purpose,
                verified_at__isnull=True,
                consumed_at__isnull=True,
            )
            .order_by("-created_at")
            .first()
        )

        if challenge is None:
            error_message = (
                "No active verification challenge was found."
            )

        elif challenge.expires_at <= now:
            challenge.consumed_at = now
            challenge.save(update_fields=["consumed_at"])

            error_message = (
                "The verification code has expired. Request a new code."
            )

        elif challenge.attempts >= OTP_MAX_ATTEMPTS:
            challenge.consumed_at = now
            challenge.save(update_fields=["consumed_at"])

            error_message = (
                "Maximum verification attempts exceeded. Request a new code."
            )

        elif not check_password(otp, challenge.code_hash):
            challenge.attempts += 1

            if challenge.attempts >= OTP_MAX_ATTEMPTS:
                challenge.consumed_at = now

            challenge.save(
                update_fields=["attempts", "consumed_at"]
            )

            error_message = (
                "The verification code is incorrect."
            )

        else:
            challenge.verified_at = now

            challenge.save(
                update_fields=["verified_at"]
            )

            verified_challenge = challenge

    if error_message:
        raise ValidationError(error_message)

    return verified_challenge
