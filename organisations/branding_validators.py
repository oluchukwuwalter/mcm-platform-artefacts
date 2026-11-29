import re

from django.core.exceptions import ValidationError

from documents.models import FileAsset


BRANDING_COLOUR_PATTERN = re.compile(
    r"^#[0-9A-Fa-f]{6}$"
)


def validate_branding_colour(value, *, field_name):
    """
    Validate and normalise a hexadecimal branding colour.

    Empty values are permitted.
    Non-empty values must use six-digit hexadecimal notation.
    """

    if value is None:
        return ""

    if not isinstance(value, str):
        raise ValidationError({
            field_name: "Branding colour must be a string."
        })

    value = value.strip()

    if value == "":
        return ""

    if not BRANDING_COLOUR_PATTERN.fullmatch(value):
        raise ValidationError({
            field_name: (
                "Enter a valid six-digit hexadecimal colour, "
                "such as #1A73E8."
            )
        })

    return value.upper()


def validate_branding_asset(
    *,
    organisation,
    asset,
    field_name,
):
    """
    Validate that a proposed branding asset:

    - Is a FileAsset instance.
    - Belongs to the specified organisation.
    - Uses the IMAGE category.
    - Has ACTIVE status.
    - Has not been soft-deleted.

    PRIVATE visibility is permitted at this stage because
    the branding service will explicitly publish the image
    after successful validation.
    """

    if asset is None:
        return

    if not isinstance(asset, FileAsset):
        raise ValidationError({
            field_name: "A valid FileAsset instance is required."
        })

    if not asset.pk:
        raise ValidationError({
            field_name: "The branding image must be saved first."
        })

    if asset.organisation_id != organisation.pk:
        raise ValidationError({
            field_name: (
                "The branding image must belong to "
                "the same organisation."
            )
        })

    if asset.category != FileAsset.Category.IMAGE:
        raise ValidationError({
            field_name: (
                "Branding assets must use the IMAGE category."
            )
        })

    if asset.status != FileAsset.Status.ACTIVE:
        raise ValidationError({
            field_name: (
                "Only active images can be assigned to branding."
            )
        })

    if asset.deleted_at is not None:
        raise ValidationError({
            field_name: (
                "Deleted images cannot be assigned to branding."
            )
        })

    return asset


def validate_branding_assets(
    *,
    organisation,
    assets,
):
    """
    Validate multiple branding asset references.

    Expected dictionary keys:
        logo
        favicon
        social_image
    """

    allowed_fields = {
        "logo",
        "favicon",
        "social_image",
    }

    unknown_fields = set(assets.keys()) - allowed_fields

    if unknown_fields:
        raise ValidationError({
            "assets": (
                "Unsupported branding asset fields: "
                + ", ".join(sorted(unknown_fields))
            )
        })

    for field_name, asset in assets.items():

        validate_branding_asset(
            organisation=organisation,
            asset=asset,
            field_name=field_name,
        )

    return assets