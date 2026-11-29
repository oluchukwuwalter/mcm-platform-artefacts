import secrets

from datetime import timedelta

import dns.exception
import dns.resolver

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from access_control.permissions import has_organisation_permission

from .models import Organisation, OrganisationDomain
from .tokens import generate_raw_token, hash_token

from .domain_validators import (
    normalise_hostname,
    validate_platform_base_domain,
)


# ==========================================================
# DOMAIN PERMISSIONS AND CONFIGURATION
# ==========================================================

DOMAIN_VIEW_PERMISSION = "organisation.domain.view"
DOMAIN_MANAGE_PERMISSION = "organisation.domain.manage"

DOMAIN_VERIFICATION_TTL = timedelta(hours=24)


# ==========================================================
# COMMON VALIDATION AND AUTHORISATION
# ==========================================================

def _get_organisation(organisation):
    """
    Retrieve a valid organisation instance from the database.
    """

    if not isinstance(organisation, Organisation):
        raise ValidationError(
            "A valid organisation instance is required."
        )

    try:
        return Organisation.objects.get(
            pk=organisation.pk
        )

    except Organisation.DoesNotExist:
        raise ValidationError(
            "The specified organisation does not exist."
        )


def _require_domain_permission(
    *,
    user,
    organisation,
    permission_code,
):
    """
    Enforce organisation-level domain permissions.

    PENDING and ACTIVE organisations are supported.

    SUSPENDED and CLOSED organisations are always denied.
    """

    permitted = has_organisation_permission(
        user=user,
        organisation=organisation,
        permission_code=permission_code,
        allow_pending=True,
    )

    if not permitted:
        raise PermissionDenied(
            "You do not have permission to perform "
            "this organisation domain operation."
        )


def get_organisation_domains(*, user, organisation):
    """
    Retrieve all domains belonging to an organisation.

    Requires:
        organisation.domain.view

    Security:
        - Verifies the organisation instance.
        - Enforces organisation-level domain permissions.
        - Returns domains belonging only to the specified organisation.
        - Places the primary domain first.
    """

    organisation = _get_organisation(organisation)

    _require_domain_permission(
        user=user,
        organisation=organisation,
        permission_code=DOMAIN_VIEW_PERMISSION,
    )

    return (
        OrganisationDomain.objects
        .filter(organisation=organisation)
        .order_by(
            "-is_primary",
            "domain_type",
            "hostname",
        )
    )


def build_verification_record_name(hostname):
    """
    Generate the DNS TXT verification record name.

    Example:
        _mcm-verification.www.example.com
    """

    hostname = normalise_hostname(hostname)

    return f"_mcm-verification.{hostname}"


# ==========================================================
# DNS TXT RESOLUTION
# ==========================================================

def resolve_dns_txt_records(record_name):
    """
    Resolve DNS TXT records using dnspython.

    Returns a list of decoded TXT record values.

    Handles:
        - Multiple TXT records.
        - TXT records split into multiple character strings.
        - DNS resolution failures.
        - DNS network failures.

    DNS failures are converted into Django ValidationError.
    """

    timeout = getattr(
        settings,
        "MCM_DNS_RESOLUTION_TIMEOUT_SECONDS",
        5,
    )

    resolver = dns.resolver.Resolver(
        configure=True
    )

    resolver.timeout = timeout

    try:

        answers = resolver.resolve(
            record_name,
            "TXT",
            lifetime=timeout,
        )

        values = []

        for answer in answers:

            try:

                value = b"".join(
                    answer.strings
                ).decode("utf-8")

                if value:
                    values.append(value)

            except (
                AttributeError,
                UnicodeDecodeError,
            ):
                continue

        if not values:
            raise ValidationError(
                "No valid DNS TXT verification record was found."
            )

        return values

    except dns.exception.DNSException:

        raise ValidationError(
            "The DNS TXT verification record could not be resolved."
        )

    except OSError:

        raise ValidationError(
            "A DNS network error occurred during verification."
        )


# ==========================================================
# CUSTOM DOMAIN VALIDATION
# ==========================================================

