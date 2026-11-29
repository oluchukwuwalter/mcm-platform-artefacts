import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Organisation(TimeStampedModel):

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"
        CLOSED = "CLOSED", "Closed"

    class OrganisationType(models.TextChoices):
        ASSOCIATION = "ASSOCIATION", "Association"
        INSTITUTE = "INSTITUTE", "Institute"
        CERTIFICATION_BODY = "CERTIFICATION_BODY", "Certification body"
        PROFESSIONAL_BODY = "PROFESSIONAL_BODY", "Professional body"
        OTHER = "OTHER", "Other"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    legal_name = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    short_description = models.CharField(max_length=500, blank=True)
    slug = models.SlugField(max_length=120, unique=True)

    registration_number = models.CharField(
        max_length=100,
        blank=True,
        null=True,
    )

    organisation_type = models.CharField(
        max_length=50,
        choices=OrganisationType.choices,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    contact_email = models.EmailField(
        max_length=254,
        blank=True,
        null=True,
    )

    contact_phone = models.CharField(
        max_length=30,
        blank=True,
        null=True,
    )

    website_url = models.URLField(
        max_length=500,
        blank=True,
        null=True,
    )

    timezone = models.CharField(
        max_length=64,
        default="UTC",
    )

    default_currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                r"^[A-Z]{3}$",
                "Enter a three-letter uppercase ISO currency code.",
            )
        ],
    )

    activated_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    class Meta:
        db_table = "organisations_organisation"

        indexes = [
            models.Index(
                fields=["status"],
                name="ix_org_status",
            ),
            models.Index(
                fields=["legal_name"],
                name="ix_org_legal_name",
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "PENDING",
                        "ACTIVE",
                        "SUSPENDED",
                        "CLOSED",
                    ]
                ),
                name="ck_org_status_valid",
            ),
        ]

    def save(self, *args, **kwargs):
        self.slug = self.slug.strip().lower()
        self.default_currency = self.default_currency.strip().upper()

        super().save(*args, **kwargs)

    def __str__(self):
        return self.display_name


class OrganisationMembership(TimeStampedModel):

    class Status(models.TextChoices):
        INVITED = "INVITED", "Invited"
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"
        REMOVED = "REMOVED", "Removed"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="user_memberships",
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="organisation_memberships",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.INVITED,
    )

    invited_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    joined_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    removed_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    class Meta:
        db_table = "organisations_organisationmembership"

        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "user"],
                name="uq_orgmembership_org_user",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "INVITED",
                        "ACTIVE",
                        "SUSPENDED",
                        "REMOVED",
                    ]
                ),
                name="ck_orgmembership_status_valid",
            ),
        ]

        indexes = [
            models.Index(
                fields=["organisation", "status"],
                name="ix_orgmember_org_status",
            ),
            models.Index(
                fields=["user", "status"],
                name="ix_orgmember_user_status",
            ),
        ]

    def __str__(self):
        return f"{self.user} @ {self.organisation}"


class OrganisationSettings(TimeStampedModel):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.OneToOneField(
        Organisation,
        on_delete=models.CASCADE,
        related_name="settings",
    )

    settings = models.JSONField(
        default=dict,
        blank=True,
    )

    class Meta:
        db_table = "organisations_organisationsettings"


