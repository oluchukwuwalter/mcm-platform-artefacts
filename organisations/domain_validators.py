import ipaddress
import re

from django.conf import settings
from django.core.exceptions import ValidationError


DNS_LABEL_PATTERN = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
)


RESERVED_PLATFORM_SUBDOMAINS = {
    "www",
    "api",
    "admin",
    "app",
    "auth",
    "accounts",
    "assets",
    "static",
    "media",
    "cdn",
    "mail",
    "smtp",
    "ftp",
    "support",
    "help",
    "docs",
    "status",
    "billing",
    "dashboard",
    "portal",
    "root",
}


def normalise_hostname(hostname):
    """
    Normalise a hostname into lowercase ASCII IDNA format.

    Supports internationalised domain names.

    Rejects:
        - Empty values.
        - URLs and paths.
        - IP addresses.
        - Invalid DNS labels.
        - Hostnames exceeding 253 characters.
    """

    if not isinstance(hostname, str):
        raise ValidationError(
            "Hostname must be a string."
        )

    hostname = hostname.strip()

    if not hostname:
        raise ValidationError(
            "Hostname cannot be empty."
        )

    # Remove one optional DNS trailing dot.
    if hostname.endswith("."):
        hostname = hostname[:-1]

    if not hostname:
        raise ValidationError(
            "A valid hostname is required."
        )

    # Reject URL components, ports and user information.
    forbidden_characters = "/?#@:\\"

    if any(character in hostname for character in forbidden_characters):
        raise ValidationError(
            "Enter a hostname without a protocol, path or port."
        )

    try:

        hostname = (
            hostname.encode("idna")
            .decode("ascii")
            .lower()
        )

    except UnicodeError:

        raise ValidationError(
            "Hostname contains invalid international characters."
        )

    if len(hostname) > 253:

        raise ValidationError(
            "Hostname cannot exceed 253 characters."
        )

    labels = hostname.split(".")

    # Require a fully qualified hostname.
    if len(labels) < 2:

        raise ValidationError(
            "Enter a fully qualified hostname."
        )

    for label in labels:

        if len(label) > 63:

            raise ValidationError(
                "DNS labels cannot exceed 63 characters."
            )

        if not DNS_LABEL_PATTERN.fullmatch(label):

            raise ValidationError(
                "Hostname contains an invalid DNS label."
            )

    # IP addresses must not be registered as domain hostnames.
    try:

        ipaddress.ip_address(hostname)

    except ValueError:
        pass

    else:

        raise ValidationError(
            "IP addresses cannot be registered as domain hostnames."
        )

    return hostname


def validate_hostname(hostname):
    """
    Validate and return a normalised fully qualified hostname.
    """

    return normalise_hostname(hostname)


def validate_platform_base_domain(base_domain=None):
    """
    Validate the configured MCM platform base domain.

    Example:
        mcm.test
    """

    if base_domain is None:

        base_domain = getattr(
            settings,
            "MCM_PLATFORM_BASE_DOMAIN",
            "",
        )

    if not isinstance(base_domain, str) or not base_domain.strip():

        raise ValidationError(
            "MCM_PLATFORM_BASE_DOMAIN is not configured."
        )

    return normalise_hostname(base_domain)


def validate_subdomain_label(slug):
    """
    Validate an organisation slug as one DNS subdomain label.

    Organisation slugs must:
        - Be strings.
        - Contain only lowercase letters, numbers and hyphens.
        - Not begin or end with a hyphen.
        - Not exceed 63 characters.
        - Not use reserved platform names.
    """

    if not isinstance(slug, str):

        raise ValidationError(
            "Organisation slug must be a string."
        )

    slug = slug.strip().lower()

    if not slug:

        raise ValidationError(
            "Organisation slug cannot be empty."
        )

    if len(slug) > 63:

        raise ValidationError(
            "Organisation slug cannot exceed 63 characters for subdomain use."
        )

    if not DNS_LABEL_PATTERN.fullmatch(slug):

        raise ValidationError(
            "Organisation slug is not valid as a DNS subdomain label."
        )

    if slug in RESERVED_PLATFORM_SUBDOMAINS:

        raise ValidationError(
            "This organisation slug is reserved by the MCM platform."
        )

    return slug


def generate_platform_hostname(*, slug, base_domain=None):
    """
    Generate the fully qualified hostname for an organisation.

    Example:
        slug: professional-association
        base_domain: mcm.test

        Result:
        professional-association.mcm.test
    """

    subdomain = validate_subdomain_label(slug)

    base_domain = validate_platform_base_domain(
        base_domain
    )

    hostname = normalise_hostname(
        f"{subdomain}.{base_domain}"
    )

    return hostname