def _validate_custom_domain_hostname(hostname):
    """
    Validate that a custom hostname does not belong
    to the MCM-managed platform domain.
    """

    hostname = normalise_hostname(hostname)

    base_domain = validate_platform_base_domain()

    if (
        hostname == base_domain
        or hostname.endswith("." + base_domain)
    ):
        raise ValidationError({
            "hostname": (
                "Custom domains cannot use the MCM platform domain."
            )
        })

    return hostname


# ==========================================================
# CUSTOM DOMAIN REGISTRATION
# ==========================================================

@transaction.atomic
def register_custom_domain(
    *,
    user,
    organisation,
    hostname,
):
    """
    Register a custom hostname for an organisation.

    Creates a DNS TXT verification challenge.

    The raw token is returned once for publication
    in the organisation's DNS configuration.

    Only its SHA-256 hash is stored in PostgreSQL.

    Initial domain state:
        domain_type = CUSTOM_DOMAIN
        status = PENDING_VERIFICATION
        verification_method = DNS_TXT
        is_primary = False
    """

    # ------------------------------------------------------
    # 1. Lock and validate the organisation
    # ------------------------------------------------------

    if not isinstance(organisation, Organisation):
        raise ValidationError(
            "A valid organisation instance is required."
        )

    organisation = (
        Organisation.objects.select_for_update()
        .filter(pk=organisation.pk)
        .first()
    )

    if organisation is None:
        raise ValidationError(
            "The specified organisation does not exist."
        )

    # ------------------------------------------------------
    # 2. Enforce organisation permission
    # ------------------------------------------------------

    _require_domain_permission(
        user=user,
        organisation=organisation,
        permission_code=DOMAIN_MANAGE_PERMISSION,
    )

    # ------------------------------------------------------
    # 3. Validate custom hostname
    # ------------------------------------------------------

    hostname = _validate_custom_domain_hostname(
        hostname
    )

    # ------------------------------------------------------
    # 4. Check hostname uniqueness
    # ------------------------------------------------------

    if OrganisationDomain.objects.filter(
        hostname=hostname
    ).exists():

        raise ValidationError({
            "hostname": "This hostname is already registered."
        })

    # ------------------------------------------------------
    # 5. Generate verification challenge
    # ------------------------------------------------------

    raw_token = generate_raw_token()

    expires_at = (
        timezone.now() + DOMAIN_VERIFICATION_TTL
    )

    # ------------------------------------------------------
    # 6. Construct domain record
    # ------------------------------------------------------

    domain = OrganisationDomain(
        organisation=organisation,
        hostname=hostname,
        domain_type=(
            OrganisationDomain.DomainType.CUSTOM_DOMAIN
        ),
        status=(
            OrganisationDomain.Status.PENDING_VERIFICATION
        ),
        verification_method=(
            OrganisationDomain.VerificationMethod.DNS_TXT
        ),
        is_primary=False,
        verification_token_hash=hash_token(raw_token),
        verification_expires_at=expires_at,
    )

    domain.full_clean()

    # ------------------------------------------------------
    # 7. Persist domain transactionally
    # ------------------------------------------------------

    try:

        with transaction.atomic():

            domain.save(force_insert=True)

    except IntegrityError:

        raise ValidationError({
            "hostname": "This hostname is already registered."
        })

    # ------------------------------------------------------
    # 8. Return DNS verification instructions
    # ------------------------------------------------------

    return {
        "domain": domain,
        "verification": {
            "record_type": "TXT",
            "record_name": build_verification_record_name(
                hostname
            ),
            "record_value": raw_token,
            "expires_at": expires_at,
        },
    }


# ==========================================================
# CUSTOM DOMAIN DNS VERIFICATION
# ==========================================================

