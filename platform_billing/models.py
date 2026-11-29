import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Func, Q, Sum, Value
from django.utils import timezone
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators


from documents.models import FileAsset
from organisations.models import Organisation, TimeStampedModel


# ============================================================
# 1. SUBSCRIPTION PLAN
# ============================================================

class SubscriptionPlan(TimeStampedModel):
    """
    Defines a commercial subscription plan.

    Commercial terms belong to SubscriptionPlanVersion so that
    published plan terms can be retained historically.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    code = models.CharField(
        max_length=40,
        unique=True,
        validators=[
            RegexValidator(
                regex=r"^[A-Z][A-Z0-9_]{0,39}$",
                message=(
                    "Plan code must start with a letter and contain "
                    "only uppercase letters, numbers, and underscores."
                ),
            )
        ],
    )

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name = "Subscription plan"
        verbose_name_plural = "Subscription plans"

    def clean(self):
        super().clean()

        if self.code:
            self.code = self.code.strip().upper()

    def save(self, *args, **kwargs):
        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

            if existing and existing.code != self.code.strip().upper():
                raise ValidationError({
                    "code": "A subscription plan code cannot be changed."
                })

        self.code = self.code.strip().upper()
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.code})"


# ============================================================
# 2. SUBSCRIPTION PLAN VERSION
# ============================================================

class SubscriptionPlanVersion(models.Model):
    """
    Stores a version of a subscription plan's commercial terms.

    Published terms are immutable, except that effective_to may be
    set once to close the version when a successor becomes effective.
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PUBLISHED = "PUBLISHED", "Published"
        RETIRED = "RETIRED", "Retired"

    class BillingInterval(models.TextChoices):
        ANNUAL = "ANNUAL", "Annual"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    plan = models.ForeignKey(
        SubscriptionPlan,
        on_delete=models.PROTECT,
        related_name="versions",
    )

    version_number = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    minimum_members = models.PositiveIntegerField(
        validators=[MinValueValidator(1)]
    )

    maximum_members = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Leave blank for unlimited membership capacity.",
    )

    billing_interval = models.CharField(
        max_length=20,
        choices=BillingInterval.choices,
        default=BillingInterval.ANNUAL,
    )

    effective_from = models.DateField()
    effective_to = models.DateField(
        null=True,
        blank=True,
        help_text="Exclusive end date. Blank means no scheduled end date.",
    )

    class Meta:
        ordering = ["plan", "version_number"]

        constraints = [
            models.CheckConstraint(
                condition=Q(version_number__gte=1),
                name="ck_planver_version_number",
            ),

            models.UniqueConstraint(
                fields=["plan", "version_number"],
                name="uq_planver_plan_number",
            ),
            models.CheckConstraint(
                condition=Q(minimum_members__gte=1),
                name="ck_planver_min_members",
            ),
            models.CheckConstraint(
                condition=(
                    Q(maximum_members__isnull=True)
                    | Q(maximum_members__gte=F("minimum_members"))
                ),
                name="ck_planver_max_members",
            ),
            models.CheckConstraint(
                condition=(
                    Q(effective_to__isnull=True)
                    | Q(effective_to__gt=F("effective_from"))
                ),
                name="ck_planver_effective_dates",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["DRAFT", "PUBLISHED", "RETIRED"]),
                name="ck_planver_status",
            ),
            models.CheckConstraint(
                condition=Q(billing_interval="ANNUAL"),
                name="ck_planver_interval",
            ),
        ]

        indexes = [
            models.Index(
                fields=["plan", "status", "effective_from"],
                name="ix_planver_lookup",
            ),
        ]

    def clean(self):
        super().clean()

        if self.maximum_members is not None:
            if self.maximum_members < self.minimum_members:
                raise ValidationError({
                    "maximum_members": (
                        "Maximum members cannot be less than minimum members."
                    )
                })

        if self.effective_from and self.effective_to:
            if self.effective_to <= self.effective_from:
                raise ValidationError({
                    "effective_to": (
                        "The end date must be later than the start date."
                    )
                })

        # Published versions belonging to the same plan must not overlap.
        if self.status == self.Status.PUBLISHED and self.plan_id:
            overlapping_versions = (
                type(self).objects
                .filter(
                    plan_id=self.plan_id,
                    status=self.Status.PUBLISHED,
                )
                .exclude(pk=self.pk)
                .filter(
                    Q(effective_to__isnull=True)
                    | Q(effective_to__gt=self.effective_from)
                )
            )

            if self.effective_to is not None:
                overlapping_versions = overlapping_versions.filter(
                    effective_from__lt=self.effective_to
                )

            if overlapping_versions.exists():
                raise ValidationError({
                    "effective_from": (
                        "This published version overlaps another "
                        "published version of the same plan."
                    )
                })

    def save(self, *args, **kwargs):
        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

            if existing:
                if (
                    existing.plan_id != self.plan_id
                    or existing.version_number != self.version_number
                ):
                    raise ValidationError(
                        "A plan version's plan and version number cannot change."
                    )

                if existing.status == self.Status.RETIRED:
                    raise ValidationError(
                        "A retired plan version cannot be modified."
                    )

                if existing.status == self.Status.PUBLISHED:
                    immutable_fields = [
                        "minimum_members",
                        "maximum_members",
                        "billing_interval",
                        "effective_from",
                    ]

                    for field_name in immutable_fields:
                        if getattr(existing, field_name) != getattr(
                            self, field_name
                        ):
                            raise ValidationError(
                                "Published plan terms cannot be modified."
                            )

                    if self.status not in [
                        self.Status.PUBLISHED,
                        self.Status.RETIRED,
                    ]:
                        raise ValidationError(
                            "A published version cannot return to draft."
                        )

                    if existing.effective_to is not None:
                        if self.effective_to != existing.effective_to:
                            raise ValidationError(
                                "A published version's end date can only "
                                "be set once."
                            )

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.plan.code} v{self.version_number} "
            f"({self.get_status_display()})"
        )


# ============================================================
# 3. SUBSCRIPTION PRICE
# ============================================================