class Invitation(models.Model):

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        EXPIRED = "EXPIRED", "Expired"
        REVOKED = "REVOKED", "Revoked"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="invitations",
    )

    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_organisation_invitations",
    )

    role = models.ForeignKey(
        "access_control.Role",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="organisation_invitations",
    )

    email = models.EmailField(max_length=254)

    token_hash = models.CharField(
        max_length=128,
        unique=True,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    expires_at = models.DateTimeField()

    accepted_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "organisations_invitation"

        indexes = [
            models.Index(
                fields=["organisation", "email", "status"],
                name="ix_invite_org_email_status",
            ),
        ]

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()

        super().save(*args, **kwargs)

    @property
    def is_expired(self):
        return self.expires_at <= timezone.now()


class InvitationEvent(models.Model):

    class EventType(models.TextChoices):
        CREATED = "CREATED", "Created"
        SENT = "SENT", "Sent"
        RESENT = "RESENT", "Resent"
        REVOKED = "REVOKED", "Revoked"
        ACCEPTED = "ACCEPTED", "Accepted"
        EXPIRED = "EXPIRED", "Expired"
        DELIVERY_FAILED = "DELIVERY_FAILED", "Delivery Failed"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    invitation = models.ForeignKey(
        Invitation,
        on_delete=models.CASCADE,
        related_name="events",
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="invitation_events",
    )

    event_type = models.CharField(
        max_length=20,
        choices=EventType.choices,
    )

    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="organisation_invitation_events",
    )

    metadata = models.JSONField(
        default=dict,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "organisations_invitationevent"

        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["organisation", "event_type", "created_at"],
                name="ix_inviteevent_org_type_date",
            ),
            models.Index(
                fields=["invitation", "created_at"],
                name="ix_inviteevent_invite_date",
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=Q(
                    event_type__in=[
                        "CREATED",
                        "SENT",
                        "RESENT",
                        "REVOKED",
                        "ACCEPTED",
                        "EXPIRED",
                        "DELIVERY_FAILED",
                    ]
                ),
                name="ck_inviteevent_type_valid",
            ),
        ]

    def __str__(self):
        return (
            f"{self.event_type} - "
            f"{self.invitation.email}"
        )


class OrganisationDomain(TimeStampedModel):

    class DomainType(models.TextChoices):
        PLATFORM_SUBDOMAIN = "PLATFORM_SUBDOMAIN", "Platform subdomain"
        CUSTOM_DOMAIN = "CUSTOM_DOMAIN", "Custom domain"

    class Status(models.TextChoices):
        PENDING_VERIFICATION = "PENDING_VERIFICATION", "Pending verification"
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"
        DEACTIVATED = "DEACTIVATED", "Deactivated"

    class VerificationMethod(models.TextChoices):
        SYSTEM = "SYSTEM", "System verification"
        DNS_TXT = "DNS_TXT", "DNS TXT verification"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="domains",
    )

    hostname = models.CharField(
        max_length=253,
        unique=True,
        validators=[
            RegexValidator(
                regex=(
                    r"^(?=.{1,253}$)"
                    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
                    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
                ),
                message="Enter a valid fully qualified hostname.",
            )
        ],
    )

    domain_type = models.CharField(
        max_length=30,
        choices=DomainType.choices,
        default=DomainType.CUSTOM_DOMAIN,
    )

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PENDING_VERIFICATION,
    )

    verification_method = models.CharField(
        max_length=20,
        choices=VerificationMethod.choices,
        default=VerificationMethod.DNS_TXT,
    )

    is_primary = models.BooleanField(default=False)

    verification_token_hash = models.CharField(
        max_length=128,
        blank=True,
        null=True,
    )

    verification_expires_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    verified_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    class Meta:
        db_table = "organisations_organisationdomain"

        constraints = [
            models.UniqueConstraint(
                fields=["organisation"],
                condition=Q(is_primary=True),
                name="uq_org_primary_domain",
            ),
            models.CheckConstraint(
                condition=Q(
                    domain_type__in=[
                        "PLATFORM_SUBDOMAIN",
                        "CUSTOM_DOMAIN",
                    ]
                ),
                name="ck_orgdomain_type_valid",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "PENDING_VERIFICATION",
                        "ACTIVE",
                        "SUSPENDED",
                        "DEACTIVATED",
                    ]
                ),
                name="ck_orgdomain_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        domain_type="PLATFORM_SUBDOMAIN",
                        verification_method="SYSTEM",
                    )
                    | Q(
                        domain_type="CUSTOM_DOMAIN",
                        verification_method="DNS_TXT",
                    )
                ),
                name="ck_orgdomain_verify_method",
            ),
            models.CheckConstraint(
                condition=(
                    ~Q(status="ACTIVE")
                    | Q(verified_at__isnull=False)
                ),
                name="ck_orgdomain_active_verified",
            ),
            models.CheckConstraint(
                condition=(
                    Q(is_primary=False)
                    | Q(status="ACTIVE")
                ),
                name="ck_orgdomain_primary_active",
            ),
        ]

        indexes = [
            models.Index(
                fields=["organisation", "status"],
                name="ix_orgdomain_org_status",
            ),
        ]

    def save(self, *args, **kwargs):
        self.hostname = (
            self.hostname.strip()
            .rstrip(".")
            .encode("idna")
            .decode("ascii")
            .lower()
        )

        super().save(*args, **kwargs)

    @property
    def is_verified(self):
        """
        Verification is represented by verified_at.

        This avoids maintaining a separate Boolean field
        that could contradict the verification timestamp.
        """
        return self.verified_at is not None

    def __str__(self):
        return self.hostname


