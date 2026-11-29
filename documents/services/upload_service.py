from documents.services.storage_service import StorageService
from documents.validators.file_validator import validate_uploaded_file


class UploadService:
    """
    Coordinates file validation and physical storage.

    Database persistence is intentionally handled separately.
    """

    def __init__(self, storage_service=None):
        self.storage_service = storage_service or StorageService()

    def upload_file(
        self,
        uploaded_file,
        organisation_id=None,
        category="OTHER",
    ):
        # Validate file content, extension, size and category.
        file_metadata = validate_uploaded_file(
            uploaded_file=uploaded_file,
            category=category,
        )

        storage_key = None

        try:
            # Save the validated upload.
            storage_key = self.storage_service.save_file(
                uploaded_file=uploaded_file,
                organisation_id=organisation_id,
                category=category,
                file_extension=file_metadata["file_extension"],
            )

            # Confirm that the stored object exists.
            if not self.storage_service.file_exists(storage_key):
                raise RuntimeError(
                    "File storage verification failed."
                )

            # Confirm the stored size matches the validated size.
            stored_size = self.storage_service.get_file_size(
                storage_key
            )

            if stored_size != file_metadata["file_size"]:
                raise RuntimeError(
                    "Stored file size does not match validated file size."
                )

            return {
                **file_metadata,
                "organisation_id": organisation_id,
                "category": category,
                "storage_key": storage_key,
                "storage_backend": "LOCAL",
            }

        except Exception:
            # Compensating cleanup if a post-save operation fails.
            if storage_key:
                try:
                    self.storage_service.delete_physical_file(
                        storage_key
                    )
                except Exception:
                    # Preserve the original exception.
                    # A production cleanup/reconciliation mechanism
                    # should track failed physical deletions.
                    pass

            raise