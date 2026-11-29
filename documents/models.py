
import uuid

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

from organisations.models import Organisation


class FileAsset(models.Model):

    class Category(models.TextChoices):
        IMAGE = "IMAGE", "Image"
        DOCUMENT = "DOCUMENT", "Document"
        CERTIFICATE = "CERTIFICATE", "Certificate"
        IDENTITY = "IDENTITY", "Identity document"
        SUPPORTING_DOCUMENT = "SUPPORTING_DOCUMENT", "Supporting document"
        FINANCIAL_DOCUMENT = "FINANCIAL_DOCUMENT", "Financial document"
        OTHER = "OTHER", "Other"

    class Visibility(models.TextChoices):
        PRIVATE = "PRIVATE", "Private"
        PUBLIC = "PUBLIC", "Public"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        QUARANTINED = "QUARANTINED", "Quarantined"
        DELETED = "DELETED", "Deleted"

    class StorageBackend(models.TextChoices):
        LOCAL = "LOCAL", "Local filesystem"
        S3 = "S3", "S3-compatible object storage"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    organisation = models.ForeignKey(
        Organisation,
        on_delete=models.PROTECT,
        related_name="file_assets",
        null=True,
        blank=True,
    )

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="uploaded_file_assets",
        null=True,
        blank=True,
    )

    original_filename = models.CharField(max_length=255)

    stored_filename = models.CharField(max_length=255)

    storage_key = models.CharField(
        max_length=500,
        unique=True,
    )

    storage_backend = models.CharField(
        max_length=30,
        choices=StorageBackend.choices,
        default=StorageBackend.LOCAL,
    )

    category = models.CharField(
        max_length=40,
        choices=Category.choices,
        default=Category.OTHER,
    )

    mime_type = models.CharField(max_length=150)

    file_extension = models.CharField(
        max_length=15,
        blank=True,
    )

    file_size = models.PositiveBigIntegerField()
    

    checksum_sha256 = models.CharField(
        max_length=64,
        validators=[
            RegexValidator(
                regex=r"^[a-fA-F0-9]{64}$",
                message="A valid SHA-256 checksum is required.",
            )
        ],
    )

    visibility = models.CharField(
        max_length=20,
        choices=Visibility.choices,
        default=Visibility.PRIVATE,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
    )

    metadata = models.JSONField(
        default=dict,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    deleted_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "documents_fileasset"

        ordering = ["-created_at"]

        indexes = [
            models.Index(
                fields=["organisation", "category"],
                name="ix_file_org_category",
            ),
            models.Index(
                fields=["organisation", "status"],
                name="ix_file_org_status",
            ),
            models.Index(
                fields=["created_at"],
                name="ix_file_created",
            ),
            models.Index(
                fields=["visibility", "status"],
                name="ix_file_visibility_status",
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=Q(
                    category__in=[
                        "IMAGE",
                        "DOCUMENT",
                        "CERTIFICATE",
                        "IDENTITY",
                        "SUPPORTING_DOCUMENT",
                        "FINANCIAL_DOCUMENT",
                        "OTHER",
                    ]
                ),
                name="ck_file_category_valid",
            ),
            models.CheckConstraint(
                condition=Q(
                    visibility__in=["PRIVATE", "PUBLIC"]
                ),
                name="ck_file_visibility_valid",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=["ACTIVE", "QUARANTINED", "DELETED"]
                ),
                name="ck_file_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(file_size__gt=0),
                name="ck_file_size_positive",
            ),
            models.CheckConstraint(
                condition=Q(
                    storage_backend__in=["LOCAL", "S3"]
                ),
                name="ck_file_storage_backend_valid",
            ),
            models.CheckConstraint(
                condition=Q(
                    deleted_at__isnull=True,
                    status__in=["ACTIVE", "QUARANTINED"],
                )
                | Q(
                    deleted_at__isnull=False,
                    status="DELETED",
                ),
                name="ck_file_deleted_at_consistent",
            ),
        ]

    def __str__(self):
        return self.original_filename