class OrganisationAddress(TimeStampedModel):

    class AddressType(models.TextChoices):
        REGISTERED = "REGISTERED", "Registered address"
        OPERATIONAL = "OPERATIONAL", "Operational address"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.CASCADE,
        related_name="addresses",
    )

    address_type = models.CharField(
        max_length=20,
        choices=AddressType.choices,
    )

    address_line_1 = models.CharField(max_length=255)
    address_line_2 = models.CharField(max_length=255, blank=True)

    city = models.CharField(max_length=100)
    state_region = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=20, blank=True)

    country_code = models.CharField(
        max_length=2,
        validators=[
            RegexValidator(
                r"^[A-Za-z]{2}$",
                "Enter a two-letter country code, such as GB or NG.",
            )
        ],
    )

    class Meta:
        db_table = "organisations_organisationaddress"

        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "address_type"],
                name="uq_org_address_type",
            ),
            models.CheckConstraint(
                condition=Q(
                    address_type__in=[
                        "REGISTERED",
                        "OPERATIONAL",
                    ]
                ),
                name="ck_org_address_type_valid",
            ),
        ]

        indexes = [
            models.Index(
                fields=["organisation", "country_code"],
                name="ix_org_address_country",
            ),
        ]

    def save(self, *args, **kwargs):
        self.country_code = self.country_code.strip().upper()

        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.organisation.display_name} - "
            f"{self.get_address_type_display()}"
        )


class OrganisationBranding(TimeStampedModel):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.OneToOneField(
        Organisation,
        on_delete=models.CASCADE,
        related_name="branding",
    )

    logo = models.ForeignKey(
        "documents.FileAsset",
        on_delete=models.PROTECT,
        related_name="logo_brandings",
        null=True,
        blank=True,
    )

    favicon = models.ForeignKey(
        "documents.FileAsset",
        on_delete=models.PROTECT,
        related_name="favicon_brandings",
        null=True,
        blank=True,
    )

    social_image = models.ForeignKey(
        "documents.FileAsset",
        on_delete=models.PROTECT,
        related_name="social_image_brandings",
        null=True,
        blank=True,
    )

    primary_colour = models.CharField(
        max_length=7,
        blank=True,
        default="",
        validators=[
            RegexValidator(
                r"^#[0-9A-Fa-f]{6}$",
                "Enter a valid hexadecimal colour, such as #1A73E8.",
            )
        ],
    )

    secondary_colour = models.CharField(
        max_length=7,
        blank=True,
        default="",
        validators=[
            RegexValidator(
                r"^#[0-9A-Fa-f]{6}$",
                "Enter a valid hexadecimal colour, such as #1A73E8.",
            )
        ],
    )

    accent_colour = models.CharField(
        max_length=7,
        blank=True,
        default="",
        validators=[
            RegexValidator(
                r"^#[0-9A-Fa-f]{6}$",
                "Enter a valid hexadecimal colour, such as #1A73E8.",
            )
        ],
    )

    class Meta:
        db_table = "organisations_organisationbranding"

    def clean(self):
        super().clean()

        from documents.models import FileAsset

        errors = {}

        asset_fields = [
            "logo",
            "favicon",
            "social_image",
        ]

        for field_name in asset_fields:
            asset_id = getattr(self, f"{field_name}_id")

            if not asset_id:
                continue

            try:
                asset = getattr(self, field_name)

            except FileAsset.DoesNotExist:
                errors[field_name] = (
                    "The referenced file does not exist."
                )
                continue

            if asset.organisation_id != self.organisation_id:
                errors[field_name] = (
                    "The branding image must belong "
                    "to the same organisation."
                )

            elif asset.category != FileAsset.Category.IMAGE:
                errors[field_name] = (
                    "Branding assets must use the IMAGE category."
                )

            elif asset.status != FileAsset.Status.ACTIVE:
                errors[field_name] = (
                    "Branding assets must be active."
                )

            elif asset.visibility != FileAsset.Visibility.PUBLIC:
                errors[field_name] = (
                    "Branding assets must have PUBLIC visibility."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.primary_colour = self.primary_colour.strip().upper()
        self.secondary_colour = self.secondary_colour.strip().upper()
        self.accent_colour = self.accent_colour.strip().upper()

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.organisation.display_name} Branding"