def verify_custom_domain(
    *,
    user,
    organisation,
    domain_id,
):
    """
    Verify custom-domain ownership through DNS TXT.

    The verification token is never accepted directly
    from the API request.

    It must be published in DNS.

    DNS resolution occurs outside the database transaction
    to avoid holding database locks during network operations.

    The domain and verification challenge are rechecked
    under database locks before activation.
    """

    # ------------------------------------------------------
    # 1. Validate organisation and permissions
    # ------------------------------------------------------

    organisation = _get_organisation(
        organisation
    )

    _require_domain_permission(
        user=user,
        organisation=organisation,
        permission_code=DOMAIN_MANAGE_PERMISSION,
    )

    # ------------------------------------------------------
    # 2. Retrieve domain within organisation
    # ------------------------------------------------------

    try:

        domain = OrganisationDomain.objects.get(
            pk=domain_id,
            organisation=organisation,
        )

    except OrganisationDomain.DoesNotExist:

        raise ValidationError(
            "The specified domain does not exist."
        )

    # ------------------------------------------------------
    # 3. Validate domain type and method
    # ------------------------------------------------------

    if domain.domain_type != (
        OrganisationDomain.DomainType.CUSTOM_DOMAIN
    ):
        raise ValidationError(
            "Only custom domains require DNS TXT verification."
        )

    if domain.verification_method != (
        OrganisationDomain.VerificationMethod.DNS_TXT
    ):
        raise ValidationError(
            "This domain is not configured for DNS TXT verification."
        )

    # ------------------------------------------------------
    # 4. Validate current domain lifecycle
    # ------------------------------------------------------

    if domain.status != (
        OrganisationDomain.Status.PENDING_VERIFICATION
    ):
        raise ValidationError(
            "The domain is not awaiting verification."
        )

    if not domain.verification_token_hash:
        raise ValidationError(
            "The domain verification challenge is unavailable."
        )

    now = timezone.now()

    if (
        domain.verification_expires_at is None
        or domain.verification_expires_at <= now
    ):
        raise ValidationError(
            "The domain verification challenge has expired."
        )

    # Preserve the original hostname for the DNS comparison.
    verification_hostname = domain.hostname

    # ------------------------------------------------------
    # 5. Resolve DNS TXT outside database transaction
    # ------------------------------------------------------

    record_name = build_verification_record_name(
        verification_hostname
    )

    txt_values = resolve_dns_txt_records(
        record_name
    )

    # ------------------------------------------------------
    # 6. Lock organisation and domain
    # ------------------------------------------------------

    with transaction.atomic():

        locked_organisation = (
            Organisation.objects.select_for_update()
            .get(pk=organisation.pk)
        )

        _require_domain_permission(
            user=user,
            organisation=locked_organisation,
            permission_code=DOMAIN_MANAGE_PERMISSION,
        )

        try:

            locked_domain = (
                OrganisationDomain.objects.select_for_update()
                .get(
                    pk=domain.pk,
                    organisation=locked_organisation,
                )
            )

        except OrganisationDomain.DoesNotExist:

            raise ValidationError(
                "The specified domain no longer exists."
            )

        # --------------------------------------------------
        # 7. Recheck domain state after acquiring locks
        # --------------------------------------------------

        if locked_domain.hostname != verification_hostname:
            raise ValidationError(
                "The domain hostname changed during verification. "
                "Please retry verification."
            )

        if locked_domain.domain_type != (
            OrganisationDomain.DomainType.CUSTOM_DOMAIN
        ):
            raise ValidationError(
                "Only custom domains require DNS TXT verification."
            )

        if locked_domain.verification_method != (
            OrganisationDomain.VerificationMethod.DNS_TXT
        ):
            raise ValidationError(
                "This domain is not configured for DNS TXT verification."
            )

        if locked_domain.status != (
            OrganisationDomain.Status.PENDING_VERIFICATION
        ):
            raise ValidationError(
                "The domain is no longer awaiting verification."
            )

        # --------------------------------------------------
        # 8. Recheck verification challenge and expiry
        # --------------------------------------------------

        now = timezone.now()

        if (
            not locked_domain.verification_token_hash
            or locked_domain.verification_expires_at is None
            or locked_domain.verification_expires_at <= now
        ):
            raise ValidationError(
                "The domain verification challenge has expired."
            )

        # --------------------------------------------------
        # 9. Compare DNS token against stored token hash
        # --------------------------------------------------

        expected_hash = (
            locked_domain.verification_token_hash
        )

        token_matches = any(
            secrets.compare_digest(
                hash_token(value),
                expected_hash,
            )
            for value in txt_values
        )

        if not token_matches:

            raise ValidationError(
                "The DNS TXT record does not contain the expected "
                "verification token."
            )

        # --------------------------------------------------
        # 10. Activate verified custom domain
        # --------------------------------------------------

        locked_domain.status = (
            OrganisationDomain.Status.ACTIVE
        )

        locked_domain.verified_at = now

        # Invalidate the verification challenge.
        locked_domain.verification_token_hash = None
        locked_domain.verification_expires_at = None

        locked_domain.save(
            update_fields=[
                "status",
                "verified_at",
                "verification_token_hash",
                "verification_expires_at",
                "updated_at",
            ]
        )

        return locked_domain


