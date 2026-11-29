import os
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

from documents.services.storage_service import StorageService


class StorageServiceTests(SimpleTestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.settings_override = override_settings(
            MEDIA_ROOT=self.temp_directory.name
        )
        self.settings_override.enable()

        self.storage_service = StorageService()

        self.uploaded_file = SimpleUploadedFile(
            "identity.jpg",
            b"\xff\xd8\xff\xe0test-image-content",
            content_type="image/jpeg",
        )

    def tearDown(self):
        self.settings_override.disable()
        self.temp_directory.cleanup()

    def test_save_file(self):
        storage_key = self.storage_service.save_file(
            uploaded_file=self.uploaded_file,
            organisation_id=None,
            category="IDENTITY",
            file_extension="jpg",
        )

        self.assertTrue(
            self.storage_service.file_exists(storage_key)
        )

    def test_retrieve_saved_file(self):
        storage_key = self.storage_service.save_file(
            uploaded_file=self.uploaded_file,
            organisation_id=None,
            category="IDENTITY",
            file_extension="jpg",
        )

        with self.storage_service.open_file(storage_key) as stored_file:
            content = stored_file.read()

        self.assertEqual(
            content,
            b"\xff\xd8\xff\xe0test-image-content",
        )

    def test_get_file_size(self):
        storage_key = self.storage_service.save_file(
            uploaded_file=self.uploaded_file,
            organisation_id=None,
            category="IDENTITY",
            file_extension="jpg",
        )

        self.assertEqual(
            self.storage_service.get_file_size(storage_key),
            len(b"\xff\xd8\xff\xe0test-image-content"),
        )

    def test_delete_physical_file(self):
        storage_key = self.storage_service.save_file(
            uploaded_file=self.uploaded_file,
            organisation_id=None,
            category="IDENTITY",
            file_extension="jpg",
        )

        self.storage_service.delete_physical_file(storage_key)

        self.assertFalse(
            self.storage_service.file_exists(storage_key)
        )

    def test_organisation_file_storage(self):
        from uuid import uuid4

        organisation_id = uuid4()

        storage_key = self.storage_service.save_file(
            uploaded_file=self.uploaded_file,
            organisation_id=organisation_id,
            category="IDENTITY",
            file_extension="jpg",
        )

        self.assertTrue(
            storage_key.startswith(
                f"organisations/{organisation_id}/identity/"
            )
        )

        self.assertTrue(
            self.storage_service.file_exists(storage_key)
        )