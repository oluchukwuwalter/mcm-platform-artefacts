import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings


TURNSTILE_VERIFY_URL = (
    "https://challenges.cloudflare.com/turnstile/v0/siteverify"
)


class TurnstileVerificationError(Exception):
    """Raised when Turnstile verification cannot be completed."""


def verify_turnstile_token(token):
    """
    Verify a Cloudflare Turnstile token using Siteverify.

    Returns:
        True: Token successfully verified.
        False: Token rejected.

    Raises:
        TurnstileVerificationError: Verification could not be completed.
    """

    if not token or not isinstance(token, str):
        return False

    if len(token) > 2048:
        return False

    secret_key = settings.TURNSTILE_SECRET_KEY

    if not secret_key:
        raise TurnstileVerificationError(
            "Turnstile secret key is not configured."
        )

    payload = urlencode({
        "secret": secret_key,
        "response": token,
    }).encode("utf-8")

    request = Request(
        TURNSTILE_VERIFY_URL,
        data=payload,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=10) as response:
            result = json.loads(response.read().decode("utf-8"))

    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        raise TurnstileVerificationError(
            "Unable to verify CAPTCHA at this time."
        )

    if not isinstance(result, dict):
        raise TurnstileVerificationError(
            "Invalid response received from CAPTCHA verification."
    )

    return result.get("success") is True