# ==========================================================
# LOCKED DOMAIN RETRIEVAL
# ==========================================================

def _get_locked_domain(
    *,
    user,
    organisation,
    domain_id,
):
    """
    Retrieve and lock an organisation and its domain.

    Enforces organisation-level domain-management permission.
    """

    organisation = _get_organisation(
        organisation
    )

    organisation = (
        Organisation.objects.select_for_update()
        .get(pk=organisation.pk)
    )

    _require_domain_permission(
        user=user,
        organisation=organisation,
        permission_code=DOMAIN_MANAGE_PERMISSION,
    )

    try:

        domain = (
            OrganisationDomain.objects.select_for_update()
            .get(
                pk=domain_id,
                organisation=organisation,
            )
        )

    except OrganisationDomain.DoesNotExist:

        raise ValidationError(
            "The specified domain does not exist."
        )

    return organisation, domain


# ==========================================================
# PLATFORM SUBDOMAIN PROTECTION
# ==========================================================

def _prevent_platform_domain_disable(domain):
    """
    Protect the MCM-managed platform subdomain.

    Platform-managed subdomains are permanent fallback
    hostnames and cannot be suspended or deactivated.
    """

    if domain.domain_type == (
        OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN
    ):

        raise ValidationError(
            "The MCM-managed platform subdomain cannot be "
            "suspended or deactivated."
        )


# ==========================================================
# ACTIVE DOMAIN PROTECTION
# ==========================================================

def _require_replacement_active_domain(
    *,
    organisation,
    domain,
):
    """
    Prevent suspension or deactivation from removing
    an organisation's only active domain.

    A primary domain must first be replaced explicitly.
    """

    if domain.is_primary:

        raise ValidationError(
            "Select another active domain as primary "
            "before suspending or deactivating this domain."
        )

    another_active_domain_exists = (
        OrganisationDomain.objects.filter(
            organisation=organisation,
            status=OrganisationDomain.Status.ACTIVE,
        )
        .exclude(
            pk=domain.pk
        )
        .exists()
    )

    if not another_active_domain_exists:

        raise ValidationError(
            "An organisation must retain at least one "
            "active domain."
        )


# ==========================================================
# PRIMARY DOMAIN MANAGEMENT
# ==========================================================

@transaction.atomic
def set_primary_domain(
    *,
    user,
    organisation,
    domain_id,
):
    """
    Designate an active and verified domain as primary.

    The previous primary domain is automatically demoted.

    The operation is transactional and organisation-locked.
    """

    organisation, domain = _get_locked_domain(
        user=user,
        organisation=organisation,
        domain_id=domain_id,
    )

    if domain.status != OrganisationDomain.Status.ACTIVE:

        raise ValidationError(
            "Only active domains can be designated primary."
        )

    if domain.verified_at is None:

        raise ValidationError(
            "An unverified domain cannot be designated primary."
        )

    # ------------------------------------------------------
    # Demote the existing primary domain
    # ------------------------------------------------------

    OrganisationDomain.objects.filter(
        organisation=organisation,
        is_primary=True,
    ).exclude(
        pk=domain.pk,
    ).update(
        is_primary=False,
        updated_at=timezone.now(),
    )

    # ------------------------------------------------------
    # Promote the selected domain
    # ------------------------------------------------------

    domain.is_primary = True

    domain.save(
        update_fields=[
            "is_primary",
            "updated_at",
        ]
    )

    return domain


# ==========================================================
# DOMAIN SUSPENSION
# ==========================================================

