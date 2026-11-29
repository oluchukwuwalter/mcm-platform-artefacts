
from django.contrib import admin

from .models import FileAsset


@admin.register(FileAsset)
class FileAssetAdmin(admin.ModelAdmin):

    list_display = (
        "original_filename",
        "organisation",
        "category",
        "mime_type",
        "file_size",
        "visibility",
        "status",
        "created_at",
    )

    list_filter = (
        "category",
        "visibility",
        "status",
        "storage_backend",
        "created_at",
    )

    search_fields = (
        "original_filename",
        "stored_filename",
        "storage_key",
        "checksum_sha256",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
        "deleted_at",
        "checksum_sha256",
    )

    ordering = ("-created_at",)

    list_per_page = 50
