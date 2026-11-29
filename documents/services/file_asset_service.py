from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from access_control.permissions import (
    has_organisation_permission,
    has_platform_permission,
)

from documents.models import FileAsset
from documents.services.upload_service import UploadService
from organisations.models import Organisation


class FileAssetService:
    """
    Coordinates file upload, authorisation and FileAsset persistence.

    Physical storage and database persistence are handled separately,
    with compensating cleanup if database persistence fails.
    """

    def __init__(self, upload_service=None):
        self.upload_service = upload_service or UploadService()

    def upload_and_register_file(
        self,
        *,
        uploaded_file,
        user,
        organisation=None,
        category="OTHER",
    ):
        # 1. Validate the authenticated uploader.
        if not user or not user.is_authenticated or not user.is_active:
            raise PermissionDenied(
                "An active authenticated user is required."
            )

        # 2. Enforce the correct authorisation scope.
        if organisation is None:
            authorised = has_platform_permission(
                user=user,
                permission_code="documents.upload",
            )
        else:
            if not isinstance(organisation, Organisation):
                raise ValidationError(
                    "A valid organisation instance is required."
                )

            authorised = has_organisation_permission(
                user=user,
                organisation=organisation,
                permission_code="documents.upload",
            )

        if not authorised:
            raise PermissionDenied(
                "You do not have permission to upload files in this scope."
            )

        # 3. Validate and physically store the file.
        upload_result = self.upload_service.upload_file(
            uploaded_file=uploaded_file,
            organisation_id=(
                organisation.pk if organisation is not None else None
            ),
            category=category,
        )

        storage_key = upload_result["storage_key"]

        try:
            # 4. Persist the FileAsset record.
            with transaction.atomic():

                file_asset = FileAsset(
                    organisation=organisation,
                    uploaded_by=user,
                    original_filename=upload_result["original_filename"],
                    stored_filename=storage_key.rsplit("/", 1)[-1],
                    storage_key=storage_key,
                    storage_backend=upload_result["storage_backend"],
                    category=upload_result["category"],
                    mime_type=upload_result["mime_type"],
                    file_extension=upload_result["file_extension"],
                    file_size=upload_result["file_size"],
                    checksum_sha256=upload_result["checksum_sha256"],
                    visibility=FileAsset.Visibility.PRIVATE,
                    status=FileAsset.Status.ACTIVE,
                )

                # Run model and field validation.
                file_asset.full_clean()

                file_asset.save()

            return file_asset

        except Exception:
            # 5. Compensating cleanup if database persistence fails.
            try:
                self.upload_service.storage_service.delete_physical_file(
                    storage_key
                )
            except Exception:
                # Preserve the original exception.
                # Failed cleanup will require reconciliation.
                pass

            raise