class SubscriptionPrice(models.Model):
    """
    Effective-dated annual pricing for a published plan version.

    Pricing is stored independently for each currency.
    No implicit currency conversion is permitted.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    plan_version = models.ForeignKey(
        SubscriptionPlanVersion,
        on_delete=models.PROTECT,
        related_name="prices",
    )

    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{3}$",
                message="Currency must be a three-letter uppercase ISO code.",
            )
        ],
    )

    price_per_member = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    minimum_annual_commitment = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    effective_from = models.DateField()

    effective_to = models.DateField(
        null=True,
        blank=True,
        help_text="Exclusive end date. NULL means no scheduled end date.",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = [
            "plan_version",
            "currency",
            "effective_from",
        ]

        constraints = [
            models.CheckConstraint(
                condition=Q(price_per_member__gte=Decimal("0.00")),
                name="ck_price_per_member_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(
                    minimum_annual_commitment__gte=Decimal("0.00")
                ),
                name="ck_price_commitment_nonneg",
            ),
            models.CheckConstraint(
                condition=(
                    Q(effective_to__isnull=True)
                    | Q(effective_to__gt=F("effective_from"))
                ),
                name="ck_price_effective_dates",
            ),
        ]

        indexes = [
            models.Index(
                fields=[
                    "plan_version",
                    "currency",
                    "effective_from",
                ],
                name="ix_price_schedule",
            ),
        ]

    def clean(self):
        super().clean()

        if self.effective_from and self.effective_to:
            if self.effective_to <= self.effective_from:
                raise ValidationError({
                    "effective_to": (
                        "The end date must be later than the start date."
                    )
                })

        if self.plan_version_id and self.currency and self.effective_from:
            overlapping_prices = (
                type(self).objects
                .filter(
                    plan_version_id=self.plan_version_id,
                    currency=self.currency,
                )
                .exclude(pk=self.pk)
                .filter(
                    Q(effective_to__isnull=True)
                    | Q(effective_to__gt=self.effective_from)
                )
            )

            if self.effective_to is not None:
                overlapping_prices = overlapping_prices.filter(
                    effective_from__lt=self.effective_to
                )

            if overlapping_prices.exists():
                raise ValidationError({
                    "effective_from": (
                        "This pricing period overlaps another pricing "
                        "period for the same plan version and currency."
                    )
                })

    def save(self, *args, **kwargs):
        if self.currency:
            self.currency = self.currency.strip().upper()

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.plan_version} - {self.currency} "
            f"{self.price_per_member}/member/year"
        )


# ============================================================
# 4. ENTITLEMENT DEFINITION
# ============================================================

class EntitlementDefinition(models.Model):
    """
    Defines a feature or capability that can be assigned to
    subscription plan versions.

    The entitlement catalogue is controlled by the MCM platform.
    """

    class ValueType(models.TextChoices):
        BOOLEAN = "BOOLEAN", "Boolean"
        INTEGER = "INTEGER", "Integer"
        DECIMAL = "DECIMAL", "Decimal"
        STRING = "STRING", "String"
        JSON = "JSON", "JSON"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    key = models.CharField(
        max_length=80,
        unique=True,
        validators=[
            RegexValidator(
                regex=r"^[A-Z][A-Z0-9_]{0,79}$",
                message=(
                    "Entitlement key must start with an uppercase "
                    "letter and contain only uppercase letters, "
                    "numbers and underscores."
                ),
            )
        ],
    )

    name = models.CharField(max_length=120)

    value_type = models.CharField(
        max_length=20,
        choices=ValueType.choices,
    )

    description = models.TextField(blank=True)

    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["key"]
        verbose_name = "Entitlement definition"
        verbose_name_plural = "Entitlement definitions"

        constraints = [
            models.CheckConstraint(
                condition=Q(
                    value_type__in=[
                        "BOOLEAN",
                        "INTEGER",
                        "DECIMAL",
                        "STRING",
                        "JSON",
                    ]
                ),
                name="ck_entitlement_value_type",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.key:
            self.key = self.key.strip().upper()

        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

            if existing and existing.key != self.key:
                raise ValidationError({
                    "key": "An entitlement key cannot be changed."
                })

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.key} ({self.get_value_type_display()})"


# ============================================================
# 5. PLAN ENTITLEMENT
# ============================================================

class PlanEntitlement(TimeStampedModel):
    """
    Defines a typed entitlement value for one subscription plan version.

    Entitlement values can be configured while a plan version is
    a draft. Published and retired plan versions are immutable.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    plan_version = models.ForeignKey(
        SubscriptionPlanVersion,
        on_delete=models.PROTECT,
        related_name="entitlements",
    )

    entitlement_definition = models.ForeignKey(
        EntitlementDefinition,
        on_delete=models.PROTECT,
        related_name="plan_entitlements",
    )

    value = models.JSONField()

    class Meta:
        ordering = [
            "plan_version",
            "entitlement_definition",
        ]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "plan_version",
                    "entitlement_definition",
                ],
                name="uq_plan_entitlement_pair",
            ),
        ]

    def clean(self):
        super().clean()

        if not self.plan_version_id or not self.entitlement_definition_id:
            return

        plan_status = (
            SubscriptionPlanVersion.objects
            .filter(pk=self.plan_version_id)
            .values_list("status", flat=True)
            .first()
        )

        if plan_status in [
            SubscriptionPlanVersion.Status.PUBLISHED,
            SubscriptionPlanVersion.Status.RETIRED,
        ]:
            raise ValidationError({
                "plan_version": (
                    "Entitlement values cannot be modified for "
                    "published or retired plan versions."
                )
            })

        definition = self.entitlement_definition

        if not definition.is_active:
            raise ValidationError({
                "entitlement_definition": (
                    "Inactive entitlement definitions cannot be assigned "
                    "to plan versions."
                )
            })

        if definition.value_type == EntitlementDefinition.ValueType.BOOLEAN:
            valid = type(self.value) is bool

        elif definition.value_type == EntitlementDefinition.ValueType.INTEGER:
            valid = type(self.value) is int

        elif definition.value_type == EntitlementDefinition.ValueType.DECIMAL:
            try:
                valid = (
                    isinstance(self.value, str)
                    and Decimal(self.value).is_finite()
                )
            except Exception:
                valid = False

        elif definition.value_type == EntitlementDefinition.ValueType.STRING:
            valid = isinstance(self.value, str)

        elif definition.value_type == EntitlementDefinition.ValueType.JSON:
            valid = True

        else:
            valid = False

        if not valid:
            raise ValidationError({
                "value": (
                    f"The supplied entitlement value does not match "
                    f"the declared type '{definition.value_type}'."
                )
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        plan_status = (
            SubscriptionPlanVersion.objects
            .filter(pk=self.plan_version_id)
            .values_list("status", flat=True)
            .first()
        )

        if plan_status in [
            SubscriptionPlanVersion.Status.PUBLISHED,
            SubscriptionPlanVersion.Status.RETIRED,
        ]:
            raise ValidationError(
                "Entitlements belonging to published or retired "
                "plan versions cannot be deleted."
            )

        return super().delete(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.plan_version} - "
            f"{self.entitlement_definition.key}: {self.value}"
        )


# ============================================================
# 6. SUBSCRIPTION
# ============================================================

class Subscription(TimeStampedModel):
    """
    Represents the continuing SaaS subscription relationship
    between MCM and one organisation.

    One subscription record is maintained per organisation.
    Historical annual periods and commercial changes are stored
    in separate models.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACTIVE = "ACTIVE", "Active"
        PAST_DUE = "PAST_DUE", "Past Due"
        SUSPENDED = "SUSPENDED", "Suspended"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.OneToOneField(
        Organisation,
        on_delete=models.PROTECT,
        related_name="platform_subscription",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    started_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    ended_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Platform subscription"
        verbose_name_plural = "Platform subscriptions"

        constraints = [
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "PENDING",
                        "ACTIVE",
                        "PAST_DUE",
                        "SUSPENDED",
                        "CANCELLED",
                        "EXPIRED",
                    ]
                ),
                name="ck_subscription_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(started_at__isnull=True)
                    | Q(ended_at__isnull=True)
                    | Q(ended_at__gte=F("started_at"))
                ),
                name="ck_subscription_dates",
            ),
        ]

    def clean(self):
        super().clean()

        if self.started_at and self.ended_at:
            if self.ended_at < self.started_at:
                raise ValidationError({
                    "ended_at": (
                        "Subscription end time cannot precede its start time."
                    )
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.organisation} - "
            f"{self.get_status_display()}"
        )
# ============================================================
# 7. SUBSCRIPTION OFFER
# ============================================================

class SubscriptionOffer(TimeStampedModel):
    """
    Immutable commercial offer for a specific organisation.

    The offer captures the plan, pricing, capacity and commercial
    terms presented to the organisation.

    platform_agreements will use this model as the source for
    generating subscription order forms.
    """

    class Purpose(models.TextChoices):
        NEW = "NEW", "New subscription"
        RENEWAL = "RENEWAL", "Renewal"
        UPGRADE = "UPGRADE", "Upgrade"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ISSUED = "ISSUED", "Issued"
        AGREEMENT_PENDING = "AGREEMENT_PENDING", "Agreement pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        EXPIRED = "EXPIRED", "Expired"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="platform_subscription_offers",
    )

    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.PROTECT,
        related_name="offers",
        null=True,
        blank=True,
    )

    offer_number = models.CharField(
        max_length=60,
        unique=True,
    )

    purpose = models.CharField(
        max_length=20,
        choices=Purpose.choices,
        default=Purpose.NEW,
    )

    plan_version = models.ForeignKey(
        SubscriptionPlanVersion,
        on_delete=models.PROTECT,
        related_name="offers",
    )

    subscription_price = models.ForeignKey(
        SubscriptionPrice,
        on_delete=models.PROTECT,
        related_name="offers",
    )

    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    proposed_start_date = models.DateField()

    quoted_member_count = models.PositiveIntegerField()

    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{3}$",
                message="Currency must be a three-letter uppercase ISO code.",
            )
        ],
    )

    price_per_member = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    minimum_annual_commitment = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    minimum_members = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    maximum_members = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    quoted_annual_fee = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    quoted_charge_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    pricing_rule_version = models.CharField(
        max_length=30,
    )

    plan_terms_snapshot = models.JSONField()

    issued_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    expires_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    accepted_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_platform_subscription_offers",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]

        verbose_name = "Subscription offer"
        verbose_name_plural = "Subscription offers"

        constraints = [
            models.CheckConstraint(
                condition=Q(
                    purpose__in=["NEW", "RENEWAL", "UPGRADE"]
                ),
                name="ck_offer_purpose",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "DRAFT",
                        "ISSUED",
                        "AGREEMENT_PENDING",
                        "ACCEPTED",
                        "EXPIRED",
                        "WITHDRAWN",
                    ]
                ),
                name="ck_offer_status",
            ),
            models.CheckConstraint(
                condition=Q(minimum_members__gte=1),
                name="ck_offer_min_members",
            ),
            models.CheckConstraint(
                condition=(
                    Q(maximum_members__isnull=True)
                    | Q(maximum_members__gte=F("minimum_members"))
                ),
                name="ck_offer_max_members",
            ),
            models.CheckConstraint(
                condition=Q(price_per_member__gte=Decimal("0.00")),
                name="ck_offer_price_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(
                    minimum_annual_commitment__gte=Decimal("0.00")
                ),
                name="ck_offer_commitment_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(quoted_annual_fee__gte=Decimal("0.00")),
                name="ck_offer_annual_fee_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(quoted_charge_amount__gte=Decimal("0.00")),
                name="ck_offer_charge_nonneg",
            ),
            models.CheckConstraint(
                condition=(
                    Q(expires_at__isnull=True)
                    | Q(issued_at__isnull=True)
                    | Q(expires_at__gt=F("issued_at"))
                ),
                name="ck_offer_expiry_dates",
            ),
        ]

        indexes = [
            models.Index(
                fields=["organisation", "status"],
                name="ix_offer_org_status",
            ),
            models.Index(
                fields=["status", "expires_at"],
                name="ix_offer_status_expiry",
            ),
        ]

    def clean(self):
        """Validate the offer against the selected commercial records.

        The offer stores a point-in-time commercial snapshot. The pricing
        service remains responsible for calculating upgrade proration and
        for enforcing time-sensitive acceptance rules.
        """
        super().clean()

        # NEW offers create the organisation's first subscription. Renewal
        # and upgrade offers must reference the organisation's subscription.
        if self.purpose == self.Purpose.NEW and self.subscription_id:
            raise ValidationError({
                "subscription": (
                    "A new-subscription offer must not reference an existing "
                    "subscription."
                )
            })

        if self.purpose in [self.Purpose.RENEWAL, self.Purpose.UPGRADE]:
            if not self.subscription_id:
                raise ValidationError({
                    "subscription": (
                        "Renewal and upgrade offers require an existing "
                        "organisation subscription."
                    )
                })

        if self.subscription_id and self.organisation_id:
            if self.subscription.organisation_id != self.organisation_id:
                raise ValidationError({
                    "subscription": (
                        "The subscription must belong to the same "
                        "organisation as the offer."
                    )
                })

        # The selected price must belong to the selected plan version, and
        # the copied commercial values must match their source records.
        if self.plan_version_id and self.subscription_price_id:
            selected_price = self.subscription_price
            selected_version = self.plan_version

            if selected_price.plan_version_id != self.plan_version_id:
                raise ValidationError({
                    "subscription_price": (
                        "The selected price must belong to the selected "
                        "plan version."
                    )
                })

            if self.currency and selected_price.currency != self.currency:
                raise ValidationError({
                    "currency": (
                        "Offer currency must match the selected "
                        "subscription price currency."
                    )
                })

            if self.price_per_member != selected_price.price_per_member:
                raise ValidationError({
                    "price_per_member": (
                        "The price snapshot must match the selected "
                        "subscription price."
                    )
                })

            if (
                self.minimum_annual_commitment
                != selected_price.minimum_annual_commitment
            ):
                raise ValidationError({
                    "minimum_annual_commitment": (
                        "The commitment snapshot must match the selected "
                        "subscription price."
                    )
                })

            if self.minimum_members != selected_version.minimum_members:
                raise ValidationError({
                    "minimum_members": (
                        "The minimum-members snapshot must match the "
                        "selected plan version."
                    )
                })

            if self.maximum_members != selected_version.maximum_members:
                raise ValidationError({
                    "maximum_members": (
                        "The maximum-members snapshot must match the "
                        "selected plan version."
                    )
                })

            # Effective dates use an inclusive start and exclusive end.
            if self.proposed_start_date:
                if self.proposed_start_date < selected_version.effective_from:
                    raise ValidationError({
                        "proposed_start_date": (
                            "The proposed start date is before the selected "
                            "plan version becomes effective."
                        )
                    })
                if (
                    selected_version.effective_to is not None
                    and self.proposed_start_date >= selected_version.effective_to
                ):
                    raise ValidationError({
                        "proposed_start_date": (
                            "The proposed start date falls outside the "
                            "selected plan version's effective period."
                        )
                    })

                if self.proposed_start_date < selected_price.effective_from:
                    raise ValidationError({
                        "proposed_start_date": (
                            "The proposed start date is before the selected "
                            "price becomes effective."
                        )
                    })
                if (
                    selected_price.effective_to is not None
                    and self.proposed_start_date >= selected_price.effective_to
                ):
                    raise ValidationError({
                        "proposed_start_date": (
                            "The proposed start date falls outside the "
                            "selected price's effective period."
                        )
                    })

        # Enforce the capacity terms copied into the offer.
        if self.maximum_members is not None:
            if self.maximum_members < self.minimum_members:
                raise ValidationError({
                    "maximum_members": (
                        "Maximum members cannot be less than minimum members."
                    )
                })

        if self.quoted_member_count is not None:
            if self.quoted_member_count < self.minimum_members:
                raise ValidationError({
                    "quoted_member_count": (
                        "Quoted membership count is below the selected "
                        "plan's minimum capacity."
                    )
                })

            if (
                self.maximum_members is not None
                and self.quoted_member_count > self.maximum_members
            ):
                raise ValidationError({
                    "quoted_member_count": (
                        "Quoted membership count exceeds the selected "
                        "plan's maximum capacity."
                    )
                })

        # Validate that the quoted annual fee follows the approved rule:
        # MAX(member count x annual price, minimum annual commitment).
        if (
            self.price_per_member is not None
            and self.minimum_annual_commitment is not None
            and self.quoted_member_count is not None
        ):
            calculated_annual_fee = max(
                Decimal(self.quoted_member_count) * self.price_per_member,
                self.minimum_annual_commitment,
            )

            if self.quoted_annual_fee != calculated_annual_fee:
                raise ValidationError({
                    "quoted_annual_fee": (
                        "Annual fee does not match the approved "
                        "member-count pricing calculation."
                    )
                })

            # New and renewal offers charge the annual fee. Upgrade offers
            # are prorated by the pricing service and therefore are not
            # compared with the full annual fee here.
            if (
                self.purpose in [self.Purpose.NEW, self.Purpose.RENEWAL]
                and self.quoted_charge_amount != calculated_annual_fee
            ):
                raise ValidationError({
                    "quoted_charge_amount": (
                        "The charge for a new subscription or renewal must "
                        "equal the quoted annual fee."
                    )
                })

        if self.issued_at and self.expires_at:
            if self.expires_at <= self.issued_at:
                raise ValidationError({
                    "expires_at": (
                        "Offer expiry must be later than its issue time."
                    )
                })

        if self.status in [
            self.Status.ISSUED,
            self.Status.AGREEMENT_PENDING,
            self.Status.ACCEPTED,
            self.Status.EXPIRED,
        ] and not self.issued_at:
            raise ValidationError({
                "issued_at": "Issued offers must have an issue timestamp."
            })

        if self.status == self.Status.ACCEPTED and not self.accepted_at:
            raise ValidationError({
                "accepted_at": (
                    "Accepted offers must have an acceptance timestamp."
                )
            })

    def save(self, *args, **kwargs):
        if self.currency:
            self.currency = self.currency.strip().upper()

        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

            if existing and existing.status != self.Status.DRAFT:

                immutable_fields = [
                    "organisation_id",
                    "subscription_id",
                    "offer_number",
                    "purpose",
                    "plan_version_id",
                    "subscription_price_id",
                    "proposed_start_date",
                    "quoted_member_count",
                    "currency",
                    "price_per_member",
                    "minimum_annual_commitment",
                    "minimum_members",
                    "maximum_members",
                    "quoted_annual_fee",
                    "quoted_charge_amount",
                    "pricing_rule_version",
                    "plan_terms_snapshot",
                    "issued_at",
                    "expires_at",
                    "created_by_id",
                ]

                for field_name in immutable_fields:
                    if getattr(existing, field_name) != getattr(
                        self, field_name
                    ):
                        raise ValidationError(
                            "Issued or closed offer commercial data "
                            "cannot be modified. Withdraw the offer "
                            "and create a replacement."
                        )

                if existing.status in [
                    self.Status.ACCEPTED,
                    self.Status.EXPIRED,
                    self.Status.WITHDRAWN,
                ] and self.status != existing.status:
                    raise ValidationError(
                        "Accepted, expired and withdrawn offers "
                        "are terminal and cannot change status."
                    )

                if self.status == self.Status.DRAFT:
                    raise ValidationError(
                        "An issued offer cannot return to draft."
                    )

        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.offer_number} - "
            f"{self.organisation} - "
            f"{self.get_status_display()}"
        )


# ============================================================
# 8. SUBSCRIPTION PERIOD
# ============================================================

class SubscriptionPeriod(TimeStampedModel):
    """
    Represents one contracted annual subscription term.

    Each renewal creates a new period. Existing periods are
    retained as historical commercial records.

    NEW and RENEWAL offers create subscription periods.
    UPGRADE offers are handled separately through SubscriptionChange.
    """

    class Status(models.TextChoices):
        PENDING_AGREEMENT = "PENDING_AGREEMENT", "Pending agreement"
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pending payment"
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.PROTECT,
        related_name="periods",
    )

    offer = models.OneToOneField(
        SubscriptionOffer,
        on_delete=models.PROTECT,
        related_name="subscription_period",
    )

    period_number = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    plan_version = models.ForeignKey(
        SubscriptionPlanVersion,
        on_delete=models.PROTECT,
        related_name="subscription_periods",
    )

    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.PENDING_AGREEMENT,
    )

    period_start = models.DateField()
    period_end = models.DateField()

    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{3}$",
                message="Currency must be a three-letter uppercase ISO code.",
            )
        ],
    )

    price_per_member = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    minimum_annual_commitment = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    minimum_members = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    maximum_members = models.PositiveIntegerField(
        null=True,
        blank=True,
    )

    contracted_annual_fee = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    past_due_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    grace_expires_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    suspended_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    activated_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = [
            "subscription",
            "period_number",
        ]

        verbose_name = "Subscription period"
        verbose_name_plural = "Subscription periods"

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "subscription",
                    "period_number",
                ],
                name="uq_period_sub_number",
            ),

            models.CheckConstraint(
                condition=Q(period_number__gte=1),
                name="ck_period_num_min",
            ),

            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "PENDING_AGREEMENT",
                        "PENDING_PAYMENT",
                        "ACTIVE",
                        "COMPLETED",
                        "CANCELLED",
                    ]
                ),
                name="ck_period_status",
            ),

            models.CheckConstraint(
                condition=Q(
                    period_end__gt=F("period_start"),
                ),
                name="ck_period_dates",
            ),

            models.CheckConstraint(
                condition=Q(minimum_members__gte=1),
                name="ck_period_min_members",
            ),

            models.CheckConstraint(
                condition=(
                    Q(maximum_members__isnull=True)
                    | Q(maximum_members__gte=F("minimum_members"))
                ),
                name="ck_period_max_members",
            ),

            models.CheckConstraint(
                condition=Q(price_per_member__gte=Decimal("0.00")),
                name="ck_period_price_nonneg",
            ),

            models.CheckConstraint(
                condition=Q(
                    minimum_annual_commitment__gte=Decimal("0.00")
                ),
                name="ck_period_commit_nonneg",
            ),

            models.CheckConstraint(
                condition=Q(
                    contracted_annual_fee__gte=Decimal("0.00")
                ),
                name="ck_period_fee_nonneg",
            ),

            models.CheckConstraint(
                condition=(
                    Q(past_due_at__isnull=True)
                    | Q(grace_expires_at__isnull=True)
                    | Q(grace_expires_at__gt=F("past_due_at"))
                ),
                name="ck_period_grace_dates",
            ),

            # Only one active period per subscription.
            models.UniqueConstraint(
                fields=["subscription"],
                condition=Q(status="ACTIVE"),
                name="uq_period_active_sub",
            ),

            # Prevent multiple pending periods for the same
            # subscription and proposed renewal start date.
            models.UniqueConstraint(
                fields=[
                    "subscription",
                    "period_start",
                ],
                condition=Q(
                    status__in=[
                        "PENDING_AGREEMENT",
                        "PENDING_PAYMENT",
                    ]
                ),
                name="uq_period_pending_start",
            ),
        ]

        indexes = [
            models.Index(
                fields=[
                    "subscription",
                    "status",
                    "period_start",
                ],
                name="ix_period_sub_status",
            ),

            models.Index(
                fields=[
                    "status",
                    "period_end",
                ],
                name="ix_period_status_end",
            ),
        ]

    def clean(self):
        super().clean()

        # ----------------------------------------------------
        # 1. Validate period dates
        # ----------------------------------------------------

        if self.period_start and self.period_end:
            if self.period_end <= self.period_start:
                raise ValidationError({
                    "period_end": (
                        "Period end must be later than period start."
                    )
                })

            # Subscription periods run for one calendar year.
            # The end date is exclusive. A 29 February start
            # ends on 28 February in the following year.
            try:
                expected_period_end = self.period_start.replace(
                    year=self.period_start.year + 1
                )
            except ValueError:
                expected_period_end = self.period_start.replace(
                    year=self.period_start.year + 1,
                    day=28,
                )

            if self.period_end != expected_period_end:
                raise ValidationError({
                    "period_end": (
                        "A subscription period must cover exactly "
                        "one calendar year."
                    )
                })
        # ----------------------------------------------------
        # 2. Validate membership capacity
        # ----------------------------------------------------

        if self.maximum_members is not None:
            if self.maximum_members < self.minimum_members:
                raise ValidationError({
                    "maximum_members": (
                        "Maximum members cannot be less than "
                        "minimum members."
                    )
                })

        # ----------------------------------------------------
        # 3. Validate offer and subscription relationships
        # ----------------------------------------------------

        if self.subscription_id and self.offer_id:
            selected_offer = self.offer

            if selected_offer.status != SubscriptionOffer.Status.ACCEPTED:
                raise ValidationError({
                    "offer": (
                        "A subscription period can only be created "
                        "from an accepted offer."
                    )
                })

            if (
                selected_offer.purpose
                not in [
                    SubscriptionOffer.Purpose.NEW,
                    SubscriptionOffer.Purpose.RENEWAL,
                ]
            ):
                raise ValidationError({
                    "offer": (
                        "Only NEW and RENEWAL offers can create "
                        "subscription periods."
                    )
                })

            if (
                selected_offer.organisation_id
                != self.subscription.organisation_id
            ):
                raise ValidationError({
                    "offer": (
                        "The offer and subscription must belong "
                        "to the same organisation."
                    )
                })

            if (
                selected_offer.purpose
                == SubscriptionOffer.Purpose.RENEWAL
                and selected_offer.subscription_id != self.subscription_id
            ):
                raise ValidationError({
                    "subscription": (
                        "A renewal period must use the subscription "
                        "referenced by its renewal offer."
                    )
                })

            if (
                selected_offer.plan_version_id
                != self.plan_version_id
            ):
                raise ValidationError({
                    "plan_version": (
                        "The period plan version must match "
                        "the accepted offer."
                    )
                })

            if self.period_start != selected_offer.proposed_start_date:
                raise ValidationError({
                    "period_start": (
                        "Period start must match the offer's "
                        "proposed start date."
                    )
                })

            # ------------------------------------------------
            # 4. Validate commercial snapshots
            # ------------------------------------------------

            snapshot_fields = {
                "currency": "currency",
                "price_per_member": "price_per_member",
                "minimum_annual_commitment": (
                    "minimum_annual_commitment"
                ),
                "minimum_members": "minimum_members",
                "maximum_members": "maximum_members",
            }

            for period_field, offer_field in snapshot_fields.items():
                if (
                    getattr(self, period_field)
                    != getattr(selected_offer, offer_field)
                ):
                    raise ValidationError({
                        period_field: (
                            "The period snapshot must match "
                            "the accepted offer."
                        )
                    })

            if (
                self.contracted_annual_fee
                != selected_offer.quoted_annual_fee
            ):
                raise ValidationError({
                    "contracted_annual_fee": (
                        "Contracted annual fee must match "
                        "the offer's quoted annual fee."
                    )
                })


        
        # ----------------------------------------------------
        # 5. Validate active-period uniqueness and overlap
        # ----------------------------------------------------

        if (
            self.status == self.Status.ACTIVE
            and self.subscription_id
            and self.period_start
            and self.period_end
        ):
            overlapping_periods = (
                type(self).objects
                .filter(
                    subscription_id=self.subscription_id,
                    status=self.Status.ACTIVE,
                    period_start__lt=self.period_end,
                    period_end__gt=self.period_start,
                )
                .exclude(pk=self.pk)
            )

            if overlapping_periods.exists():
                raise ValidationError({
                    "period_start": (
                        "An active subscription period cannot "
                        "overlap another active period."
                    )
                })

            existing_active_period = (
                type(self).objects
                .filter(
                    subscription_id=self.subscription_id,
                    status=self.Status.ACTIVE,
                )
                .exclude(pk=self.pk)
                .exists()
            )

            if existing_active_period:
                raise ValidationError({
                    "status": (
                        "A subscription can have only one "
                        "active period at a time."
                    )
                })

        # ----------------------------------------------------
        # 6. Validate grace-period timestamps
        # ----------------------------------------------------

        if self.past_due_at and self.grace_expires_at:
            if self.grace_expires_at <= self.past_due_at:
                raise ValidationError({
                    "grace_expires_at": (
                        "Grace expiry must be later than "
                        "the past-due timestamp."
                    )
                })

        # ----------------------------------------------------
        # 7. Validate activation timestamp
        # ----------------------------------------------------

        if self.status in [
            self.Status.ACTIVE,
            self.Status.COMPLETED,
        ] and not self.activated_at:
            raise ValidationError({
                "activated_at": (
                    "An active or completed period must have "
                    "an activation timestamp."
                )
            })

    def save(self, *args, **kwargs):
        if self.currency:
            self.currency = self.currency.strip().upper()

        existing = None

        if self.pk:
            existing = type(self).objects.filter(
                pk=self.pk
            ).first()

        if existing:
            immutable_fields = [
                "subscription_id",
                "offer_id",
                "period_number",
                "plan_version_id",
                "period_start",
                "period_end",
                "currency",
                "price_per_member",
                "minimum_annual_commitment",
                "minimum_members",
                "maximum_members",
                "contracted_annual_fee",
            ]

            for field_name in immutable_fields:
                if getattr(existing, field_name) != getattr(
                    self,
                    field_name,
                ):
                    raise ValidationError(
                        "Subscription period commercial terms "
                        "are immutable. Record changes through "
                        "the approved subscription change process."
                    )

        else:
            # Enforce sequential numbering only when creating
            # a new period, not when updating an existing one.
            previous_period_number = (
                type(self).objects
                .filter(subscription_id=self.subscription_id)
                .order_by("-period_number")
                .values_list("period_number", flat=True)
                .first()
            ) or 0

            if self.period_number != previous_period_number + 1:
                raise ValidationError({
                    "period_number": (
                        "New subscription periods must be numbered "
                        "sequentially."
                    )
                })

        self.full_clean()
        super().save(*args, **kwargs)


    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Subscription period history cannot be deleted. "
            "Use the appropriate cancellation or completion status."
        )

    def __str__(self):
        return (
            f"{self.subscription.organisation} - "
            f"Period {self.period_number} - "
            f"{self.get_status_display()}"
        )


# ============================================================
# 9. SUBSCRIPTION MEMBER SNAPSHOT
# ============================================================

class SubscriptionMemberSnapshot(models.Model):
    """
    Immutable aggregate record of the billable-member calculation
    for one annual subscription period.

    The snapshot stores no member-level personal information.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    subscription_period = models.OneToOneField(
        SubscriptionPeriod,
        on_delete=models.PROTECT,
        related_name="member_snapshot",
    )

    snapshot_date = models.DateField()

    billable_member_count = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    price_per_member = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    minimum_annual_commitment = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    calculated_annual_fee = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{3}$",
                message="Currency must be a three-letter uppercase ISO code.",
            )
        ],
    )

    calculation_rule_version = models.CharField(max_length=30)

    source_fingerprint = models.CharField(max_length=128)

    calculated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["snapshot_date", "subscription_period"]
        verbose_name = "Subscription member snapshot"
        verbose_name_plural = "Subscription member snapshots"

        constraints = [
            models.CheckConstraint(
                condition=Q(billable_member_count__gte=1),
                name="ck_snap_member_positive",
            ),
            models.CheckConstraint(
                condition=Q(price_per_member__gte=Decimal("0.00")),
                name="ck_snap_price_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(
                    minimum_annual_commitment__gte=Decimal("0.00")
                ),
                name="ck_snap_commit_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(calculated_annual_fee__gte=Decimal("0.00")),
                name="ck_snap_fee_nonneg",
            ),
        ]

    def clean(self):
        super().clean()

        if not self.subscription_period_id:
            return

        period = SubscriptionPeriod.objects.filter(
            pk=self.subscription_period_id
        ).first()

        if period is None:
            return

        if self.snapshot_date != period.period_start:
            raise ValidationError({
                "snapshot_date": (
                    "The member snapshot date must match the "
                    "subscription period start date."
                )
            })

        if self.currency and self.currency != period.currency:
            raise ValidationError({
                "currency": (
                    "Snapshot currency must match the subscription period."
                )
            })

        if self.price_per_member != period.price_per_member:
            raise ValidationError({
                "price_per_member": (
                    "Snapshot member price must match the subscription period."
                )
            })

        if (
            self.minimum_annual_commitment
            != period.minimum_annual_commitment
        ):
            raise ValidationError({
                "minimum_annual_commitment": (
                    "Snapshot minimum commitment must match "
                    "the subscription period."
                )
            })

        if self.billable_member_count < period.minimum_members:
            raise ValidationError({
                "billable_member_count": (
                    "Billable member count is below the contracted "
                    "plan minimum."
                )
            })

        if (
            period.maximum_members is not None
            and self.billable_member_count > period.maximum_members
        ):
            raise ValidationError({
                "billable_member_count": (
                    "Billable member count exceeds the contracted "
                    "plan capacity."
                )
            })

        expected_annual_fee = max(
            Decimal(self.billable_member_count) * self.price_per_member,
            self.minimum_annual_commitment,
        )

        if self.calculated_annual_fee != expected_annual_fee:
            raise ValidationError({
                "calculated_annual_fee": (
                    "Calculated annual fee does not match the approved "
                    "member-count pricing formula."
                )
            })

        if self.calculated_annual_fee != period.contracted_annual_fee:
            raise ValidationError({
                "calculated_annual_fee": (
                    "Calculated annual fee must match the contracted "
                    "annual fee recorded on the subscription period."
                )
            })

    def save(self, *args, **kwargs):
        if self.currency:
            self.currency = self.currency.strip().upper()

        existing = None
        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            immutable_fields = [
                "subscription_period_id",
                "snapshot_date",
                "billable_member_count",
                "price_per_member",
                "minimum_annual_commitment",
                "calculated_annual_fee",
                "currency",
                "calculation_rule_version",
                "source_fingerprint",
                "calculated_at",
            ]

            for field_name in immutable_fields:
                if getattr(existing, field_name) != getattr(self, field_name):
                    raise ValidationError(
                        "Subscription member snapshots are immutable."
                    )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Subscription member snapshots are immutable and cannot be deleted."
        )

    def __str__(self):
        return (
            f"{self.subscription_period} - "
            f"{self.billable_member_count} billable members"
        )



