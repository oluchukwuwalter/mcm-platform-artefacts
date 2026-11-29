import uuid

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from access_control.permissions import has_organisation_permission

from documents.models import FileAsset

from .models import Organisation, OrganisationBranding
from .branding_validators import (
    validate_branding_asset,
    validate_branding_assets,
    validate_branding_colour,
)


BRANDING_VIEW_PERMISSION = "organisation.branding.view"
BRANDING_MANAGE_PERMISSION = "organisation.branding.manage"

ALLOWED_ASSET_FIELDS = {
    "logo",
    "favicon",
    "social_image",
}

ALLOWED_COLOUR_FIELDS = {
    "primary_colour",
    "secondary_colour",
    "accent_colour",
}


def _get_organisation(organisation, *, lock=False):
    """
    Retrieve an organisation from the database.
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


def _require_branding_permission(
    *,
    user,
    organisation,
    permission_code,
):
    """
    Enforce organisation-level branding permissions.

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
            "organisation branding operation."
        )


def _validate_mapping(value, *, allowed_fields, field_name):
    """
    Validate a dictionary containing only supported fields.
    """

    if not isinstance(value, dict):
        raise ValidationError({
            field_name: "This value must be a JSON object."
        })

    unknown_fields = set(value.keys()) - allowed_fields

    if unknown_fields:
        raise ValidationError({
            field_name: (
                "Unsupported fields: "
                + ", ".join(sorted(unknown_fields))
            )
        })


def _resolve_branding_assets(*, organisation, asset_ids):
    """
    Retrieve and lock branding FileAsset records.

    Asset identifiers are resolved within the organisation.
    Missing and cross-organisation assets produce the same
    validation response to avoid exposing other tenants' assets.
    """

    resolved_assets = {}

    parsed_ids = {}

    for field_name, asset_id in asset_ids.items():

        if asset_id is None:
            resolved_assets[field_name] = None
            continue

        try:
            parsed_ids[field_name] = uuid.UUID(str(asset_id))

        except (ValueError, TypeError, AttributeError):
            raise ValidationError({
                field_name: "A valid FileAsset UUID is required."
            })

    requested_ids = set(parsed_ids.values())

    assets = FileAsset.objects.select_for_update().filter(
        id__in=requested_ids,
        organisation=organisation,
    )

    assets_by_id = {
        asset.id: asset
        for asset in assets
    }

    for field_name, asset_id in parsed_ids.items():

        asset = assets_by_id.get(asset_id)

        if asset is None:
            raise ValidationError({
                field_name: (
                    "The requested branding image does not exist "
                    "or does not belong to this organisation."
                )
            })

        validate_branding_asset(
            organisation=organisation,
            asset=asset,
            field_name=field_name,
        )

        resolved_assets[field_name] = asset

    return resolved_assets


@transaction.atomic
def get_or_create_organisation_branding(*, user, organisation):
    """
    Retrieve or initialise an organisation branding record.

    Requires organisation.branding.manage permission.
    """

    organisation = _get_organisation(
        organisation,
        lock=True,
    )

    _require_branding_permission(
        user=user,
        organisation=organisation,
        permission_code=BRANDING_MANAGE_PERMISSION,
    )

    branding, _ = OrganisationBranding.objects.get_or_create(
        organisation=organisation,
    )

    return branding


def get_organisation_branding(*, user, organisation):
    """
    Retrieve organisation branding without modifying the database.

    Requires organisation.branding.view permission.

    Returns None when no branding record exists.
    """

    organisation = _get_organisation(organisation)

    _require_branding_permission(
        user=user,
        organisation=organisation,
        permission_code=BRANDING_VIEW_PERMISSION,
    )

    return (
        OrganisationBranding.objects
        .filter(organisation=organisation)
        .select_related(
            "organisation",
            "logo",
            "favicon",
            "social_image",
        )
        .first()
    )


@transaction.atomic
def update_organisation_branding(
    *,
    user,
    organisation,
    assets=None,
    colours=None,
):
    """
    Create or update organisation branding.

    Assets:
        Dictionary of FileAsset UUIDs.
        Supported keys: logo, favicon, social_image.
        None clears an existing reference.

    Colours:
        Dictionary of hexadecimal colour values.
        Supported keys: primary_colour,
        secondary_colour, accent_colour.

    Only explicitly supplied fields are changed.

    Assigning a validated image explicitly publishes it
    by changing its visibility to PUBLIC.
    """

    if assets is None and colours is None:
        raise ValidationError(
            "At least one branding asset or colour update is required."
        )

    if assets is not None:
        _validate_mapping(
            assets,
            allowed_fields=ALLOWED_ASSET_FIELDS,
            field_name="assets",
        )

    if colours is not None:
        _validate_mapping(
            colours,
            allowed_fields=ALLOWED_COLOUR_FIELDS,
            field_name="colours",
        )

    organisation = _get_organisation(
        organisation,
        lock=True,
    )

    _require_branding_permission(
        user=user,
        organisation=organisation,
        permission_code=BRANDING_MANAGE_PERMISSION,
    )

    # Resolve and lock the proposed FileAsset records.
    resolved_assets = {}

    if assets is not None:
        resolved_assets = _resolve_branding_assets(
            organisation=organisation,
            asset_ids=assets,
        )

        validate_branding_assets(
            organisation=organisation,
            assets=resolved_assets,
        )

    # Validate colours before changing persistent state.
    validated_colours = {}

    if colours is not None:

        for field_name, value in colours.items():

            validated_colours[field_name] = (
                validate_branding_colour(
                    value,
                    field_name=field_name,
                )
            )

    # Retrieve or create the branding record.
    branding = (
        OrganisationBranding.objects.select_for_update()
        .filter(organisation=organisation)
        .first()
    )

    if branding is None:
        branding = OrganisationBranding(
            organisation=organisation,
        )

    # Assign proposed assets.
    for field_name, asset in resolved_assets.items():
        setattr(branding, field_name, asset)

    # Assign validated colours.
    for field_name, value in validated_colours.items():
        setattr(branding, field_name, value)

    # Explicitly publish the approved branding images.
    unique_assets = {
        asset.id: asset
        for asset in resolved_assets.values()
        if asset is not None
    }

    for asset in unique_assets.values():

        if asset.visibility != FileAsset.Visibility.PUBLIC:

            asset.visibility = FileAsset.Visibility.PUBLIC

            asset.save(
                update_fields=[
                    "visibility",
                    "updated_at",
                ]
            )

    # Perform full model and relationship validation.
    branding.full_clean()

    branding.save()

    return branding