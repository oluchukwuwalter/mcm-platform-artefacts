from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from access_control.permissions import has_platform_permission

from .models import Organisation, OrganisationDomain
from .domain_validators import (
    generate_platform_hostname,
    validate_subdomain_label,
    validate_platform_base_domain,
)


ORGANISATION_CREATE_PERMISSION = "organisation.create"


@transaction.atomic
def provision_organisation(
    *,
    user,
    legal_name,
    display_name,
    slug,
    organisation_type,
    default_currency,
    registration_number=None,
    description="",
    short_description="",
    contact_email=None,
    contact_phone=None,
    website_url=None,
    timezone_name="UTC",
):
    """
    Create an organisation and its initial MCM platform subdomain.

    Requirements:
        - Authenticated active platform administrator.
        - organisation.create platform permission.
        - Valid organisation slug.
        - Configured MCM platform base domain.

    Behaviour:
        - Creates the organisation in PENDING status.
        - Generates its platform hostname.
        - Creates its initial primary domain.
        - Marks the platform domain as system-verified.
        - Activates the domain record.
        - Commits both records in one transaction.

    The organisation and domain are created together or neither
    is committed.
    """

    # --------------------------------------------------
    # 1. Platform authorisation
    # --------------------------------------------------

    if not has_platform_permission(
        user=user,
        permission_code=ORGANISATION_CREATE_PERMISSION,
    ):
        raise PermissionDenied(
            "You do not have permission to create organisations."
        )

    # --------------------------------------------------
    # 2. Validate and normalise the platform hostname
    # --------------------------------------------------

    validated_slug = validate_subdomain_label(slug)

    base_domain = validate_platform_base_domain()

    hostname = generate_platform_hostname(
        slug=validated_slug,
        base_domain=base_domain,
    )

    # --------------------------------------------------
    # 3. Normalise organisation attributes
    # --------------------------------------------------

    if not isinstance(default_currency, str):
        raise ValidationError({
            "default_currency": "Currency must be a string."
        })

    default_currency = default_currency.strip().upper()

    # --------------------------------------------------
    # 4. Check existing records
    # --------------------------------------------------

    if Organisation.objects.filter(
        slug=validated_slug
    ).exists():
        raise ValidationError({
            "slug": "An organisation with this slug already exists."
        })

    if OrganisationDomain.objects.filter(
        hostname=hostname
    ).exists():
        raise ValidationError({
            "hostname": "This platform hostname is already registered."
        })

    # --------------------------------------------------
    # 5. Create organisation and domain transactionally
    # --------------------------------------------------

    try:

        with transaction.atomic():

            organisation = Organisation(
                legal_name=legal_name,
                display_name=display_name,
                slug=validated_slug,
                organisation_type=organisation_type,
                default_currency=default_currency,
                registration_number=registration_number,
                description=description,
                short_description=short_description,
                contact_email=contact_email,
                contact_phone=contact_phone,
                website_url=website_url,
                timezone=timezone_name,
                status=Organisation.Status.PENDING,
            )

            # Run model and field validation before persistence.
            organisation.full_clean()

            organisation.save(force_insert=True)

            # Platform-managed domains are verified by MCM itself.
            verified_at = timezone.now()

            domain = OrganisationDomain(
                organisation=organisation,
                hostname=hostname,
                domain_type=(
                    OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN
                ),
                status=OrganisationDomain.Status.ACTIVE,
                verification_method=(
                    OrganisationDomain.VerificationMethod.SYSTEM
                ),
                is_primary=True,
                verified_at=verified_at,
            )

            domain.full_clean()

            domain.save(force_insert=True)

            return organisation

    except IntegrityError:

        # The database unique constraints remain authoritative
        # under concurrent organisation provisioning requests.

        if Organisation.objects.filter(
            slug=validated_slug
        ).exists():
            raise ValidationError({
                "slug": "An organisation with this slug already exists."
            })

        if OrganisationDomain.objects.filter(
            hostname=hostname
        ).exists():
            raise ValidationError({
                "hostname": "This platform hostname is already registered."
            })

        raise