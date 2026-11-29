import json
import logging
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils import timezone

from accounts.models import EmailVerificationChallenge
from accounts.verification_services import (
    create_email_verification_challenge,
)


logger = logging.getLogger(__name__)


_RESEND_ERROR_DIAGNOSTICS = {
    "invalid_idempotency_key": "The request idempotency key is invalid.",
    "validation_error": "Check request fields and verify the sender domain matches the verified domain.",
    "missing_api_key": "The Resend request was missing its API key.",
    "restricted_api_key": "The Resend API key is restricted or inactive.",
    "suspended_api_key": "The Resend API key is suspended.",
    "email_above_quota": "The requested email is above the account quota.",
    "invalid_permission": "The Resend credential lacks required permissions.",
    "not_found": "The requested Resend resource was not found.",
    "method_not_allowed": "The HTTP method is not supported by the Resend endpoint.",
    "concurrent_idempotent_requests": "A request with this idempotency key is still in progress.",
    "forge_not_enabled": "The requested domain feature is not enabled.",
    "invalid_idempotent_request": "The idempotency key was reused with a different request.",
    "resource_locked": "The requested Resend resource is currently locked.",
    "forge_unavailable": "The requested domain feature is unavailable.",
    "invalid_attachment": "The email attachment request is invalid.",
    "invalid_parameter": "A Resend request parameter is invalid.",
    "missing_required_field": "A required Resend request field is missing.",
    "missing_required_parameter": "A required Resend request parameter is missing.",
    "return_path_unavailable": "The requested return path is unavailable.",
    "daily_quota_exceeded": "The daily Resend email quota was exceeded.",
    "monthly_quota_exceeded": "The monthly Resend email quota was exceeded.",
    "rate_limit_exceeded": "The Resend API rate limit was exceeded.",
    "application_error": "Resend reported an internal application error.",
    "dns_lookup_failed": "Resend could not complete a DNS lookup.",
    "service_unavailable": "The Resend service is temporarily unavailable.",
}
_UNKNOWN_RESEND_ERROR = "unknown_error"
_UNKNOWN_RESEND_DIAGNOSTIC = "Resend returned an unrecognised error response."
_RESEND_DIAGNOSTIC_BODY_LIMIT = 8192
_RESEND_DIAGNOSTIC_MAX_FIELDS = 32
_RESEND_SAFE_FIELD_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_RESEND_403_MESSAGE_DIAGNOSTICS = (
    (
        "only send testing emails to your own email address",
        "validation_error",
        "Resend sandbox sending is restricted to the account owner's email address.",
    ),
    (
        "domain is not verified",
        "validation_error",
        "The configured sender domain is not verified in Resend.",
    ),
    (
        "not authorized to send emails from",
        "validation_error",
        "The configured sender domain is not authorized for this Resend account.",
    ),
    (
        "not authorized to send from",
        "validation_error",
        "The configured sender domain is not authorized for this Resend account.",
    ),
)


def _parse_resend_error_response(response_body, status_code=None):
    """Return a recognised Resend error code and a fixed safe diagnostic."""

    try:
        if isinstance(response_body, bytes):
            response_body = response_body.decode("utf-8", errors="replace")
        payload = json.loads(response_body)
    except (TypeError, ValueError):
        return _UNKNOWN_RESEND_ERROR, _UNKNOWN_RESEND_DIAGNOSTIC

    if not isinstance(payload, dict):
        return _UNKNOWN_RESEND_ERROR, _UNKNOWN_RESEND_DIAGNOSTIC

    error = payload.get("error")
    provider_message = payload.get("message")
    if not isinstance(provider_message, str):
        if isinstance(error, dict):
            provider_message = error.get("message")
        elif isinstance(error, str):
            provider_message = error

    if status_code == 403 and isinstance(provider_message, str):
        normalised_message = provider_message.casefold()
        for phrase, code, diagnostic in _RESEND_403_MESSAGE_DIAGNOSTICS:
            if phrase in normalised_message:
                return code, diagnostic

    candidate_codes = [
        payload.get("name"),
        payload.get("code"),
        payload.get("type"),
    ]

    if isinstance(error, dict):
        candidate_codes.extend(
            (error.get("name"), error.get("code"), error.get("type"))
        )
    elif isinstance(error, str):
        # Some Resend errors use this field for prose instead of the code.
        # It is accepted only if it exactly matches a recognised identifier.
        candidate_codes.append(error)
    elif "error" in payload and error is not None:
        return _UNKNOWN_RESEND_ERROR, _UNKNOWN_RESEND_DIAGNOSTIC

    for code in candidate_codes:
        if isinstance(code, str) and code in _RESEND_ERROR_DIAGNOSTICS:
            return code, _RESEND_ERROR_DIAGNOSTICS[code]

    return _UNKNOWN_RESEND_ERROR, _UNKNOWN_RESEND_DIAGNOSTIC


