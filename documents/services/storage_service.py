from documents.storage.keys import generate_storage_key
from documents.storage.local import LocalFileStorage


class StorageService:
    """
    Central service for document storage operations.

    Uses Django-compatible storage adapters and supports
    streaming uploaded files.
    """

    def __init__(self, backend=None):
        self.backend = backend or LocalFileStorage()

    def save_file(
        self,
        uploaded_file,
        organisation_id,
        category,
        file_extension,
    ):
        storage_key = generate_storage_key(
            organisation_id=organisation_id,
            category=category,
            file_extension=file_extension,
        )

        original_position = uploaded_file.tell()

        try:
            uploaded_file.seek(0)

            saved_key = self.backend.save(
                storage_key,
                uploaded_file,
            )

            return saved_key

        finally:
            uploaded_file.seek(original_position)

    def open_file(self, storage_key, mode="rb"):
        return self.backend.open(storage_key, mode)

    def file_exists(self, storage_key):
        return self.backend.exists(storage_key)

    def get_file_size(self, storage_key):
        return self.backend.size(storage_key)

    def delete_physical_file(self, storage_key):
        self.backend.delete(storage_key)