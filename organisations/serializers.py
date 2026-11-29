from rest_framework import serializers

from documents.models import FileAsset
from organisations.models import (
    OrganisationApplication,
    OrganisationBranding,
    OrganisationDomain,
    Invitation,
)


class OrganisationSettingsResponseSerializer(serializers.Serializer):
    """
    Serializes organisation settings responses.
    """

    organisation_id = serializers.UUIDField()
    settings = serializers.JSONField()


class StrictSerializer(serializers.Serializer):
    """
    Reject unsupported fields instead of silently ignoring them.
    """

    def to_internal_value(self, data):

        if not isinstance(data, dict):
            raise serializers.ValidationError(
                "Expected a JSON object."
            )

        unknown_fields = set(data.keys()) - set(self.fields.keys())

        if unknown_fields:
            raise serializers.ValidationError({
                "non_field_errors": [
                    "Unsupported fields: "
                    + ", ".join(sorted(unknown_fields))
                ]
            })

        return super().to_internal_value(data)


# ============================================================
# ORGANISATION BRANDING SERIALIZERS
# ============================================================

class OrganisationBrandingAssetsUpdateSerializer(StrictSerializer):
    """
    Validates branding image references.

    Null values explicitly remove existing references.
    """

    logo = serializers.UUIDField(
        required=False,
        allow_null=True,
    )

    favicon = serializers.UUIDField(
        required=False,
        allow_null=True,
    )

    social_image = serializers.UUIDField(
        required=False,
        allow_null=True,
    )

    def validate(self, attrs):

        if not attrs:
            raise serializers.ValidationError(
                "At least one branding asset field is required."
            )

        return attrs


class OrganisationBrandingColoursUpdateSerializer(StrictSerializer):
    """
    Validates the structure of branding colour updates.

    The branding service performs hexadecimal validation.
    """

    primary_colour = serializers.JSONField(
        required=False,
    )

    secondary_colour = serializers.JSONField(
        required=False,
    )

    accent_colour = serializers.JSONField(
        required=False,
    )

    def validate(self, attrs):

        if not attrs:
            raise serializers.ValidationError(
                "At least one branding colour field is required."
            )

        return attrs


class OrganisationBrandingUpdateSerializer(StrictSerializer):
    """
    Validates partial organisation branding updates.

    Accepted top-level fields:
        assets
        colours
    """

    assets = OrganisationBrandingAssetsUpdateSerializer(
        required=False,
    )

    colours = OrganisationBrandingColoursUpdateSerializer(
        required=False,
    )

    def validate(self, attrs):

        if not attrs:
            raise serializers.ValidationError(
                "At least one branding update is required."
            )

        return attrs


class BrandingFileAssetResponseSerializer(serializers.ModelSerializer):
    """
    Exposes safe FileAsset metadata for branding responses.

    Internal storage information is deliberately excluded.
    """

    size = serializers.IntegerField(
        source="file_size",
        read_only=True,
    )

    class Meta:
        model = FileAsset

        fields = (
            "id",
            "original_filename",
            "mime_type",
            "size",
        )

        read_only_fields = fields


class OrganisationBrandingDetailsResponseSerializer(
    serializers.ModelSerializer
):
    """
    Serializes organisation branding details.
    """

    assets = serializers.SerializerMethodField()
    colours = serializers.SerializerMethodField()

    class Meta:
        model = OrganisationBranding

        fields = (
            "id",
            "assets",
            "colours",
            "created_at",
            "updated_at",
        )

        read_only_fields = fields

    def get_assets(self, obj):

        asset_fields = (
            "logo",
            "favicon",
            "social_image",
        )

        result = {}

        for field_name in asset_fields:

            asset = getattr(obj, field_name)

            if asset is None:
                result[field_name] = None
            else:
                result[field_name] = (
                    BrandingFileAssetResponseSerializer(asset).data
                )

        return result

    def get_colours(self, obj):

        return {
            "primary_colour": obj.primary_colour,
            "secondary_colour": obj.secondary_colour,
            "accent_colour": obj.accent_colour,
        }


class OrganisationBrandingResponseSerializer(serializers.Serializer):
    """
    Standard organisation branding API response.
    """

    organisation_id = serializers.UUIDField()

    branding = OrganisationBrandingDetailsResponseSerializer(
        allow_null=True,
    )