# ============================================================
# 10. SUBSCRIPTION CHANGE
# ============================================================

class SubscriptionChange(TimeStampedModel):
    """
    Records a mid-term subscription plan upgrade.

    The original SubscriptionPeriod remains unchanged. Downgrades are
    handled through the next renewal offer and a new SubscriptionPeriod.
    Agreement execution and payment verification are orchestrated by
    lifecycle services; this model records the resulting change state.
    """

    class ChangeType(models.TextChoices):
        UPGRADE = "UPGRADE", "Upgrade"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        AGREEMENT_PENDING = "AGREEMENT_PENDING", "Agreement pending"
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pending payment"
        APPLIED = "APPLIED", "Applied"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.PROTECT,
        related_name="changes",
    )

    source_period = models.ForeignKey(
        SubscriptionPeriod,
        on_delete=models.PROTECT,
        related_name="subscription_changes",
    )

    offer =models.OneToOneField(
        SubscriptionOffer,
        on_delete=models.PROTECT,
        related_name="subscription_change",
    )

    change_type = models.CharField(
        max_length=20,
        choices=ChangeType.choices,
        default=ChangeType.UPGRADE,
    )

    target_plan_version = models.ForeignKey(
        SubscriptionPlanVersion,
        on_delete=models.PROTECT,
        related_name="target_subscription_changes",
    )

    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    requested_at = models.DateTimeField(default=timezone.now)

    effective_date = models.DateField(
        null=True,
        blank=True,
    )

    applied_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    # Nullable to support changes created by controlled system processes.
    # Human-originated changes should record the responsible user.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_platform_subscription_changes",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-requested_at", "-created_at"]
        verbose_name = "Subscription change"
        verbose_name_plural = "Subscription changes"

        constraints = [
            models.CheckConstraint(
                condition=Q(change_type="UPGRADE"),
                name="ck_change_type_upgrade",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "DRAFT",
                        "AGREEMENT_PENDING",
                        "PENDING_PAYMENT",
                        "APPLIED",
                        "REJECTED",
                        "CANCELLED",
                        "EXPIRED",
                    ]
                ),
                name="ck_change_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="APPLIED", effective_date__isnull=False,
                      applied_at__isnull=False)
                    | (
                        ~Q(status="APPLIED")
                        & Q(applied_at__isnull=True)
                    )
                ),
                name="ck_change_applied_timestamps",
            ),
        ]

        indexes = [
            models.Index(
                fields=["subscription", "status"],
                name="ix_change_sub_status",
            ),
            models.Index(
                fields=["source_period", "status"],
                name="ix_change_period_status",
            ),
        ]

    def clean(self):
        super().clean()

        if self.change_type != self.ChangeType.UPGRADE:
            raise ValidationError({
                "change_type": "Only UPGRADE changes are supported."
            })

        if self.status not in self.Status.values:
            raise ValidationError({
                "status": "Invalid subscription change status."
            })

        if not (
            self.subscription_id
            and self.source_period_id
            and self.offer_id
            and self.target_plan_version_id
        ):
            return

        subscription = self.subscription
        source_period = self.source_period
        offer = self.offer
        target_version = self.target_plan_version

        if source_period.subscription_id != subscription.pk:
            raise ValidationError({
                "source_period": (
                    "The source period must belong to the selected subscription."
                )
            })

        if subscription.status != Subscription.Status.ACTIVE:
            raise ValidationError({
                "subscription": (
                    "A plan upgrade requires an active subscription."
                )
            })

        if source_period.status != SubscriptionPeriod.Status.ACTIVE:
            raise ValidationError({
                "source_period": (
                    "A plan upgrade requires an active source period."
                )
            })

        if offer.purpose != SubscriptionOffer.Purpose.UPGRADE:
            raise ValidationError({
                "offer": "A subscription change requires an UPGRADE offer."
            })

        if offer.status not in [
            SubscriptionOffer.Status.ISSUED,
            SubscriptionOffer.Status.AGREEMENT_PENDING,
            SubscriptionOffer.Status.ACCEPTED,
        ]:
            raise ValidationError({
                "offer": (
                    "The upgrade offer must be issued, agreement-pending "
                    "or accepted."
                )
            })

        if offer.subscription_id != subscription.pk:
            raise ValidationError({
                "offer": (
                    "The upgrade offer must reference the selected subscription."
                )
            })

        if offer.organisation_id != subscription.organisation_id:
            raise ValidationError({
                "offer": (
                    "The upgrade offer must belong to the subscription organisation."
                )
            })

        if target_version.pk != offer.plan_version_id:
            raise ValidationError({
                "target_plan_version": (
                    "The target plan version must match the upgrade offer."
                )
            })

        if target_version.pk == source_period.plan_version_id:
            raise ValidationError({
                "target_plan_version": (
                    "The target plan version must differ from the current period plan."
                )
            })

        if self.effective_date:
            if not (
                source_period.period_start
                <= self.effective_date
                < source_period.period_end
            ):
                raise ValidationError({
                    "effective_date": (
                        "The upgrade effective date must fall within the "
                        "active subscription period."
                    )
                })

            if offer.proposed_start_date != self.effective_date:
                raise ValidationError({
                    "effective_date": (
                        "The effective date must match the upgrade offer's "
                        "proposed start date."
                    )
                })

            if self.effective_date < target_version.effective_from:
                raise ValidationError({
                    "effective_date": (
                        "The target plan version is not yet effective."
                    )
                })

            if (
                target_version.effective_to is not None
                and self.effective_date >= target_version.effective_to
            ):
                raise ValidationError({
                    "effective_date": (
                        "The target plan version is no longer effective "
                        "on the selected date."
                    )
                })

        if self.status in [
            self.Status.AGREEMENT_PENDING,
            self.Status.PENDING_PAYMENT,
            self.Status.APPLIED,
        ] and not self.effective_date:
            raise ValidationError({
                "effective_date": (
                    "The effective date is required once a change leaves DRAFT."
                )
            })

        if self.status == self.Status.APPLIED:
            if not self.applied_at:
                raise ValidationError({
                    "status": (
                        "An applied subscription change requires an "
                        "application timestamp."
                    )
                })
            if offer.status != SubscriptionOffer.Status.ACCEPTED:
                raise ValidationError({
                    "status": (
                        "A subscription change can only be applied after "
                        "its upgrade offer has been accepted."
                    )
                })

        elif self.applied_at is not None:
            raise ValidationError({
                "applied_at": (
                    "An application timestamp is only valid for an APPLIED change."
                )
            })

    def save(self, *args, **kwargs):
        existing = None
        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            immutable_fields = [
                "subscription_id",
                "source_period_id",
                "offer_id",
                "change_type",
                "target_plan_version_id",
                "requested_at",
                "created_by_id",
            ]

            for field_name in immutable_fields:
                if getattr(existing, field_name) != getattr(self, field_name):
                    raise ValidationError(
                        "Subscription change identity fields are immutable."
                    )

            if (
                existing.effective_date is not None
                and self.effective_date != existing.effective_date
            ):
                raise ValidationError(
                    "A subscription change effective date cannot be changed once set."
                )

            if (
                existing.applied_at is not None
                and self.applied_at != existing.applied_at
            ):
                raise ValidationError(
                    "A subscription change application timestamp is immutable."
                )

            allowed_transitions = {
                self.Status.DRAFT: {
                    self.Status.DRAFT,
                    self.Status.AGREEMENT_PENDING,
                    self.Status.REJECTED,
                    self.Status.CANCELLED,
                    self.Status.EXPIRED,
                },
                self.Status.AGREEMENT_PENDING: {
                    self.Status.AGREEMENT_PENDING,
                    self.Status.PENDING_PAYMENT,
                    self.Status.APPLIED,
                    self.Status.REJECTED,
                    self.Status.CANCELLED,
                    self.Status.EXPIRED,
                },
                self.Status.PENDING_PAYMENT: {
                    self.Status.PENDING_PAYMENT,
                    self.Status.APPLIED,
                    self.Status.REJECTED,
                    self.Status.CANCELLED,
                    self.Status.EXPIRED,
                },
                self.Status.APPLIED: {self.Status.APPLIED},
                self.Status.REJECTED: {self.Status.REJECTED},
                self.Status.CANCELLED: {self.Status.CANCELLED},
                self.Status.EXPIRED: {self.Status.EXPIRED},
            }

            if self.status not in allowed_transitions.get(existing.status, set()):
                raise ValidationError(
                    "The requested subscription change status transition is not allowed."
                )

        else:
            if self.status == self.Status.APPLIED:
                raise ValidationError(
                    "A subscription change must enter APPLIED through "
                    "a validated lifecycle transition."
                )

        # A zero-charge change may be applied after agreement execution.
        # Positive charges must first pass through PENDING_PAYMENT; the
        # payment-verification service will guard the subsequent transition.
        if (
            existing
            and existing.status == self.Status.AGREEMENT_PENDING
            and self.status == self.Status.APPLIED
            and self.offer_id
            and self.offer.quoted_charge_amount > Decimal("0.00")
        ):
            raise ValidationError(
                "A positive-charge upgrade must enter PENDING_PAYMENT "
                "before it can be applied."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Subscription change history cannot be deleted."
        )

    def __str__(self):
        return (
            f"{self.subscription.organisation} - "
            f"{self.get_change_type_display()} - "
            f"{self.get_status_display()}"
        )


