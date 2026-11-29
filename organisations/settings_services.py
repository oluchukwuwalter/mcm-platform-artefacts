from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from access_control.permissions import has_organisation_permission

from .models import Organisation, OrganisationSettings
from .settings_schema import get_default_organisation_settings
from .settings_validators import validate_organisation_settings


SETTINGS_VIEW_PERMISSION = "organisation.settings.view"
SETTINGS_MANAGE_PERMISSION = "organisation.settings.manage"


def _get_organisation(organisation, *, lock=False):
    """
    Retrieve an organisation from the database.

    When lock=True, acquire a database row lock.
    The locking version must be called inside transaction.atomic().
    """

    if not isinstance(organisation, Organisation):
        raise ValidationError(
            "A valid organisation instance is required."
        )

    queryset = Organisation.objects.all()

    if lock:
        queryset = queryset.select_for_update()

    try:
        return queryset.get(pk=organisation.pk)

    except Organisation.DoesNotExist:
        raise ValidationError(
            "The specified organisation does not exist."
        )


def _require_settings_permission(
    *,
    user,
    organisation,
    permission_code,
):
    """
    Enforce organisation-level RBAC permissions.

    PENDING and ACTIVE organisations are eligible.
    SUSPENDED and CLOSED organisations are denied.
    """

    permitted = has_organisation_permission(
        user=user,
        organisation=organisation,
        permission_code=permission_code,
        allow_pending=True,
    )

    if not permitted:
        raise PermissionDenied(
            "You do not have permission to perform this "
            "organisation settings operation."
        )


def _get_or_create_settings_record(*, organisation):
    """
    Retrieve or initialise an organisation settings record.

    Existing non-empty configurations are never overwritten
    during initialisation.

    Existing configurations are validated before being returned.
    """

    defaults = get_default_organisation_settings()

    settings_record, created = (
        OrganisationSettings.objects.select_for_update().get_or_create(
            organisation=organisation,
            defaults={"settings": defaults},
        )
    )

    if not created and settings_record.settings == {}:
        settings_record.settings = defaults

        settings_record.save(
            update_fields=["settings", "updated_at"]
        )

    elif not created:
        validate_organisation_settings(
            settings_record.settings
        )

    return settings_record


@transaction.atomic
def get_or_create_organisation_settings(*, user, organisation):
    """
    Retrieve or initialise organisation settings.

    Requires organisation.settings.manage permission.
    """

    organisation = _get_organisation(
        organisation,
        lock=True,
    )

    _require_settings_permission(
        user=user,
        organisation=organisation,
        permission_code=SETTINGS_MANAGE_PERMISSION,
    )

    return _get_or_create_settings_record(
        organisation=organisation
    )


def get_organisation_settings(*, user, organisation):
    """
    Read organisation settings without modifying the database.

    Requires organisation.settings.view permission.

    If no settings record exists, return the approved defaults
    without creating a database record.

    Returns a validated settings dictionary.
    """

    organisation = _get_organisation(organisation)

    _require_settings_permission(
        user=user,
        organisation=organisation,
        permission_code=SETTINGS_VIEW_PERMISSION,
    )

    settings_record = OrganisationSettings.objects.filter(
        organisation=organisation
    ).first()

    if settings_record is None or settings_record.settings == {}:
        return get_default_organisation_settings()

    return validate_organisation_settings(
        settings_record.settings
    )


@transaction.atomic
def update_organisation_settings(
    *,
    user,
    organisation,
    settings,
):
    """
    Replace the complete organisation settings configuration.

    Partial configuration replacement is deliberately not supported.

    Authorisation is checked before validating the submitted payload.
    """

    organisation = _get_organisation(
        organisation,
        lock=True,
    )

    _require_settings_permission(
        user=user,
        organisation=organisation,
        permission_code=SETTINGS_MANAGE_PERMISSION,
    )

    validated_settings = validate_organisation_settings(
        settings
    )

    settings_record, created = (
        OrganisationSettings.objects.select_for_update().get_or_create(
            organisation=organisation,
            defaults={"settings": validated_settings},
        )
    )

    if not created:
        settings_record.settings = validated_settings

        settings_record.save(
            update_fields=["settings", "updated_at"]
        )

    return settings_record

@transaction.atomic
def reset_organisation_settings(*, user, organisation):
    """
    Restore the approved default configuration.

    Requires organisation.settings.manage permission.
    """

    organisation = _get_organisation(
        organisation,
        lock=True,
    )

    _require_settings_permission(
        user=user,
        organisation=organisation,
        permission_code=SETTINGS_MANAGE_PERMISSION,
    )

    defaults = get_default_organisation_settings()

    settings_record, created = (
        OrganisationSettings.objects.select_for_update().get_or_create(
            organisation=organisation,
            defaults={"settings": defaults},
        )
    )

    if not created:
        settings_record.settings = defaults

        settings_record.save(
            update_fields=["settings", "updated_at"]
        )

    return settings_record