# ============================================================
# ORGANISATION DOMAIN SERIALIZERS
# ============================================================

class OrganisationDomainCreateSerializer(StrictSerializer):
    """
    Validates custom-domain registration requests.

    Only hostname is accepted.
    Domain type, status and verification method
    are controlled by the service layer.
    """

    hostname = serializers.CharField(
        max_length=253,
        trim_whitespace=True,
    )


class OrganisationDomainDetailsResponseSerializer(
    serializers.ModelSerializer
):
    """
    Exposes safe organisation domain information.

    Verification hashes and challenge tokens
    are deliberately excluded.
    """

    is_verified = serializers.BooleanField(
        read_only=True,
    )

    class Meta:
        model = OrganisationDomain

        fields = (
            "id",
            "hostname",
            "domain_type",
            "status",
            "verification_method",
            "is_primary",
            "is_verified",
            "verified_at",
            "created_at",
            "updated_at",
        )

        read_only_fields = fields


class OrganisationDomainsListResponseSerializer(
    serializers.Serializer
):
    """
    Standard response for organisation domain listing.
    """

    organisation_id = serializers.UUIDField()

    domains = OrganisationDomainDetailsResponseSerializer(
        many=True,
        read_only=True,
    )


class OrganisationDomainActionResponseSerializer(
    serializers.Serializer
):
    """
    Standard response for domain lifecycle operations.
    """

    organisation_id = serializers.UUIDField()

    domain = OrganisationDomainDetailsResponseSerializer()


class DomainVerificationInstructionsSerializer(
    serializers.Serializer
):
    """
    DNS TXT verification instructions returned
    immediately after custom-domain registration.

    The verification value is disclosed only in
    the registration response.
    """

    record_type = serializers.CharField()
    record_name = serializers.CharField()
    record_value = serializers.CharField()
    expires_at = serializers.DateTimeField()


class OrganisationDomainRegistrationResponseSerializer(
    serializers.Serializer
):
    """
    Response returned after custom-domain registration.
    """

    organisation_id = serializers.UUIDField()

    domain = OrganisationDomainDetailsResponseSerializer()

    verification = DomainVerificationInstructionsSerializer()


# ============================================================
# PUBLIC TENANT RESOLUTION SERIALIZERS
# ============================================================

class PublicTenantResolutionRequestSerializer(StrictSerializer):
    """
    Validates public tenant-resolution requests.

    Only an explicit hostname is accepted.
    """

    hostname = serializers.CharField(
        max_length=253,
        trim_whitespace=True,
    )


class PublicTenantOrganisationResponseSerializer(
    serializers.Serializer
):
    """
    Exposes the public identity of the resolved organisation.
    """

    id = serializers.UUIDField()
    slug = serializers.CharField()
    display_name = serializers.CharField()


class PublicTenantDomainResponseSerializer(
    serializers.Serializer
):
    """
    Exposes minimal information about the resolved domain.
    """

    hostname = serializers.CharField()
    domain_type = serializers.CharField()


class PublicTenantResolutionResponseSerializer(
    serializers.Serializer
):
    """
    Standard successful public tenant-resolution response.

    No verification tokens, internal hashes, or organisation
    administrative information are exposed.
    """

    organisation = PublicTenantOrganisationResponseSerializer()
    domain = PublicTenantDomainResponseSerializer()


# ============================================================
# ORGANISATION APPLICATION SERIALIZERS
# ============================================================

class OrganisationApplicationCreateSerializer(StrictSerializer):
    """
    Validates public organisation registration applications.
    """

    applicant_name = serializers.CharField(max_length=255)

    applicant_email = serializers.EmailField(max_length=254)

    applicant_phone = serializers.CharField(
        max_length=30,
        required=False,
        allow_blank=True,
        default="",
    )

    legal_name = serializers.CharField(max_length=255)

    display_name = serializers.CharField(max_length=255)

    requested_slug = serializers.SlugField(
        max_length=120,
        required=False,
        allow_blank=True,
    )

    organisation_type = serializers.ChoiceField(
        choices=OrganisationApplication._meta.get_field(
            "organisation_type"
        ).choices
    )

    registration_number = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
    )

    description = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    short_description = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
    )

    contact_email = serializers.EmailField(max_length=254)

    contact_phone = serializers.CharField(
        max_length=30,
        required=False,
        allow_blank=True,
    )

    website_url = serializers.URLField(
        max_length=500,
        required=False,
        allow_blank=True,
    )

    timezone = serializers.CharField(
        max_length=64,
        required=False,
        default="UTC",
    )

    default_currency = serializers.RegexField(
        regex=r"^[A-Za-z]{3}$",
        max_length=3,
        required=False,
        default="GBP",
    )

    def validate_applicant_name(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Applicant name cannot be empty."
            )

        return value.strip()

    def validate_legal_name(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Legal organisation name cannot be empty."
            )

        return value.strip()

    def validate_display_name(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Organisation display name cannot be empty."
            )

        return value.strip()

    def validate_applicant_email(self, value):
        return value.strip().lower()

    def validate_contact_email(self, value):
        return value.strip().lower()

    def validate_default_currency(self, value):
        return value.upper()