# ============================================================
# 11. SUBSCRIPTION CHANGE SNAPSHOT
# ============================================================

class SubscriptionChangeSnapshot(models.Model):
    """
    Immutable financial calculation evidence for one mid-term upgrade.

    The snapshot records aggregate membership and pricing inputs only.
    It does not store member-level personal information.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    subscription_change = models.OneToOneField(
        SubscriptionChange,
        on_delete=models.PROTECT,
        related_name="snapshot",
    )

    snapshot_date = models.DateField()

    billable_member_count = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    current_annualised_fee = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    target_annual_fee = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    annual_fee_difference = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    remaining_days = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    total_period_days = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    prorated_upgrade_charge = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{3}$",
                message="Currency must be a three-letter uppercase ISO code.",
            )
        ],
    )

    calculation_rule_version = models.CharField(max_length=30)

    source_fingerprint = models.CharField(max_length=128)

    calculated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["snapshot_date", "subscription_change"]
        verbose_name = "Subscription change snapshot"
        verbose_name_plural = "Subscription change snapshots"

        constraints = [
            models.CheckConstraint(
                condition=Q(billable_member_count__gte=1),
                name="ck_chgsnap_count_pos",
            ),
            models.CheckConstraint(
                condition=Q(current_annualised_fee__gte=Decimal("0.00")),
                name="ck_chgsnap_current_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(target_annual_fee__gte=Decimal("0.00")),
                name="ck_chgsnap_target_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(annual_fee_difference__gte=Decimal("0.00")),
                name="ck_chgsnap_diff_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(remaining_days__gte=1),
                name="ck_chgsnap_remaining_pos",
            ),
            models.CheckConstraint(
                condition=Q(total_period_days__gte=1),
                name="ck_chgsnap_total_pos",
            ),
            models.CheckConstraint(
                condition=Q(remaining_days__lte=F("total_period_days")),
                name="ck_chgsnap_days_order",
            ),
            models.CheckConstraint(
                condition=Q(prorated_upgrade_charge__gte=Decimal("0.00")),
                name="ck_chgsnap_charge_nonneg",
            ),
        ]

    def clean(self):
        super().clean()

        if not self.subscription_change_id:
            return

        change = self.subscription_change
        period = change.source_period
        offer = change.offer
        target_version = change.target_plan_version

        if not change.effective_date:
            raise ValidationError({
                "subscription_change": (
                    "An upgrade snapshot requires a subscription change "
                    "with an effective date."
                )
            })

        if self.snapshot_date != change.effective_date:
            raise ValidationError({
                "snapshot_date": (
                    "The snapshot date must match the upgrade effective date."
                )
            })

        if not (
            period.period_start
            <= change.effective_date
            < period.period_end
        ):
            raise ValidationError({
                "snapshot_date": (
                    "The upgrade snapshot date must fall within the source "
                    "subscription period."
                )
            })

        if self.billable_member_count != offer.quoted_member_count:
            raise ValidationError({
                "billable_member_count": (
                    "The upgrade snapshot count must match the accepted "
                    "upgrade offer. Issue a replacement offer if the count differs."
                )
            })

        if self.billable_member_count < target_version.minimum_members:
            raise ValidationError({
                "billable_member_count": (
                    "The billable-member count is below the target plan minimum."
                )
            })

        if (
            target_version.maximum_members is not None
            and self.billable_member_count > target_version.maximum_members
        ):
            raise ValidationError({
                "billable_member_count": (
                    "The billable-member count exceeds the target plan capacity."
                )
            })

        expected_currency = offer.currency
        if (
            self.currency != expected_currency
            or self.currency != period.currency
        ):
            raise ValidationError({
                "currency": (
                    "Snapshot currency must match both the upgrade offer "
                    "and source subscription period."
                )
            })

        if not self.calculation_rule_version:
            raise ValidationError({
                "calculation_rule_version": (
                    "A calculation rule version is required."
                )
            })

        if not self.source_fingerprint:
            raise ValidationError({
                "source_fingerprint": (
                    "A source calculation fingerprint is required."
                )
            })

        expected_total_days = (period.period_end - period.period_start).days
        expected_remaining_days = (
            period.period_end - change.effective_date
        ).days

        if self.total_period_days != expected_total_days:
            raise ValidationError({
                "total_period_days": (
                    "Total period days must match the source subscription period."
                )
            })

        if self.remaining_days != expected_remaining_days:
            raise ValidationError({
                "remaining_days": (
                    "Remaining days must run from the effective date "
                    "to the exclusive period end."
                )
            })

        # The current annualised fee is the original contracted fee unless
        # an earlier upgrade was already applied during this source period.
        previous_applied_change = (
            SubscriptionChange.objects
            .filter(
                subscription_id=change.subscription_id,
                source_period_id=period.pk,
                status=SubscriptionChange.Status.APPLIED,
                effective_date__lt=change.effective_date,
                snapshot__isnull=False,
            )
            .exclude(pk=change.pk)
            .order_by("-effective_date", "-applied_at")
            .first()
        )

        if previous_applied_change:
            expected_current_fee = (
                previous_applied_change.snapshot.target_annual_fee
            )
        else:
            expected_current_fee = period.contracted_annual_fee

        if self.current_annualised_fee != expected_current_fee:
            raise ValidationError({
                "current_annualised_fee": (
                    "Current annualised fee must equal the source period "
                    "contracted fee or the latest earlier applied upgrade fee."
                )
            })

        expected_target_fee = max(
            Decimal(self.billable_member_count) * offer.price_per_member,
            offer.minimum_annual_commitment,
        )

        if self.target_annual_fee != expected_target_fee:
            raise ValidationError({
                "target_annual_fee": (
                    "Target annual fee does not match the approved "
                    "member-count pricing formula."
                )
            })

        expected_difference = max(
            Decimal("0.00"),
            self.target_annual_fee - self.current_annualised_fee,
        )

        if self.annual_fee_difference != expected_difference:
            raise ValidationError({
                "annual_fee_difference": (
                    "Annual fee difference must equal MAX(0, target fee "
                    "minus current annualised fee)."
                )
            })

        from platform_billing.services.pricing import calculate_upgrade_proration

        expected_charge = calculate_upgrade_proration(
            current_annual_fee=self.current_annualised_fee,
            new_annual_fee=self.target_annual_fee,
            period_start=period.period_start,
            period_end=period.period_end,
            effective_date=change.effective_date,
        )

        if self.prorated_upgrade_charge != expected_charge:
            raise ValidationError({
                "prorated_upgrade_charge": (
                    "Prorated charge does not match the approved "
                    "actual-calendar-day proration formula."
                )
            })

        if offer.quoted_charge_amount != expected_charge:
            raise ValidationError({
                "prorated_upgrade_charge": (
                    "Prorated charge must match the accepted upgrade offer. "
                    "Issue a replacement offer if the amount differs."
                )
            })

    def save(self, *args, **kwargs):
        if self.currency:
            self.currency = self.currency.strip().upper()

        existing = None
        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            immutable_fields = [
                "subscription_change_id",
                "snapshot_date",
                "billable_member_count",
                "current_annualised_fee",
                "target_annual_fee",
                "annual_fee_difference",
                "remaining_days",
                "total_period_days",
                "prorated_upgrade_charge",
                "currency",
                "calculation_rule_version",
                "source_fingerprint",
                "calculated_at",
            ]

            for field_name in immutable_fields:
                if getattr(existing, field_name) != getattr(self, field_name):
                    raise ValidationError(
                        "Subscription change snapshots are immutable."
                    )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Subscription change snapshots are immutable and cannot be deleted."
        )

    def __str__(self):
        return (
            f"{self.subscription_change} - "
            f"{self.billable_member_count} members - "
            f"{self.currency} {self.prorated_upgrade_charge}"
        )

# ============================================================
# 12. SUBSCRIPTION ENTITLEMENT
# ============================================================

class SubscriptionEntitlement(models.Model):
    """
    Effective-dated entitlement value for one subscription period.

    Initial entitlements originate from the period's original plan
    version. Upgrade entitlements originate from an APPLIED
    SubscriptionChange.

    The value and identity of a historical entitlement are immutable.
    An open-ended entitlement may be closed once at the effective date
    of a valid applied upgrade. The replacement entitlement begins on
    that same date.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    subscription_period = models.ForeignKey(
        SubscriptionPeriod,
        on_delete=models.PROTECT,
        related_name="entitlements",
    )

    plan_version = models.ForeignKey(
        SubscriptionPlanVersion,
        on_delete=models.PROTECT,
        related_name="subscription_entitlements",
    )

    entitlement_definition = models.ForeignKey(
        EntitlementDefinition,
        on_delete=models.PROTECT,
        related_name="subscription_entitlements",
    )

    source_subscription_change = models.ForeignKey(
        SubscriptionChange,
        on_delete=models.PROTECT,
        related_name="subscription_entitlements",
        null=True,
        blank=True,
    )

    value = models.JSONField()

    effective_from = models.DateField()

    effective_to = models.DateField(
        null=True,
        blank=True,
        help_text=(
            "Exclusive end date. NULL means the entitlement remains "
            "effective until it is superseded or the subscription period ends."
        ),
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = [
            "subscription_period",
            "entitlement_definition",
            "effective_from",
        ]

        verbose_name = "Subscription entitlement"
        verbose_name_plural = "Subscription entitlements"

        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(effective_to__isnull=True)
                    | Q(effective_to__gt=F("effective_from"))
                ),
                name="ck_subent_date_order",
            ),
            ExclusionConstraint(
                name="ex_subent_period_def_range",
                expressions=[
                    (
                        F("subscription_period"),
                        RangeOperators.EQUAL,
                    ),
                    (
                        F("entitlement_definition"),
                        RangeOperators.EQUAL,
                    ),
                    (
                        Func(
                            F("effective_from"),
                            F("effective_to"),
                            Value("[)"),
                            function="DATERANGE",
                            output_field=DateRangeField(),
                        ),
                        RangeOperators.OVERLAPS,
                    ),
                ],
            ),
        ]

        indexes = [
            models.Index(
                fields=[
                    "subscription_period",
                    "effective_from",
                ],
                name="ix_subent_period_start",
            ),
        ]

    def clean(self):
        super().clean()

        if not (
            self.subscription_period_id
            and self.plan_version_id
            and self.entitlement_definition_id
        ):
            return

        period = self.subscription_period
        definition = self.entitlement_definition

        # ----------------------------------------------------
        # 1. Validate entitlement date boundaries
        # ----------------------------------------------------

        if not (
            period.period_start
            <= self.effective_from
            < period.period_end
        ):
            raise ValidationError({
                "effective_from": (
                    "The entitlement start date must fall within "
                    "the subscription period."
                )
            })

        if self.effective_to is not None:
            if self.effective_to <= self.effective_from:
                raise ValidationError({
                    "effective_to": (
                        "The entitlement end date must be later "
                        "than its start date."
                    )
                })

            if self.effective_to > period.period_end:
                raise ValidationError({
                    "effective_to": (
                        "The entitlement cannot extend beyond "
                        "the subscription period."
                    )
                })

        # ----------------------------------------------------
        # 2. Validate the source plan entitlement
        # ----------------------------------------------------

        plan_entitlement = PlanEntitlement.objects.filter(
            plan_version_id=self.plan_version_id,
            entitlement_definition_id=self.entitlement_definition_id,
        ).first()

        if plan_entitlement is None:
            raise ValidationError({
                "entitlement_definition": (
                    "The selected plan version does not contain "
                    "this entitlement definition."
                )
            })

        if self.value != plan_entitlement.value:
            raise ValidationError({
                "value": (
                    "The subscription entitlement value must match "
                    "the selected plan version's configured value."
                )
            })

        # ----------------------------------------------------
        # 3. Validate the declared entitlement value type
        # ----------------------------------------------------

        if definition.value_type == EntitlementDefinition.ValueType.BOOLEAN:
            valid = type(self.value) is bool

        elif definition.value_type == EntitlementDefinition.ValueType.INTEGER:
            valid = type(self.value) is int

        elif definition.value_type == EntitlementDefinition.ValueType.DECIMAL:
            try:
                valid = (
                    isinstance(self.value, str)
                    and Decimal(self.value).is_finite()
                )
            except Exception:
                valid = False

        elif definition.value_type == EntitlementDefinition.ValueType.STRING:
            valid = isinstance(self.value, str)

        elif definition.value_type == EntitlementDefinition.ValueType.JSON:
            valid = True

        else:
            valid = False

        if not valid:
            raise ValidationError({
                "value": (
                    "The entitlement value does not match "
                    f"the declared type '{definition.value_type}'."
                )
            })

        # ----------------------------------------------------
        # 4. Validate commencement or upgrade origin
        # ----------------------------------------------------

        if self.source_subscription_change_id is None:
            if self.plan_version_id != period.plan_version_id:
                raise ValidationError({
                    "plan_version": (
                        "An initial subscription entitlement must "
                        "use the subscription period's original "
                        "plan version."
                    )
                })

            if self.effective_from != period.period_start:
                raise ValidationError({
                    "effective_from": (
                        "An initial entitlement must begin "
                        "on the subscription period start date."
                    )
                })

        else:
            change = self.source_subscription_change

            if change.source_period_id != period.pk:
                raise ValidationError({
                    "source_subscription_change": (
                        "The source upgrade must belong to "
                        "the selected subscription period."
                    )
                })

            if change.status != SubscriptionChange.Status.APPLIED:
                raise ValidationError({
                    "source_subscription_change": (
                        "Only an APPLIED subscription change "
                        "can create an upgrade entitlement."
                    )
                })

            if change.effective_date is None:
                raise ValidationError({
                    "source_subscription_change": (
                        "The applied subscription change must have "
                        "an effective date."
                    )
                })

            if change.target_plan_version_id != self.plan_version_id:
                raise ValidationError({
                    "plan_version": (
                        "The entitlement plan version must match "
                        "the applied upgrade's target plan version."
                    )
                })

            if self.effective_from != change.effective_date:
                raise ValidationError({
                    "effective_from": (
                        "An upgrade entitlement must begin "
                        "on the applied change's effective date."
                    )
                })

        # ----------------------------------------------------
        # 5. Validate effective-date overlap
        # ----------------------------------------------------

        overlapping = (
            type(self).objects
            .filter(
                subscription_period_id=self.subscription_period_id,
                entitlement_definition_id=self.entitlement_definition_id,
            )
            .exclude(pk=self.pk)
            .filter(
                Q(effective_to__isnull=True)
                | Q(effective_to__gt=self.effective_from)
            )
        )

        if self.effective_to is not None:
            overlapping = overlapping.filter(
                effective_from__lt=self.effective_to,
            )

        if overlapping.exists():
            raise ValidationError({
                "effective_from": (
                    "This entitlement overlaps another effective "
                    "entitlement for the same subscription period."
                )
            })

    def save(self, *args, **kwargs):
        existing = None

        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            # ------------------------------------------------
            # Historical identity and values are immutable
            # ------------------------------------------------

            immutable_fields = [
                "subscription_period_id",
                "plan_version_id",
                "entitlement_definition_id",
                "source_subscription_change_id",
                "value",
                "effective_from",
                "created_at",
            ]

            for field_name in immutable_fields:
                if getattr(existing, field_name) != getattr(self, field_name):
                    raise ValidationError(
                        "Subscription entitlement historical "
                        "identity and value fields are immutable."
                    )

            # ------------------------------------------------
            # An open-ended entitlement may be closed once
            # at an applied upgrade's effective date.
            # ------------------------------------------------

            if existing.effective_to != self.effective_to:
                valid_closure = (
                    existing.effective_to is None
                    and self.effective_to is not None
                    and self.effective_to > existing.effective_from
                    and self.effective_to
                    <= self.subscription_period.period_end
                )

                if not valid_closure:
                    raise ValidationError(
                        "An entitlement may only be closed once "
                        "by setting its end date at a later date."
                    )

                closing_change_exists = (
                    SubscriptionChange.objects
                    .filter(
                        source_period_id=existing.subscription_period_id,
                        status=SubscriptionChange.Status.APPLIED,
                        effective_date=self.effective_to,
                    )
                    .exclude(
                        target_plan_version_id=existing.plan_version_id
                    )
                    .exists()
                )

                if not closing_change_exists:
                    raise ValidationError(
                        "An entitlement can only be closed at the "
                        "effective date of a valid applied upgrade."
                    )

        else:
            # New entitlement records begin open-ended. Their upper
            # date is established when a later upgrade supersedes them.
            if self.effective_to is not None:
                raise ValidationError({
                    "effective_to": (
                        "A newly created subscription entitlement "
                        "must initially be open-ended."
                    )
                })

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Subscription entitlement history cannot be deleted."
        )

    def __str__(self):
        return (
            f"{self.subscription_period} - "
            f"{self.entitlement_definition.key} - "
            f"{self.effective_from}"
        )
