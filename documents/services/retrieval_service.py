from django.core.exceptions import (
    ObjectDoesNotExist,
    PermissionDenied,
)

from access_control.permissions import (
    has_organisation_permission,
    has_platform_permission,
)

from documents.models import FileAsset
from documents.services.storage_service import StorageService


class FileRetrievalService:
    """
    Secure retrieval of stored FileAsset objects.

    Enforces:
    - Active file status.
    - Public/private visibility.
    - Category-based public access restrictions.
    - Organisation-level access control.
    - Platform-level access control.
    - Storage existence checks.
    """

    def __init__(self, storage_service=None):
        self.storage_service = storage_service or StorageService()

    def get_authorised_file(
        self,
        *,
        file_asset_id,
        user=None,
    ):
        """
        Retrieve a FileAsset after checking access permissions.
        """

        # 1. Resolve the file.
        try:
            file_asset = FileAsset.objects.get(
                id=file_asset_id
            )
        except (
            FileAsset.DoesNotExist,
            ValueError,
            TypeError,
        ):
            raise ObjectDoesNotExist(
                "The requested file does not exist."
            )

        # 2. Only ACTIVE files can be retrieved.
        if file_asset.status != FileAsset.Status.ACTIVE:
            raise PermissionDenied(
                "This file is not available for retrieval."
            )

        # 3. Enforce category-based visibility restrictions.
        public_categories = {
            FileAsset.Category.IMAGE,
            FileAsset.Category.CERTIFICATE,
        }

        if file_asset.visibility == FileAsset.Visibility.PUBLIC:

            if file_asset.category not in public_categories:
                raise PermissionDenied(
                    "This file category cannot be publicly accessible."
                )

            return file_asset

        # 4. Other files require an authenticated active user.
        if (
            not user
            or not user.is_authenticated
            or not user.is_active
        ):
            raise PermissionDenied(
                "Authentication is required to access this file."
            )

        # 5. Enforce platform-level authorisation.
        if file_asset.organisation is None:

            authorised = has_platform_permission(
                user=user,
                permission_code="documents.view",
            )

        # 6. Enforce organisation-level authorisation.
        else:

            authorised = has_organisation_permission(
                user=user,
                organisation=file_asset.organisation,
                permission_code="documents.view",
            )

        if not authorised:
            raise PermissionDenied(
                "You do not have permission to access this file."
            )

        return file_asset

    def open_file(
        self,
        *,
        file_asset_id,
        user=None,
    ):
        """
        Authorise and open a file through the storage abstraction.

        Returns:
            tuple: (FileAsset, file_object)
        """

        file_asset = self.get_authorised_file(
            file_asset_id=file_asset_id,
            user=user,
        )

        # Confirm that the physical object exists.
        if not self.storage_service.file_exists(
            file_asset.storage_key
        ):
            raise ObjectDoesNotExist(
                "The stored file could not be found."
            )

        # Open the file using the storage abstraction.
        try:
            file_object = self.storage_service.open_file(
                file_asset.storage_key,
                mode="rb",
            )
        except FileNotFoundError:
            raise ObjectDoesNotExist(
                "The stored file could not be found."
            )

        return file_asset, file_object