def _resend_error_shape(response_body, content_type):
    """Return bounded response metadata without retaining provider values."""

    content_type = _safe_resend_content_type(content_type)
    parsed = False
    payload = None
    try:
        if isinstance(response_body, bytes):
            decoded_body = response_body.decode("utf-8", errors="replace")
        else:
            decoded_body = response_body
        payload = json.loads(decoded_body)
        parsed = True
    except (TypeError, ValueError):
        pass

    fields = []
    if parsed and isinstance(payload, dict):
        for key in payload:
            if isinstance(key, str) and _RESEND_SAFE_FIELD_NAME.fullmatch(key):
                fields.append(key)
            else:
                fields.append("<redacted_key>")
        fields = sorted(fields)
        if len(fields) > _RESEND_DIAGNOSTIC_MAX_FIELDS:
            fields = fields[:_RESEND_DIAGNOSTIC_MAX_FIELDS] + ["<truncated>"]

    field_types = {}
    for key in ("name", "code", "type", "error", "message"):
        if not parsed or not isinstance(payload, dict) or key not in payload:
            field_types[key] = "absent"
            continue
        value = payload[key]
        if value is None:
            value_type = "null"
        elif isinstance(value, bool):
            value_type = "boolean"
        elif isinstance(value, str):
            value_type = "string"
        elif isinstance(value, (int, float)):
            value_type = "number"
        elif isinstance(value, list):
            value_type = "array"
        else:
            value_type = "object"
        field_types[key] = value_type

    return {
        "content_type": content_type,
        "body_length_bytes": len(response_body) if isinstance(response_body, bytes) else 0,
        "json_parsed": parsed,
        "top_level_fields": fields,
        "field_types": field_types,
    }


def _safe_resend_content_type(value):
    if not isinstance(value, str) or not value:
        return "missing"
    # Content-Type is a header, but treat it as untrusted and log only a
    # syntactically valid media type plus an optional simple charset.
    parts = [part.strip() for part in value.split(";")]
    media_type = parts[0]
    if not re.fullmatch(r"[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+", media_type):
        return "invalid"
    safe_type = media_type.lower()
    if len(parts) > 1:
        charset_match = re.fullmatch(r"charset\s*=\s*([A-Za-z0-9._-]+)", parts[1], re.IGNORECASE)
        if charset_match:
            safe_type += "; charset=" + charset_match.group(1).lower()
    return safe_type[:128]