class PlatformInvoice(TimeStampedModel):
    """
    Immutable commercial invoice issued by MCM to an organisation.

    The invoice header references the subscription period.
    Individual billing sources are recorded on PlatformInvoiceLine.

    Issued financial fields are immutable. Payment-derived statuses
    are updated through the payment allocation lifecycle.
    """

    class Purpose(models.TextChoices):
        NEW_SUBSCRIPTION = "NEW_SUBSCRIPTION", "New subscription"
        RENEWAL = "RENEWAL", "Annual renewal"
        UPGRADE = "UPGRADE", "Subscription upgrade"
        ADJUSTMENT = "ADJUSTMENT", "Adjustment"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ISSUED = "ISSUED", "Issued"
        PARTIALLY_PAID = "PARTIALLY_PAID", "Partially paid"
        PAID = "PAID", "Paid"
        OVERDUE = "OVERDUE", "Overdue"
        VOID = "VOID", "Void"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="platform_invoices",
    )

    subscription = models.ForeignKey(
        Subscription,
        on_delete=models.PROTECT,
        related_name="platform_invoices",
    )

    subscription_period = models.ForeignKey(
        SubscriptionPeriod,
        on_delete=models.PROTECT,
        related_name="platform_invoices",
    )

    invoice_number = models.CharField(
        max_length=80,
        unique=True,
    )

    purpose = models.CharField(
        max_length=24,
        choices=Purpose.choices,
    )

    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{3}$",
                message="Currency must be a three-letter uppercase ISO code.",
            )
        ],
    )

    tax_policy_version = models.ForeignKey(
        "PlatformTaxPolicyVersion",
        on_delete=models.PROTECT,
        related_name="platform_invoices",
        null=True,
        blank=True,
    )

    subtotal = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    discount_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    tax_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    issued_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    due_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    paid_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    voided_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="voided_platform_invoices",
        null=True,
        blank=True,
    )

    void_reason = models.TextField(blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_platform_invoices",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Platform invoice"
        verbose_name_plural = "Platform invoices"

        constraints = [
            models.UniqueConstraint(
                fields=["subscription_period"],
                condition=(
                    Q(purpose__in=["NEW_SUBSCRIPTION", "RENEWAL"])
                    & ~Q(status="VOID")
                ),
                name="uq_invoice_live_period",
            ),
            models.CheckConstraint(
                condition=Q(subtotal__gte=Decimal("0.00")),
                name="ck_invoice_subtotal_nn",
            ),
            models.CheckConstraint(
                condition=Q(discount_total__gte=Decimal("0.00")),
                name="ck_invoice_discount_nn",
            ),
            models.CheckConstraint(
                condition=Q(discount_total__lte=F("subtotal")),
                name="ck_invoice_discount_lte_subtotal",
            ),
            models.CheckConstraint(
                condition=Q(tax_total__gte=Decimal("0.00")),
                name="ck_invoice_tax_nn",
            ),
            models.CheckConstraint(
                condition=Q(total__gte=Decimal("0.00")),
                name="ck_invoice_total_nn",
            ),
            models.CheckConstraint(
                condition=Q(
                    total=(
                        F("subtotal")
                        - F("discount_total")
                        + F("tax_total")
                    )
                ),
                name="ck_invoice_total_sum",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "DRAFT",
                        "ISSUED",
                        "PARTIALLY_PAID",
                        "PAID",
                        "OVERDUE",
                        "VOID",
                    ]
                ),
                name="ck_invoice_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status="DRAFT",
                        issued_at__isnull=True,
                        due_at__isnull=True,
                        paid_at__isnull=True,
                        voided_at__isnull=True,
                        voided_by__isnull=True,
                        void_reason="",
                    )
                    | Q(
                        status__in=[
                            "ISSUED",
                            "PARTIALLY_PAID",
                            "OVERDUE",
                        ],
                        issued_at__isnull=False,
                        due_at__isnull=False,
                        paid_at__isnull=True,
                        voided_at__isnull=True,
                        voided_by__isnull=True,
                        void_reason="",
                    )
                    | Q(
                        status="PAID",
                        issued_at__isnull=False,
                        due_at__isnull=False,
                        paid_at__isnull=False,
                        voided_at__isnull=True,
                        voided_by__isnull=True,
                        void_reason="",
                    )
                    | Q(
                        status="VOID",
                        voided_at__isnull=False,
                        voided_by__isnull=False,
                        void_reason__gt="",
                    )
                ),
                name="ck_invoice_lifecycle",
            ),
        ]

        indexes = [
            models.Index(
                fields=["organisation", "status"],
                name="ix_invoice_org_status",
            ),
            models.Index(
                fields=["subscription", "due_at"],
                name="ix_invoice_sub_due",
            ),
            models.Index(
                fields=["issued_at"],
                name="ix_invoice_issued",
            ),
        ]

    def clean(self):
        super().clean()

        if not all([
            self.organisation_id,
            self.subscription_id,
            self.subscription_period_id,
        ]):
            return

        if self.subscription.organisation_id != self.organisation_id:
            raise ValidationError({
                "subscription": (
                    "The subscription must belong to the invoice organisation."
                )
            })

        period = self.subscription_period

        if period.subscription_id != self.subscription_id:
            raise ValidationError({
                "subscription_period": (
                    "The invoice period must belong to the selected subscription."
                )
            })

        if period.currency != self.currency:
            raise ValidationError({
                "currency": (
                    "Invoice currency must match the subscription period."
                )
            })

        if (
            self.purpose == self.Purpose.NEW_SUBSCRIPTION
            and period.offer.purpose != SubscriptionOffer.Purpose.NEW
        ):
            raise ValidationError({
                "purpose": (
                    "A new subscription invoice must reference a period "
                    "created from a NEW offer."
                )
            })

        if (
            self.purpose == self.Purpose.RENEWAL
            and period.offer.purpose != SubscriptionOffer.Purpose.RENEWAL
        ):
            raise ValidationError({
                "purpose": (
                    "A renewal invoice must reference a period "
                    "created from a RENEWAL offer."
                )
            })

        if self.discount_total > self.subtotal:
            raise ValidationError({
                "discount_total": (
                    "The invoice discount cannot exceed the subtotal."
                )
            })

        expected_total = (
            self.subtotal
            - self.discount_total
            + self.tax_total
        )

        if self.total != expected_total:
            raise ValidationError({
                "total": (
                    "Invoice total must equal subtotal minus discount "
                    "plus tax."
                )
            })

        # ----------------------------------------------------
        # Reconcile invoice header against invoice lines and
        # tax-line snapshots before issue/payment processing.
        # A draft may be saved while its lines are being prepared.
        # A draft voided before issue does not require lines.
        # ----------------------------------------------------

        payable_statuses = [
            self.Status.ISSUED,
            self.Status.PARTIALLY_PAID,
            self.Status.PAID,
            self.Status.OVERDUE,
        ]

        if self.status in payable_statuses and self.pk is not None:
            invoice_lines = self.lines.all()

            if not invoice_lines.exists():
                raise ValidationError({
                    "status": (
                        "An invoice must contain at least one invoice line "
                        "before it can be issued."
                    )
                })

            line_totals = invoice_lines.aggregate(
                subtotal=Sum("line_subtotal"),
                discount=Sum("discount_amount"),
                tax=Sum("tax_amount"),
                total=Sum("line_total"),
            )

            zero = Decimal("0.00")
            calculated_subtotal = line_totals["subtotal"] or zero
            calculated_discount = line_totals["discount"] or zero
            calculated_line_tax = line_totals["tax"] or zero
            calculated_total = line_totals["total"] or zero

            if calculated_subtotal != self.subtotal:
                raise ValidationError({
                    "subtotal": (
                        "Invoice subtotal must equal the sum of its "
                        "invoice-line subtotals."
                    )
                })

            if calculated_discount != self.discount_total:
                raise ValidationError({
                    "discount_total": (
                        "Invoice discount must equal the sum of its "
                        "invoice-line discounts."
                    )
                })

            if calculated_line_tax != self.tax_total:
                raise ValidationError({
                    "tax_total": (
                        "Invoice tax total must equal the sum of its "
                        "invoice-line tax amounts."
                    )
                })

            if calculated_total != self.total:
                raise ValidationError({
                    "total": (
                        "Invoice total must equal the sum of its "
                        "invoice-line totals."
                    )
                })

            tax_line_total = (
                self.tax_lines.aggregate(total=Sum("tax_amount"))["total"]
                or zero
            )

            if tax_line_total != self.tax_total:
                raise ValidationError({
                    "tax_total": (
                        "Invoice tax total must equal the sum of its "
                        "invoice tax-line records."
                    )
                })

            for invoice_line in invoice_lines:
                line_tax_total = (
                    invoice_line.tax_lines.aggregate(
                        total=Sum("tax_amount")
                    )["total"]
                    or zero
                )

                if line_tax_total != invoice_line.tax_amount:
                    raise ValidationError({
                        "tax_total": (
                            "Each invoice line's tax amount must equal "
                            "the sum of its associated tax-line records."
                        )
                    })

        if self.status == self.Status.DRAFT:
            if self.issued_at or self.due_at or self.paid_at:
                raise ValidationError({
                    "status": "A draft invoice cannot have issue, due or paid dates."
                })

            if self.voided_at or self.voided_by_id or self.void_reason:
                raise ValidationError({
                    "status": "A draft invoice cannot contain void information."
                })

        elif self.status in [
            self.Status.ISSUED,
            self.Status.PARTIALLY_PAID,
            self.Status.OVERDUE,
        ]:
            if not self.issued_at or not self.due_at:
                raise ValidationError({
                    "status": (
                        "An issued or outstanding invoice requires "
                        "issue and due timestamps."
                    )
                })

            if self.paid_at:
                raise ValidationError({
                    "paid_at": (
                        "An outstanding invoice cannot have a paid timestamp."
                    )
                })

            if self.due_at < self.issued_at:
                raise ValidationError({
                    "due_at": "The due timestamp cannot precede issue."
                })

            if self.voided_at or self.voided_by_id or self.void_reason:
                raise ValidationError({
                    "status": (
                        "An outstanding invoice cannot contain void information."
                    )
                })

        elif self.status == self.Status.PAID:
            if not self.issued_at or not self.due_at or not self.paid_at:
                raise ValidationError({
                    "status": (
                        "A paid invoice requires issue, due and paid timestamps."
                    )
                })

            if self.due_at < self.issued_at:
                raise ValidationError({
                    "due_at": "The due timestamp cannot precede issue."
                })

            if self.voided_at or self.voided_by_id or self.void_reason:
                raise ValidationError({
                    "status": "A paid invoice cannot contain void information."
                })

        elif self.status == self.Status.VOID:
            if (
                not self.voided_at
                or not self.voided_by_id
                or not self.void_reason.strip()
            ):
                raise ValidationError({
                    "status": (
                        "A void invoice requires a timestamp, "
                        "authorised user and reason."
                    )
                })

    def save(self, *args, **kwargs):
        if self.currency:
            self.currency = self.currency.strip().upper()

        existing = None

        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            allowed_transitions = {
                self.Status.DRAFT: {
                    self.Status.DRAFT,
                    self.Status.ISSUED,
                    self.Status.VOID,
                },
                self.Status.ISSUED: {
                    self.Status.ISSUED,
                    self.Status.VOID,
                },
                self.Status.PARTIALLY_PAID: {
                    self.Status.PARTIALLY_PAID,
                },
                self.Status.PAID: {
                    self.Status.PAID,
                },
                self.Status.OVERDUE: {
                    self.Status.OVERDUE,
                },
                self.Status.VOID: {
                    self.Status.VOID,
                },
            }

            if self.status not in allowed_transitions.get(
                existing.status, set()
            ):
                raise ValidationError(
                    "The requested invoice status transition is not allowed."
                )

            if existing.status != self.Status.DRAFT:
                immutable_fields = [
                    "organisation_id",
                    "subscription_id",
                    "subscription_period_id",
                    "invoice_number",
                    "purpose",
                    "currency",
                    "tax_policy_version_id",
                    "subtotal",
                    "discount_total",
                    "tax_total",
                    "total",
                    "issued_at",
                    "due_at",
                    "paid_at",
                    "created_by_id",
                ]

                for field_name in immutable_fields:
                    if getattr(existing, field_name) != getattr(self, field_name):
                        raise ValidationError(
                            "Issued invoice financial and source fields "
                            "are immutable."
                        )

            if existing.status == self.Status.VOID:
                void_fields = [
                    "voided_at",
                    "voided_by_id",
                    "void_reason",
                ]

                for field_name in void_fields:
                    if getattr(existing, field_name) != getattr(self, field_name):
                        raise ValidationError(
                            "Voided invoice history is immutable."
                        )
        else:
            if self.status != self.Status.DRAFT:
                raise ValidationError(
                    "A new invoice must be created with DRAFT status."
                )
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Invoice history cannot be deleted. "
            "Use the approved voiding process."
        )

    def __str__(self):
        return (
            f"{self.invoice_number} - "
            f"{self.organisation} - "
            f"{self.currency} {self.total}"
        )