class OrganisationApplicationDraftUpdateSerializer(StrictSerializer):
    """
    Validates partial organisation application draft data.

    All fields are optional because applicants may save incomplete
    applications and resume them later.

    Applicant identity and email are derived from the authenticated
    account and cannot be supplied or changed through this serializer.
    """

    # Applicant information

    applicant_name = serializers.CharField(
        max_length=255,
        required=False,
    )

    applicant_phone = serializers.CharField(
        max_length=30,
        required=False,
        allow_blank=True,
    )

    # Organisation information

    legal_name = serializers.CharField(
        max_length=255,
        required=False,
    )

    display_name = serializers.CharField(
        max_length=255,
        required=False,
    )

    requested_slug = serializers.SlugField(
        max_length=120,
        required=False,
        allow_blank=True,
    )

    organisation_type = serializers.ChoiceField(
        choices=OrganisationApplication._meta.get_field(
            "organisation_type"
        ).choices,
        required=False,
    )

    registration_number = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
    )

    description = serializers.CharField(
        required=False,
        allow_blank=True,
    )

    short_description = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
    )

    # Organisation contact information

    contact_email = serializers.EmailField(
        max_length=254,
        required=False,
    )

    contact_phone = serializers.CharField(
        max_length=30,
        required=False,
        allow_blank=True,
    )

    website_url = serializers.URLField(
        max_length=500,
        required=False,
        allow_blank=True,
    )

    timezone = serializers.CharField(
        max_length=64,
        required=False,
    )

    default_currency = serializers.RegexField(
        regex=r"^[A-Za-z]{3}$",
        max_length=3,
        required=False,
    )

    def validate_applicant_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Applicant name cannot be empty."
            )

        return value

    def validate_legal_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Legal organisation name cannot be empty."
            )

        return value

    def validate_display_name(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "Organisation display name cannot be empty."
            )

        return value

    def validate_contact_email(self, value):
        return value.strip().lower()

    def validate_default_currency(self, value):
        return value.upper()


# ============================================================
# ORGANISATION INVITATION SERIALIZERS
# ============================================================

class OrganisationInvitationCreateSerializer(StrictSerializer):
    """
    Validates requests to invite an organisation member.
    """

    email = serializers.EmailField(max_length=254)
    role_id = serializers.UUIDField()

    def validate_email(self, value):
        return value.strip().lower()


class OrganisationInvitationValidateSerializer(StrictSerializer):
    """
    Validates a public invitation-token verification request.
    """

    token = serializers.CharField(
        max_length=256,
        trim_whitespace=True,
    )


class OrganisationInvitationAcceptSerializer(StrictSerializer):
    """
    Validates an authenticated invitation-acceptance request.
    """

    token = serializers.CharField(
        max_length=256,
        trim_whitespace=True,
    )


class OrganisationInvitationListItemSerializer(serializers.ModelSerializer):
    """
    Serializes individual organisation invitation records.
    """

    role = serializers.SerializerMethodField()
    invited_by = serializers.SerializerMethodField()

    class Meta:
        model = Invitation

        fields = [
            "id",
            "email",
            "role",
            "status",
            "invited_by",
            "created_at",
            "expires_at",
            "accepted_at",
        ]

        read_only_fields = fields

    def get_role(self, obj):
        if obj.role is None:
            return None

        return {
            "id": str(obj.role_id),
            "code": obj.role.code,
            "name": obj.role.name,
        }

    def get_invited_by(self, obj):
        if obj.invited_by is None:
            return None

        return {
            "id": str(obj.invited_by_id),
            "email": obj.invited_by.email,
        }