class OrganisationApplication(TimeStampedModel):

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        UNDER_REVIEW = "UNDER_REVIEW", "Under review"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    reference = models.CharField(
        max_length=30,
        unique=True,
        editable=False,
        blank=True,
    )

    # Applicant information
    applicant_name = models.CharField(max_length=255)
    applicant_email = models.EmailField(max_length=254)

    applicant_phone = models.CharField(
        max_length=30,
        blank=True,
    )

    # Organisation information
    legal_name = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255)

    requested_slug = models.SlugField(
        max_length=120,
        blank=True,
    )

    organisation_type = models.CharField(
        max_length=50,
        choices=Organisation.OrganisationType.choices,
    )

    registration_number = models.CharField(
        max_length=100,
        blank=True,
    )

    description = models.TextField(blank=True)

    short_description = models.CharField(
        max_length=500,
        blank=True,
    )

    contact_email = models.EmailField(max_length=254)

    contact_phone = models.CharField(
        max_length=30,
        blank=True,
    )

    website_url = models.URLField(
        max_length=500,
        blank=True,
    )

    timezone = models.CharField(
        max_length=64,
        default="UTC",
    )

    default_currency = models.CharField(
        max_length=3,
        default="GBP",
        validators=[
            RegexValidator(
                r"^[A-Z]{3}$",
                "Enter a three-letter uppercase ISO currency code.",
            )
        ],
    )

    # Application lifecycle
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    # Review information
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_organisation_applications",
    )

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    review_notes = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)

    # Created tenant, populated following approval
    provisioned_organisation = models.OneToOneField(
        Organisation,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="source_application",
    )

    class Meta:
        db_table = "organisations_organisationapplication"

        constraints = [
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "PENDING",
                        "UNDER_REVIEW",
                        "APPROVED",
                        "REJECTED",
                    ]
                ),
                name="ck_orgapplication_status_valid",
            ),
        ]

        indexes = [
            models.Index(
                fields=["status", "created_at"],
                name="ix_orgapplication_status_date",
            ),
            models.Index(
                fields=["applicant_email"],
                name="ix_orgapplication_email",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.reference:
            import secrets

            year = timezone.now().year

            self.reference = (
                f"MCM-APP-{year}-{secrets.token_hex(4).upper()}"
            )

        self.applicant_email = self.applicant_email.strip().lower()
        self.contact_email = self.contact_email.strip().lower()
        self.requested_slug = self.requested_slug.strip().lower()
        self.default_currency = self.default_currency.strip().upper()

        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.legal_name} - "
            f"{self.get_status_display()}"
        )


class OrganisationApplicationDraft(TimeStampedModel):

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SUBMITTED = "SUBMITTED", "Submitted"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="organisation_application_drafts",
    )

    data = models.JSONField(
        default=dict,
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    submitted_application = models.OneToOneField(
        OrganisationApplication,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="source_draft",
    )

    class Meta:
        db_table = "organisations_organisationapplicationdraft"

        constraints = [
            models.UniqueConstraint(
                fields=["applicant"],
                condition=Q(status="DRAFT"),
                name="uq_orgappdraft_active_applicant",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status="DRAFT",
                        submitted_application__isnull=True,
                    )
                    | Q(
                        status="SUBMITTED",
                        submitted_application__isnull=False,
                    )
                ),
                name="ck_orgdraft_state_link",
            ),
        ]

        indexes = [
            models.Index(
                fields=["applicant", "status"],
                name="ix_orgdraft_app_status",
            ),
        ]

    def __str__(self):
        return (
            f"Application draft - {self.applicant.email} "
            f"({self.get_status_display()})"
        )