# ============================================================
# 14. PLATFORM TAX POLICY VERSION
# ============================================================

class PlatformTaxPolicyVersion(TimeStampedModel):
    """
    Versioned tax policy configuration for platform invoices.

    Published policy versions are immutable. A policy version must
    contain approval metadata before it can be published.

    Effective dates use an inclusive start and exclusive end. The
    database-level exclusion constraint preventing overlapping
    published periods is deferred for this iteration and must be
    added before production tax-policy administration is enabled.
    """

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PUBLISHED = "PUBLISHED", "Published"
        RETIRED = "RETIRED", "Retired"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    code = models.CharField(
        max_length=60,
    )

    version_number = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )

    jurisdiction_code = models.CharField(
        max_length=30,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    effective_from = models.DateField()

    effective_to = models.DateField(
        null=True,
        blank=True,
        help_text="Exclusive end date. NULL means no specified end date.",
    )

    approval_reference = models.CharField(
        max_length=120,
        null=True,
        blank=True,
    )

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_platform_tax_policies",
        null=True,
        blank=True,
    )

    approved_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = [
            "code",
            "jurisdiction_code",
            "version_number",
        ]

        verbose_name = "Platform tax policy version"
        verbose_name_plural = "Platform tax policy versions"

        constraints = [
            models.UniqueConstraint(
                fields=["code", "version_number"],
                name="uq_taxpolicy_code_version",
            ),
            models.CheckConstraint(
                condition=(
                    Q(effective_to__isnull=True)
                    | Q(effective_to__gt=F("effective_from"))
                ),
                name="ck_taxpolicy_date_order",
            ),
            models.CheckConstraint(
                condition=Q(version_number__gte=1),
                name="ck_taxpolicy_version_min",
            ),
        ]

        indexes = [
            models.Index(
                fields=["code", "jurisdiction_code", "status"],
                name="ix_taxpolicy_code_juris",
            ),
            models.Index(
                fields=["effective_from", "effective_to"],
                name="ix_taxpolicy_effective",
            ),
        ]

    def clean(self):
        super().clean()

        if self.code:
            self.code = self.code.strip().upper()

        if self.jurisdiction_code:
            self.jurisdiction_code = (
                self.jurisdiction_code.strip().upper()
            )

        if (
            self.effective_from
            and self.effective_to
            and self.effective_to <= self.effective_from
        ):
            raise ValidationError({
                "effective_to": (
                    "The effective end date must be later than "
                    "the effective start date."
                )
            })

        if self.version_number < 1:
            raise ValidationError({
                "version_number": "Version number must be at least 1."
            })

        if self.status in [
            self.Status.PUBLISHED,
            self.Status.RETIRED,
        ]:
            missing_approval = []

            if not self.approval_reference:
                missing_approval.append("approval reference")

            if not self.approved_by_id:
                missing_approval.append("approving user")

            if not self.approved_at:
                missing_approval.append("approval timestamp")

            if missing_approval:
                raise ValidationError({
                    "status": (
                        "Publication requires: "
                        + ", ".join(missing_approval)
                        + "."
                    )
                })

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()

        if self.jurisdiction_code:
            self.jurisdiction_code = (
                self.jurisdiction_code.strip().upper()
            )

        existing = None

        if self.pk:
            existing = type(self).objects.filter(
                pk=self.pk
            ).first()

        if existing:
            allowed_transitions = {
                self.Status.DRAFT: {
                    self.Status.DRAFT,
                    self.Status.PUBLISHED,
                },
                self.Status.PUBLISHED: {
                    self.Status.PUBLISHED,
                    self.Status.RETIRED,
                },
                self.Status.RETIRED: {
                    self.Status.RETIRED,
                },
            }

            if self.status not in allowed_transitions.get(
                existing.status, set()
            ):
                raise ValidationError(
                    "The requested tax policy status transition "
                    "is not allowed."
                )

            if existing.status in [
                self.Status.PUBLISHED,
                self.Status.RETIRED,
            ]:
                immutable_fields = [
                    "code",
                    "version_number",
                    "jurisdiction_code",
                    "effective_from",
                    "effective_to",
                    "approval_reference",
                    "approved_by_id",
                    "approved_at",
                ]

                for field_name in immutable_fields:
                    if getattr(existing, field_name) != getattr(
                        self, field_name
                    ):
                        raise ValidationError(
                            "Published tax policy details are immutable."
                        )

        elif self.status != self.Status.DRAFT:
            raise ValidationError(
                "A tax policy version must first be created as DRAFT."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Tax policy history cannot be deleted."
        )

    def __str__(self):
        return (
            f"{self.code} v{self.version_number} "
            f"({self.jurisdiction_code}) - {self.get_status_display()}"
        )


# ============================================================
# 15. PLATFORM TAX RULE
# ============================================================

class PlatformTaxRule(TimeStampedModel):
    """
    Defines a configurable tax rule within a tax policy version.

    Rules can be edited only while their policy version is DRAFT.
    Once the policy is published, its tax rules are immutable.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    tax_policy_version = models.ForeignKey(
        PlatformTaxPolicyVersion,
        on_delete=models.PROTECT,
        related_name="tax_rules",
    )

    tax_type_code = models.CharField(
        max_length=40,
    )

    service_classification_code = models.CharField(
        max_length=80,
    )

    tax_treatment_code = models.CharField(
        max_length=40,
    )

    tax_rate = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.000000"))],
    )

    is_tax_inclusive = models.BooleanField(default=False)

    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = [
            "tax_policy_version",
            "tax_type_code",
            "service_classification_code",
        ]

        verbose_name = "Platform tax rule"
        verbose_name_plural = "Platform tax rules"

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "tax_policy_version",
                    "tax_type_code",
                    "service_classification_code",
                ],
                name="uq_taxrule_version_type_class",
            ),
            models.CheckConstraint(
                condition=(
                    Q(tax_rate__isnull=True)
                    | Q(tax_rate__gte=Decimal("0.000000"))
                ),
                name="ck_taxrule_rate_nonneg",
            ),
        ]

        indexes = [
            models.Index(
                fields=["tax_policy_version", "is_active"],
                name="ix_taxrule_version_active",
            ),
        ]

    def clean(self):
        super().clean()

        if self.tax_type_code:
            self.tax_type_code = self.tax_type_code.strip().upper()

        if self.service_classification_code:
            self.service_classification_code = (
                self.service_classification_code.strip().upper()
            )

        if self.tax_treatment_code:
            self.tax_treatment_code = (
                self.tax_treatment_code.strip().upper()
            )

        if self.tax_rate is not None and self.tax_rate < Decimal("0.000000"):
            raise ValidationError({
                "tax_rate": "Tax rate cannot be negative."
            })

        if (
            self.tax_policy_version_id
            and self.tax_policy_version.status
            != PlatformTaxPolicyVersion.Status.DRAFT
        ):
            existing = (
                type(self).objects.filter(pk=self.pk).first()
                if self.pk else None
            )

            if existing is None:
                raise ValidationError(
                    "Tax rules can only be created under a DRAFT policy version."
                )

    def save(self, *args, **kwargs):
        existing = None

        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            if (
                existing.tax_policy_version_id
                != self.tax_policy_version_id
            ):
                raise ValidationError(
                    "A tax rule cannot be moved to another policy version."
                )

            if (
                existing.tax_policy_version.status
                != PlatformTaxPolicyVersion.Status.DRAFT
            ):
                raise ValidationError(
                    "Tax rules belonging to a published or retired "
                    "policy version are immutable."
                )

        elif (
            self.tax_policy_version_id
            and self.tax_policy_version.status
            != PlatformTaxPolicyVersion.Status.DRAFT
        ):
            raise ValidationError(
                "Tax rules can only be created under a DRAFT policy version."
            )

        if self.tax_type_code:
            self.tax_type_code = self.tax_type_code.strip().upper()

        if self.service_classification_code:
            self.service_classification_code = (
                self.service_classification_code.strip().upper()
            )

        if self.tax_treatment_code:
            self.tax_treatment_code = (
                self.tax_treatment_code.strip().upper()
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if (
            self.tax_policy_version.status
            != PlatformTaxPolicyVersion.Status.DRAFT
        ):
            raise ValidationError(
                "Tax rules belonging to a published or retired "
                "policy version cannot be deleted."
            )

        super().delete(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.tax_policy_version.code} - "
            f"{self.tax_type_code} - "
            f"{self.service_classification_code}"
        )


# ============================================================
# 16. PLATFORM INVOICE LINE
# ============================================================

class PlatformInvoiceLine(TimeStampedModel):
    """
    An item charged on a platform invoice.

    Exactly one billing source is required:
    a subscription period or a subscription change.

    Invoice lines become immutable once their invoice is issued.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    invoice = models.ForeignKey(
        PlatformInvoice,
        on_delete=models.PROTECT,
        related_name="lines",
    )

    subscription_period = models.ForeignKey(
        SubscriptionPeriod,
        on_delete=models.PROTECT,
        related_name="platform_invoice_lines",
        null=True,
        blank=True,
    )

    subscription_change = models.ForeignKey(
        SubscriptionChange,
        on_delete=models.PROTECT,
        related_name="platform_invoice_lines",
        null=True,
        blank=True,
    )

    description = models.CharField(max_length=255)

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("1.00"),
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    unit_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    line_subtotal = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    discount_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    tax_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    line_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    class Meta:
        ordering = ["created_at", "id"]

        verbose_name = "Platform invoice line"
        verbose_name_plural = "Platform invoice lines"

        constraints = [
            models.UniqueConstraint(
                fields=["subscription_change"],
                condition=Q(subscription_change__isnull=False),
                name="uq_invline_change_once",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        subscription_period__isnull=False,
                        subscription_change__isnull=True,
                    )
                    | Q(
                        subscription_period__isnull=True,
                        subscription_change__isnull=False,
                    )
                ),
                name="ck_invline_source_one",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=Decimal("0.00")),
                name="ck_invline_quantity_positive",
            ),
            models.CheckConstraint(
                condition=Q(unit_amount__gte=Decimal("0.00")),
                name="ck_invline_unit_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(line_subtotal__gte=Decimal("0.00")),
                name="ck_invline_subtotal_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(discount_amount__gte=Decimal("0.00")),
                name="ck_invline_discount_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(discount_amount__lte=F("line_subtotal")),
                name="ck_invline_discount_lte_sub",
            ),
            models.CheckConstraint(
                condition=Q(tax_amount__gte=Decimal("0.00")),
                name="ck_invline_tax_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(line_total__gte=Decimal("0.00")),
                name="ck_invline_total_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(
                    line_total=(
                        F("line_subtotal")
                        - F("discount_amount")
                        + F("tax_amount")
                    )
                ),
                name="ck_invline_total_sum",
            ),
        ]

        indexes = [
            models.Index(
                fields=["invoice", "created_at"],
                name="ix_invline_invoice_created",
            ),
            models.Index(
                fields=["subscription_period"],
                name="ix_invline_period",
            ),
            models.Index(
                fields=["subscription_change"],
                name="ix_invline_change",
            ),
        ]

    def clean(self):
        super().clean()

        if not self.invoice_id:
            return

        if not self.subscription_period_id and not self.subscription_change_id:
            raise ValidationError({
                "subscription_period": (
                    "An invoice line must reference either a subscription "
                    "period or a subscription change."
                )
            })

        if (
            self.subscription_period_id
            and self.subscription_change_id
        ):
            raise ValidationError(
                "An invoice line cannot reference both a period and a change."
            )

        expected_subtotal = (
            self.quantity * self.unit_amount
        ).quantize(Decimal("0.01"))

        if self.line_subtotal != expected_subtotal:
            raise ValidationError({
                "line_subtotal": (
                    "Line subtotal must equal quantity multiplied "
                    "by unit amount, rounded to two decimal places."
                )
            })

        if self.discount_amount > self.line_subtotal:
            raise ValidationError({
                "discount_amount": (
                    "Line discount cannot exceed the line subtotal."
                )
            })

        expected_total = (
            self.line_subtotal
            - self.discount_amount
            + self.tax_amount
        )

        if self.line_total != expected_total:
            raise ValidationError({
                "line_total": (
                    "Line total must equal subtotal minus discount plus tax."
                )
            })

        invoice = self.invoice

        if (
            invoice.status != PlatformInvoice.Status.DRAFT
            and self.pk is None
        ):
            raise ValidationError(
                "Lines can only be added to a draft invoice."
            )

        if self.subscription_period_id:
            period = self.subscription_period

            if period.subscription_id != invoice.subscription_id:
                raise ValidationError({
                    "subscription_period": (
                        "The line period must belong to the invoice subscription."
                    )
                })

            if period.subscription.organisation_id != invoice.organisation_id:
                raise ValidationError({
                    "subscription_period": (
                        "The line period must belong to the invoice organisation."
                    )
                })

            if period.pk != invoice.subscription_period_id:
                raise ValidationError({
                    "subscription_period": (
                        "The line period must match the invoice header period."
                    )
                })

            if invoice.purpose == PlatformInvoice.Purpose.UPGRADE:
                raise ValidationError({
                    "subscription_period": (
                        "An upgrade invoice line must reference a "
                        "subscription change."
                    )
                })

            if (
                invoice.purpose == PlatformInvoice.Purpose.NEW_SUBSCRIPTION
                and period.offer.purpose != SubscriptionOffer.Purpose.NEW
            ):
                raise ValidationError({
                    "subscription_period": (
                        "A new subscription line must reference a NEW period."
                    )
                })

            if (
                invoice.purpose == PlatformInvoice.Purpose.RENEWAL
                and period.offer.purpose != SubscriptionOffer.Purpose.RENEWAL
            ):
                raise ValidationError({
                    "subscription_period": (
                        "A renewal line must reference a RENEWAL period."
                    )
                })

        if self.subscription_change_id:
            change = self.subscription_change

            if invoice.purpose != PlatformInvoice.Purpose.UPGRADE:
                raise ValidationError({
                    "subscription_change": (
                        "A subscription change line requires an UPGRADE invoice."
                    )
                })

            if change.subscription_id != invoice.subscription_id:
                raise ValidationError({
                    "subscription_change": (
                        "The change must belong to the invoice subscription."
                    )
                })

            if change.subscription.organisation_id != invoice.organisation_id:
                raise ValidationError({
                    "subscription_change": (
                        "The change must belong to the invoice organisation."
                    )
                })

            if change.source_period_id != invoice.subscription_period_id:
                raise ValidationError({
                    "subscription_change": (
                        "The change source period must match the invoice header period."
                    )
                })

            if change.offer.status != SubscriptionOffer.Status.ACCEPTED:
                raise ValidationError({
                    "subscription_change": (
                        "An upgrade invoice requires an accepted upgrade offer."
                    )
                })

            try:
                snapshot = change.snapshot
            except SubscriptionChangeSnapshot.DoesNotExist:
                raise ValidationError({
                    "subscription_change": (
                        "An upgrade invoice line requires a financial snapshot."
                    )
                })

            if snapshot.currency != invoice.currency:
                raise ValidationError({
                    "subscription_change": (
                        "The upgrade snapshot currency must match the invoice."
                    )
                })

            if self.line_subtotal != snapshot.prorated_upgrade_charge:
                raise ValidationError({
                    "line_subtotal": (
                        "Upgrade line subtotal must match the approved "
                        "prorated upgrade charge."
                    )
                })

    def save(self, *args, **kwargs):
        existing = None

        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            if existing.invoice_id != self.invoice_id:
                raise ValidationError(
                    "An invoice line cannot be moved to another invoice."
                )

            if existing.invoice.status != PlatformInvoice.Status.DRAFT:
                raise ValidationError(
                    "Issued invoice lines are immutable."
                )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.invoice.status != PlatformInvoice.Status.DRAFT:
            raise ValidationError(
                "An issued invoice line cannot be deleted."
            )

        super().delete(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.invoice.invoice_number} - "
            f"{self.description}"
        )