def _send_email_via_resend(subject, message, recipient):
    """
    Deliver a plain-text email through the Resend HTTPS API.
    """

    api_key = settings.RESEND_API_KEY

    if not api_key:
        logger.error("Resend email request failed: API key is not configured.")
        raise RuntimeError("Resend API key is not configured.")

    payload = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [recipient],
        "subject": subject,
        "text": message,
    }

    request = Request(
        url="https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "MCM-Platform/1.0",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=15) as response:
            if response.status not in (200, 201):
                logger.warning(
                    "Resend email request failed: unexpected HTTP status %s.",
                    response.status,
                )
                raise RuntimeError(
                    f"Resend returned unexpected HTTP status: {response.status}"
                )

            result = json.loads(response.read().decode("utf-8"))
            logger.info(
                "Resend accepted an email request (HTTP %s).",
                response.status,
            )
            return result

    except HTTPError as exc:
        try:
            response_body = exc.read(_RESEND_DIAGNOSTIC_BODY_LIMIT)
        except Exception:
            response_body = b""
        headers = exc.headers
        try:
            content_type = headers.get("Content-Type") if headers else None
        except Exception:
            content_type = None
        shape = _resend_error_shape(response_body, content_type)
        logger.warning(
            "Resend HTTP error diagnostics: status=%s content_type=%s "
            "body_length_bytes=%s json_parsed=%s top_level_fields=%s "
            "field_types=%s",
            exc.code,
            shape["content_type"],
            shape["body_length_bytes"],
            shape["json_parsed"],
            json.dumps(shape["top_level_fields"], separators=(",", ":")),
            json.dumps(shape["field_types"], separators=(",", ":")),
        )
        raise RuntimeError(
            f"Resend rejected the email request (HTTP {exc.code})."
        ) from None

    except URLError as exc:
        logger.warning(
            "Resend email request could not connect (%s).",
            type(exc.reason).__name__,
        )
        raise RuntimeError(
            "Could not connect to the Resend email API."
        ) from None

    except Exception as exc:
        logger.warning(
            "Resend email request failed (%s).",
            type(exc).__name__,
        )
        raise RuntimeError("Resend email request failed.") from None


def send_registration_otp(email):
    """
    Generate and deliver an organisation registration OTP.

    If email delivery fails, invalidate the generated challenge.
    """

    challenge, otp = create_email_verification_challenge(email)

    subject = "Verify your email address - MCM Platform"

    message = f"""
Hello,

Thank you for registering with Multisims Membership
and Certification Management Platform (MCM).

Your email verification code is:

{otp}

This code expires in 10 minutes.

SECURITY NOTICE:
- Do not share this verification code with anyone.
- MCM staff will never ask you to disclose your OTP.
- If you did not request this code, you can ignore this email.

If your verification code expires, you can request another
code through the MCM registration page.

Regards,
MCM Platform Team
Multisims Technologies
"""

    try:
        _send_email_via_resend(
            subject=subject,
            message=message,
            recipient=challenge.email,
        )

    except Exception:
        EmailVerificationChallenge.objects.filter(
            pk=challenge.pk,
            verified_at__isnull=True,
            consumed_at__isnull=True,
        ).update(
            consumed_at=timezone.now()
        )
        raise

    return {
        "email": challenge.email,
        "expires_at": challenge.expires_at,
    }


def send_password_reset_otp(email):
    """
    Generate and deliver a password-reset OTP.

    If email delivery fails, invalidate the generated challenge.
    """

    challenge, otp = create_email_verification_challenge(
        email,
        purpose=EmailVerificationChallenge.Purpose.PASSWORD_RESET,
    )

    subject = "Password Reset Code - MCM Platform"

    message = f"""
Hello,

We received a request to reset your MCM Platform account password.

Your password-reset verification code is:

{otp}

This code expires in 10 minutes.

SECURITY NOTICE:
- Do not share this verification code with anyone.
- MCM staff will never ask you to disclose your OTP.
- If you did not request a password reset, ignore this email.
  Your existing password will remain unchanged.

After verifying this code, you will be able to create a new password.

Regards,
MCM Platform Team
Multisims Technologies
"""

    try:
        _send_email_via_resend(
            subject=subject,
            message=message,
            recipient=challenge.email,
        )

    except Exception:
        EmailVerificationChallenge.objects.filter(
            pk=challenge.pk,
            verified_at__isnull=True,
            consumed_at__isnull=True,
        ).update(
            consumed_at=timezone.now()
        )
        raise

    return {
        "email": challenge.email,
        "expires_at": challenge.expires_at,
    }