@transaction.atomic
def suspend_domain(
    *,
    user,
    organisation,
    domain_id,
):
    """
    Temporarily suspend an active custom organisation domain.

    Restrictions:
        - Only ACTIVE domains can be suspended.
        - Platform-managed domains cannot be suspended.
        - Primary domains must first be replaced.
        - An organisation must retain another active domain.
    """

    organisation, domain = _get_locked_domain(
        user=user,
        organisation=organisation,
        domain_id=domain_id,
    )

    if domain.status != OrganisationDomain.Status.ACTIVE:

        raise ValidationError(
            "Only active domains can be suspended."
        )

    # Protect the permanent MCM fallback hostname.
    _prevent_platform_domain_disable(
        domain
    )

    # Protect the primary domain and remaining active domain.
    _require_replacement_active_domain(
        organisation=organisation,
        domain=domain,
    )

    domain.status = (
        OrganisationDomain.Status.SUSPENDED
    )

    domain.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    return domain


# ==========================================================
# DOMAIN REACTIVATION
# ==========================================================

@transaction.atomic
def reactivate_domain(
    *,
    user,
    organisation,
    domain_id,
):
    """
    Reactivate a previously verified suspended domain.

    Existing verification is retained.

    DNS ownership verification does not need to be repeated.
    """

    organisation, domain = _get_locked_domain(
        user=user,
        organisation=organisation,
        domain_id=domain_id,
    )

    if domain.status != OrganisationDomain.Status.SUSPENDED:

        raise ValidationError(
            "Only suspended domains can be reactivated."
        )

    if domain.verified_at is None:

        raise ValidationError(
            "An unverified domain cannot be reactivated."
        )

    domain.status = (
        OrganisationDomain.Status.ACTIVE
    )

    domain.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    return domain


# ==========================================================
# DOMAIN DEACTIVATION
# ==========================================================

@transaction.atomic
def deactivate_domain(
    *,
    user,
    organisation,
    domain_id,
):
    """
    Permanently deactivate an organisation custom domain.

    Pending and suspended custom domains can be deactivated.

    Active custom domains must first be replaced by another
    active primary domain.

    Platform-managed domains cannot be deactivated.

    Verification challenges are invalidated.
    """

    organisation, domain = _get_locked_domain(
        user=user,
        organisation=organisation,
        domain_id=domain_id,
    )

    if domain.status == OrganisationDomain.Status.DEACTIVATED:

        raise ValidationError(
            "This domain is already deactivated."
        )

    # Protect the permanent MCM fallback hostname.
    _prevent_platform_domain_disable(
        domain
    )

    if domain.status == OrganisationDomain.Status.ACTIVE:

        _require_replacement_active_domain(
            organisation=organisation,
            domain=domain,
        )

    # ------------------------------------------------------
    # Deactivate domain
    # ------------------------------------------------------

    domain.status = (
        OrganisationDomain.Status.DEACTIVATED
    )

    domain.is_primary = False

    # Invalidate any outstanding verification challenge.
    domain.verification_token_hash = None
    domain.verification_expires_at = None

    domain.save(
        update_fields=[
            "status",
            "is_primary",
            "verification_token_hash",
            "verification_expires_at",
            "updated_at",
        ]
    )

    return domain

# ==========================================================
# PUBLIC TENANT DOMAIN RESOLUTION
# ==========================================================

def resolve_public_domain(*, hostname):
    """
    Resolve a public hostname to an eligible organisation domain.

    Resolution requirements:
        - Hostname must be valid.
        - Domain must exist.
        - Domain status must be ACTIVE.
        - Domain must have verified ownership.
        - Owning organisation must be ACTIVE.

    Security:
        - No authentication is required by this service.
        - No organisation membership is required.
        - No verification token or hash is returned.
        - Invalid, unknown and ineligible hostnames all return None.

    Returns:
        OrganisationDomain instance if eligible.
        None otherwise.
    """

    # ------------------------------------------------------
    # 1. Normalize and validate hostname
    # ------------------------------------------------------

    try:

        normalized_hostname = normalise_hostname(
            hostname
        )

    except ValidationError:

        return None

    # ------------------------------------------------------
    # 2. Resolve only eligible domains
    # ------------------------------------------------------

    domain = (
        OrganisationDomain.objects
        .select_related("organisation")
        .filter(
            hostname=normalized_hostname,
            status=OrganisationDomain.Status.ACTIVE,
            verified_at__isnull=False,
            organisation__status=Organisation.Status.ACTIVE,
        )
        .first()
    )

    return domain