# ============================================================
# 17. PLATFORM INVOICE TAX LINE
# ============================================================

class PlatformInvoiceTaxLine(models.Model):
    """
    Immutable tax-calculation snapshot attached to an invoice line.

    The record preserves the tax rule and calculation details used
    when the invoice was prepared.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    invoice = models.ForeignKey(
        PlatformInvoice,
        on_delete=models.PROTECT,
        related_name="tax_lines",
    )

    invoice_line = models.ForeignKey(
        PlatformInvoiceLine,
        on_delete=models.PROTECT,
        related_name="tax_lines",
    )

    tax_rule = models.ForeignKey(
        PlatformTaxRule,
        on_delete=models.PROTECT,
        related_name="invoice_tax_lines",
    )

    tax_type_code = models.CharField(max_length=40)

    tax_jurisdiction = models.CharField(max_length=100)

    tax_rate = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.000000"))],
    )

    taxable_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    tax_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    is_tax_inclusive = models.BooleanField(default=False)

    tax_treatment_reference = models.CharField(
        max_length=120,
        null=True,
        blank=True,
    )

    calculation_policy_version = models.CharField(max_length=30)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

        verbose_name = "Platform invoice tax line"
        verbose_name_plural = "Platform invoice tax lines"

        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(tax_rate__isnull=True)
                    | Q(tax_rate__gte=Decimal("0.000000"))
                ),
                name="ck_inv_tax_rate_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(taxable_amount__gte=Decimal("0.00")),
                name="ck_inv_tax_base_nonneg",
            ),
            models.CheckConstraint(
                condition=Q(tax_amount__gte=Decimal("0.00")),
                name="ck_inv_tax_amount_nonneg",
            ),
        ]

        indexes = [
            models.Index(
                fields=["invoice", "created_at"],
                name="ix_inv_tax_invoice_created",
            ),
            models.Index(
                fields=["invoice_line"],
                name="ix_inv_tax_line",
            ),
            models.Index(
                fields=["tax_rule"],
                name="ix_inv_tax_rule",
            ),
        ]

    def clean(self):
        super().clean()

        if not all([
            self.invoice_id,
            self.invoice_line_id,
            self.tax_rule_id,
        ]):
            return

        if self.invoice_line.invoice_id != self.invoice_id:
            raise ValidationError({
                "invoice_line": (
                    "The invoice tax line and invoice line "
                    "must reference the same invoice."
                )
            })

        invoice = self.invoice
        rule = self.tax_rule
        policy = rule.tax_policy_version

        if invoice.tax_policy_version_id != policy.pk:
            raise ValidationError({
                "tax_rule": (
                    "The tax rule must belong to the policy version "
                    "recorded on the invoice."
                )
            })

        if not rule.is_active:
            raise ValidationError({
                "tax_rule": "An inactive tax rule cannot be applied."
            })

        if policy.status != PlatformTaxPolicyVersion.Status.PUBLISHED:
            raise ValidationError({
                "tax_rule": (
                    "An invoice tax line requires a published tax policy."
                )
            })

        if self.tax_type_code.strip().upper() != rule.tax_type_code:
            raise ValidationError({
                "tax_type_code": (
                    "Tax type code must match the selected tax rule."
                )
            })

        if self.tax_rate != rule.tax_rate:
            raise ValidationError({
                "tax_rate": (
                    "Tax rate must preserve the selected tax rule's rate."
                )
            })

        if self.is_tax_inclusive != rule.is_tax_inclusive:
            raise ValidationError({
                "is_tax_inclusive": (
                    "Tax-inclusive treatment must match the selected tax rule."
                )
            })

        if (
            self.tax_jurisdiction.strip().upper()
            != policy.jurisdiction_code
        ):
            raise ValidationError({
                "tax_jurisdiction": (
                    "Tax jurisdiction must match the selected policy version."
                )
            })

        if not self.calculation_policy_version.strip():
            raise ValidationError({
                "calculation_policy_version": (
                    "A calculation-policy version is required."
                )
            })

        if invoice.status != PlatformInvoice.Status.DRAFT and self.pk is None:
            raise ValidationError(
                "Tax lines can only be added to a draft invoice."
            )

    def save(self, *args, **kwargs):
        existing = None

        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            if existing.invoice_id != self.invoice_id:
                raise ValidationError(
                    "An invoice tax line cannot be moved to another invoice."
                )

            if existing.invoice.status != PlatformInvoice.Status.DRAFT:
                raise ValidationError(
                    "Issued invoice tax-line snapshots are immutable."
                )

        if self.tax_type_code:
            self.tax_type_code = self.tax_type_code.strip().upper()

        if self.tax_jurisdiction:
            self.tax_jurisdiction = (
                self.tax_jurisdiction.strip().upper()
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.invoice.status != PlatformInvoice.Status.DRAFT:
            raise ValidationError(
                "Issued invoice tax-line snapshots cannot be deleted."
            )

        super().delete(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.invoice.invoice_number} - "
            f"{self.tax_type_code} - "
            f"{self.tax_jurisdiction}"
        )

# ============================================================
# 18. PLATFORM PAYMENT
# ============================================================

class PlatformPayment(models.Model):
    """
    Records a payment submitted by an organisation.

    Payment verification is performed independently from
    submission. Financial evidence is retained permanently
    as part of the payment audit trail.
    """

    class Method(models.TextChoices):
        BANK_TRANSFER = "BANK_TRANSFER", "Bank transfer"
        MANUAL_OTHER = "MANUAL_OTHER", "Other manual payment"

    class Status(models.TextChoices):
        PENDING_VERIFICATION = (
            "PENDING_VERIFICATION",
            "Pending verification",
        )
        VERIFIED = "VERIFIED", "Verified"
        REJECTED = "REJECTED", "Rejected"
        REVERSED = "REVERSED", "Reversed"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="platform_payments",
    )

    payment_reference = models.CharField(
        max_length=120,
    )

    method = models.CharField(
        max_length=30,
        choices=Method.choices,
    )

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PENDING_VERIFICATION,
    )

    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01")),
        ],
    )

    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{3}$",
                message="Currency must be a three-letter uppercase code.",
            )
        ],
    )

    paid_at = models.DateTimeField()

    evidence_file = models.OneToOneField(
        FileAsset,
        on_delete=models.PROTECT,
        related_name="platform_payment",
    )

    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_platform_payments",
    )

    submitted_at = models.DateTimeField(
        default=timezone.now,
        editable=False,
    )

    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="verified_platform_payments",
        null=True,
        blank=True,
    )

    verified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    verification_note = models.TextField(
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "platform_billing_platformpayment"

        ordering = ["-submitted_at", "-id"]

        verbose_name = "Platform payment"
        verbose_name_plural = "Platform payments"

        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "payment_reference"],
                name="uq_payment_org_ref",
            ),
            models.CheckConstraint(
                condition=Q(amount__gt=Decimal("0.00")),
                name="ck_payment_amount_pos",
            ),
            models.CheckConstraint(
                condition=Q(
                    method__in=[
                        "BANK_TRANSFER",
                        "MANUAL_OTHER",
                    ]
                ),
                name="ck_payment_method_valid",
            ),

                        models.CheckConstraint(
                condition=(
                    Q(
                        status="PENDING_VERIFICATION",
                        verified_by__isnull=True,
                        verified_at__isnull=True,
                    )
                    | Q(
                        status__in=[
                            "VERIFIED",
                            "REJECTED",
                            "REVERSED",
                        ],
                        verified_by__isnull=False,
                        verified_at__isnull=False,
                    )
                ),
                name="ck_payment_review_state",
            ),
            models.CheckConstraint(
                condition=(
                    Q(verified_by__isnull=True)
                    | ~Q(submitted_by=F("verified_by"))
                ),
                name="ck_payment_maker_checker",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status__in=[
                            "PENDING_VERIFICATION",
                            "VERIFIED",
                            "REVERSED",
                        ]
                    )
                    | ~Q(verification_note="")
                ),
                name="ck_payment_reject_note",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "PENDING_VERIFICATION",
                        "VERIFIED",
                        "REJECTED",
                        "REVERSED",
                    ]
                ),
                name="ck_payment_status_valid",
            ),
        ]

        indexes = [
            models.Index(
                fields=["organisation", "status"],
                name="ix_payment_org_status",
            ),
            models.Index(
                fields=["submitted_at"],
                name="ix_payment_submitted",
            ),
            models.Index(
                fields=["paid_at"],
                name="ix_payment_paid_at",
            ),
        ]

    def clean(self):
        super().clean()

        if self.payment_reference:
            self.payment_reference = self.payment_reference.strip()

        if self.currency:
            self.currency = self.currency.strip().upper()

        errors = {}

        # Evidence ownership and classification.
        if self.organisation_id and self.evidence_file_id:
            evidence = self.evidence_file

            if evidence.organisation_id != self.organisation_id:
                errors["evidence_file"] = (
                    "Payment evidence must belong to the same organisation."
                )
            elif evidence.category != FileAsset.Category.FINANCIAL_DOCUMENT:
                errors["evidence_file"] = (
                    "Payment evidence must be a financial document."
                )
            elif evidence.visibility != FileAsset.Visibility.PRIVATE:
                errors["evidence_file"] = (
                    "Payment evidence must have private visibility."
                )
            elif evidence.status != FileAsset.Status.ACTIVE:
                errors["evidence_file"] = (
                    "Payment evidence must be active."
                )

        # Verification lifecycle.
        if self.status == self.Status.PENDING_VERIFICATION:
            if self.verified_by_id or self.verified_at:
                errors["status"] = (
                    "A pending payment cannot contain verification details."
                )

        else:
            if not self.verified_by_id or not self.verified_at:
                errors["status"] = (
                    "A reviewed payment must have a reviewer and review timestamp."
                )

            if (
                self.submitted_by_id
                and self.verified_by_id
                and self.submitted_by_id == self.verified_by_id
            ):
                errors["verified_by"] = (
                    "The payment submitter cannot verify their own payment."
                )

        if (
            self.status == self.Status.REJECTED
            and not self.verification_note.strip()
        ):
            errors["verification_note"] = (
                "A rejection reason is required."
            )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        existing = None

        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            immutable_fields = [
                "organisation_id",
                "payment_reference",
                "method",
                "amount",
                "currency",
                "paid_at",
                "evidence_file_id",
                "submitted_by_id",
                "submitted_at",
            ]

            changed_fields = [
                field
                for field in immutable_fields
                if getattr(existing, field) != getattr(self, field)
            ]

            if changed_fields:
                raise ValidationError(
                    "Submitted payment details cannot be changed."
                )

            reviewer_fields_changed = any(
                getattr(existing, field) != getattr(self, field)
                for field in [
                    "verified_by_id",
                    "verified_at",
                    "verification_note",
                ]
            )

            allowed_transitions = {
                self.Status.PENDING_VERIFICATION: {
                    self.Status.PENDING_VERIFICATION,
                    self.Status.VERIFIED,
                    self.Status.REJECTED,
                },
                self.Status.VERIFIED: {
                    self.Status.VERIFIED,
                    self.Status.REVERSED,
                },
                self.Status.REJECTED: {
                    self.Status.REJECTED,
                },
                self.Status.REVERSED: {
                    self.Status.REVERSED,
                },
            }

            if self.status not in allowed_transitions[existing.status]:
                raise ValidationError(
                    "The requested payment status transition is not permitted."
                )

            if (
                existing.status != self.Status.PENDING_VERIFICATION
                and reviewer_fields_changed
            ):
                raise ValidationError(
                    "Payment review details cannot be changed after the decision."
                )

        elif self.status != self.Status.PENDING_VERIFICATION:
            raise ValidationError(
                "New payments must begin in pending verification status."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Payment records cannot be deleted. Preserve the financial audit trail."
        )

    def __str__(self):
        return (
            f"{self.payment_reference} - "
            f"{self.organisation.display_name} - "
            f"{self.amount} {self.currency}"
        )


# ============================================================
# 19. PLATFORM PAYMENT ALLOCATION
# ============================================================

class PlatformPaymentAllocation(models.Model):
    """
    Applies part or all of a verified payment to an invoice.

    Allocations are retained as financial records. Reversal
    changes their status but does not delete them.
    """

    class Status(models.TextChoices):
        ALLOCATED = "ALLOCATED", "Allocated"
        REVERSED = "REVERSED", "Reversed"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    payment = models.ForeignKey(
        PlatformPayment,
        on_delete=models.PROTECT,
        related_name="allocations",
    )

    invoice = models.ForeignKey(
        PlatformInvoice,
        on_delete=models.PROTECT,
        related_name="payment_allocations",
    )

    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01")),
        ],
    )

    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{3}$",
                message="Currency must be a three-letter uppercase code.",
            )
        ],
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ALLOCATED,
    )

    allocated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_platform_payment_allocations",
    )

    allocated_at = models.DateTimeField(
        default=timezone.now,
        editable=False,
    )

    reversed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reversed_platform_payment_allocations",
        null=True,
        blank=True,
    )

    reversed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    reversal_reason = models.TextField(blank=True)

    class Meta:
        db_table = "platform_billing_platformpaymentallocation"

        ordering = ["-allocated_at", "-id"]

        verbose_name = "Platform payment allocation"
        verbose_name_plural = "Platform payment allocations"

        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=Decimal("0.00")),
                name="ck_payalloc_amount_pos",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=["ALLOCATED", "REVERSED"]
                ),
                name="ck_payalloc_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status="ALLOCATED",
                        reversed_by__isnull=True,
                        reversed_at__isnull=True,
                        reversal_reason="",
                    )
                    | (
                        Q(
                            status="REVERSED",
                            reversed_by__isnull=False,
                            reversed_at__isnull=False,
                        )
                        & ~Q(reversal_reason="")
                    )
                ),
                name="ck_payalloc_reversal_state",
            ),
            models.UniqueConstraint(
                fields=["payment", "invoice"],
                condition=Q(status="ALLOCATED"),
                name="uq_payalloc_active_pair",
            ),
        ]

        indexes = [
            models.Index(
                fields=["payment", "status"],
                name="ix_payalloc_payment_status",
            ),
            models.Index(
                fields=["invoice", "status"],
                name="ix_payalloc_invoice_status",
            ),
            models.Index(
                fields=["allocated_at"],
                name="ix_payalloc_allocated_at",
            ),
        ]

    def clean(self):
        super().clean()

        if self.currency:
            self.currency = self.currency.strip().upper()

        errors = {}

        if self.payment_id and self.invoice_id:
            payment = self.payment
            invoice = self.invoice

            if payment.organisation_id != invoice.organisation_id:
                errors["invoice"] = (
                    "Payment and invoice must belong to the same organisation."
                )

            if self.currency != payment.currency:
                errors["currency"] = (
                    "Allocation currency must match the payment currency."
                )

            if self.currency != invoice.currency:
                errors["currency"] = (
                    "Allocation currency must match the invoice currency."
                )

            if self.status == self.Status.ALLOCATED:

                if payment.status != PlatformPayment.Status.VERIFIED:
                    errors["payment"] = (
                        "Only verified payments can be allocated."
                    )

                if invoice.status not in {
                    PlatformInvoice.Status.ISSUED,
                    PlatformInvoice.Status.PARTIALLY_PAID,
                    PlatformInvoice.Status.OVERDUE,
                }:
                    errors["invoice"] = (
                        "Only issued, partially paid, or overdue invoices "
                        "can receive allocations."
                    )

                # Check aggregate payment allocation.
                existing_payment_allocations = (
                    type(self).objects.filter(
                        payment_id=self.payment_id,
                        status=self.Status.ALLOCATED,
                    )
                )

                if self.pk:
                    existing_payment_allocations = (
                        existing_payment_allocations.exclude(pk=self.pk)
                    )

                payment_allocated = (
                    existing_payment_allocations.aggregate(
                        total=Sum("amount")
                    )["total"] or Decimal("0.00")
                )

                if payment_allocated + self.amount > payment.amount:
                    errors["amount"] = (
                        "The allocation exceeds the payment's "
                        "remaining unallocated amount."
                    )

                # Check aggregate invoice allocation.
                existing_invoice_allocations = (
                    type(self).objects.filter(
                        invoice_id=self.invoice_id,
                        status=self.Status.ALLOCATED,
                    )
                )

                if self.pk:
                    existing_invoice_allocations = (
                        existing_invoice_allocations.exclude(pk=self.pk)
                    )

                invoice_allocated = (
                    existing_invoice_allocations.aggregate(
                        total=Sum("amount")
                    )["total"] or Decimal("0.00")
                )

                if invoice_allocated + self.amount > invoice.total:
                    errors["amount"] = (
                        "The allocation exceeds the invoice's "
                        "remaining outstanding balance."
                    )

        if self.status == self.Status.ALLOCATED:
            if self.reversed_by_id or self.reversed_at:
                errors["status"] = (
                    "An active allocation cannot contain reversal details."
                )

            if self.reversal_reason:
                errors["reversal_reason"] = (
                    "An active allocation cannot have a reversal reason."
                )

        elif self.status == self.Status.REVERSED:
            if not all([
                self.reversed_by_id,
                self.reversed_at,
                self.reversal_reason.strip(),
            ]):
                errors["status"] = (
                    "A reversed allocation requires a reviewer, "
                    "timestamp, and reason."
                )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        existing = None

        if self.pk:
            existing = type(self).objects.filter(pk=self.pk).first()

        if existing:
            immutable_fields = [
                "payment_id",
                "invoice_id",
                "amount",
                "currency",
                "allocated_by_id",
                "allocated_at",
            ]

            if any(
                getattr(existing, field) != getattr(self, field)
                for field in immutable_fields
            ):
                raise ValidationError(
                    "Allocation financial details cannot be changed."
                )

            if existing.status == self.Status.REVERSED:
                if (
                    self.status != self.Status.REVERSED
                    or existing.reversed_by_id != self.reversed_by_id
                    or existing.reversed_at != self.reversed_at
                    or existing.reversal_reason != self.reversal_reason
                ):
                    raise ValidationError(
                        "Reversed allocation records are immutable."
                    )

            elif self.status not in {
                self.Status.ALLOCATED,
                self.Status.REVERSED,
            }:
                raise ValidationError(
                    "Invalid payment allocation status transition."
                )

        elif self.status != self.Status.ALLOCATED:
            raise ValidationError(
                "New allocations must begin in allocated status."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Payment allocations cannot be deleted. "
            "Use the allocation reversal process."
        )

    def __str__(self):
        return (
            f"{self.payment.payment_reference} -> "
            f"{self.invoice.invoice_number}: "
            f"{self.amount} {self.currency}"
        )

# ============================================================
# 20. PLATFORM PAYMENT EVENT
# ============================================================

class PlatformPaymentEvent(models.Model):
    """
    Immutable audit trail for payment and allocation activities.

    Events record who performed an action, when it happened,
    and the financial amount associated with that action.
    """

    class EventType(models.TextChoices):
        PAYMENT_SUBMITTED = "PAYMENT_SUBMITTED", "Payment submitted"
        PAYMENT_VERIFIED = "PAYMENT_VERIFIED", "Payment verified"
        PAYMENT_REJECTED = "PAYMENT_REJECTED", "Payment rejected"
        PAYMENT_REVERSED = "PAYMENT_REVERSED", "Payment reversed"
        PAYMENT_ALLOCATED = "PAYMENT_ALLOCATED", "Payment allocated"
        ALLOCATION_REVERSED = "ALLOCATION_REVERSED", "Allocation reversed"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    payment = models.ForeignKey(
        PlatformPayment,
        on_delete=models.PROTECT,
        related_name="events",
    )

    allocation = models.ForeignKey(
        PlatformPaymentAllocation,
        on_delete=models.PROTECT,
        related_name="events",
        null=True,
        blank=True,
    )

    event_type = models.CharField(
        max_length=30,
        choices=EventType.choices,
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="platform_payment_events",
    )

    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01")),
        ],
    )

    currency = models.CharField(
        max_length=3,
        validators=[
            RegexValidator(
                regex=r"^[A-Z]{3}$",
                message="Currency must be a three-letter uppercase code.",
            )
        ],
    )

    note = models.TextField(blank=True)

    metadata = models.JSONField(
        default=dict,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "platform_billing_platformpaymentevent"

        ordering = ["created_at", "id"]

        verbose_name = "Platform payment event"
        verbose_name_plural = "Platform payment events"

        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=Decimal("0.00")),
                name="ck_payevent_amount_pos",
            ),
            models.CheckConstraint(
                condition=Q(
                    event_type__in=[
                        "PAYMENT_SUBMITTED",
                        "PAYMENT_VERIFIED",
                        "PAYMENT_REJECTED",
                        "PAYMENT_REVERSED",
                        "PAYMENT_ALLOCATED",
                        "ALLOCATION_REVERSED",
                    ]
                ),
                name="ck_payevent_type_valid",
            ),
        ]

        indexes = [
            models.Index(
                fields=["payment", "created_at"],
                name="ix_payevent_payment_created",
            ),
            models.Index(
                fields=["allocation", "created_at"],
                name="ix_payevent_alloc_created",
            ),
            models.Index(
                fields=["event_type", "created_at"],
                name="ix_payevent_type_created",
            ),
        ]

    def clean(self):
        super().clean()

        if self.currency:
            self.currency = self.currency.strip().upper()

        errors = {}

        allocation_events = {
            self.EventType.PAYMENT_ALLOCATED,
            self.EventType.ALLOCATION_REVERSED,
        }

        if self.event_type in allocation_events:
            if not self.allocation_id:
                errors["allocation"] = (
                    "Allocation events must reference an allocation."
                )

        elif self.allocation_id:
            errors["allocation"] = (
                "Payment-level events cannot reference an allocation."
            )

        if self.payment_id:
            if self.event_type in allocation_events:
                if self.allocation_id:
                    allocation = self.allocation

                    if allocation.payment_id != self.payment_id:
                        errors["allocation"] = (
                            "The event allocation must belong to its payment."
                        )

                    if self.amount != allocation.amount:
                        errors["amount"] = (
                            "Allocation event amount must match the allocation."
                        )

                    if self.currency != allocation.currency:
                        errors["currency"] = (
                            "Allocation event currency must match the allocation."
                        )

            elif self.amount != self.payment.amount:
                errors["amount"] = (
                    "Payment event amount must match the payment amount."
                )

            elif self.currency != self.payment.currency:
                errors["currency"] = (
                    "Payment event currency must match the payment currency."
                )

        if (
            self.event_type == self.EventType.PAYMENT_REJECTED
            and not self.note.strip()
        ):
            errors["note"] = (
                "A rejection event must include a reason."
            )

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "Payment events are immutable and cannot be modified."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Payment events cannot be deleted."
        )

    def __str__(self):
        return (
            f"{self.event_type} - "
            f"{self.payment.payment_reference} - "
            f"{self.created_at}"
        )
class ApplicantPlanSelection(models.Model):
    """
    Preserves an applicant's selected subscription plan
    throughout registration and organisation application.
    """

    class Status(models.TextChoices):
        SELECTED = "SELECTED", "Selected"
        REGISTRATION_PENDING = "REGISTRATION_PENDING", "Registration Pending"
        REGISTERED = "REGISTERED", "Registered"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    reference = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
    )

    plan_version = models.ForeignKey(
        SubscriptionPlanVersion,
        on_delete=models.PROTECT,
        related_name="applicant_selections",
    )

    subscription_price = models.ForeignKey(
        SubscriptionPrice,
        on_delete=models.PROTECT,
        related_name="applicant_selections",
    )

    currency = models.CharField(max_length=3)

    applicant_email = models.EmailField(
        max_length=254,
        blank=True,
    )

    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="subscription_plan_selections",
    )

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.SELECTED,
    )

    selected_at = models.DateTimeField(auto_now_add=True)

    expires_at = models.DateTimeField()

    registered_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "platform_billing_applicant_plan_selection"

        indexes = [
            models.Index(
                fields=["applicant_email", "status"],
                name="ix_appplan_email_status",
            ),
            models.Index(
                fields=["status", "expires_at"],
                name="ix_appplan_status_expiry",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.plan_version_id and self.subscription_price_id:
            if (
                self.subscription_price.plan_version_id
                != self.plan_version_id
            ):
                errors["subscription_price"] = (
                    "The selected price must belong to the selected plan version."
                )

            if self.subscription_price.currency != self.currency:
                errors["currency"] = (
                    "The currency must match the selected subscription price."
                )

        if self.applicant_email:
            self.applicant_email = self.applicant_email.strip().lower()

        if self.applicant_id and not self.applicant_email:
            errors["applicant_email"] = (
                "An applicant email is required when an account is associated."
            )

        if (
            self.applicant_id
            and self.applicant.email.lower() != self.applicant_email
        ):
            errors["applicant"] = (
                "The applicant account email does not match the selection email."
            )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.reference} - "
            f"{self.plan_version.plan.name} - "
            f"{self.currency}"
        )