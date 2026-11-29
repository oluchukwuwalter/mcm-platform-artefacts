from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

import tempfile
from io import BytesIO
from PIL import Image
from documents.services.upload_service import UploadService


def create_test_image():
    buffer = BytesIO()

    image = Image.new(
        "RGB",
        (100, 100),
        color="blue",
    )

    image.save(buffer, format="JPEG")

    return buffer.getvalue()

class UploadServiceTests(SimpleTestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.settings_override = override_settings(
            MEDIA_ROOT=self.temp_directory.name
        )
        self.settings_override.enable()

        self.upload_service = UploadService()

        self.valid_content = create_test_image()

        self.uploaded_file = SimpleUploadedFile(
            "identity.jpg",
            self.valid_content,
            content_type="image/jpeg",
        )

    def tearDown(self):
        self.settings_override.disable()
        self.temp_directory.cleanup()

    def test_valid_file_upload(self):
        result = self.upload_service.upload_file(
            uploaded_file=self.uploaded_file,
            category="IDENTITY",
        )

        self.assertEqual(
            result["original_filename"],
            "identity.jpg",
        )

        self.assertEqual(
            result["mime_type"],
            "image/jpeg",
        )

        self.assertTrue(
            result["storage_key"].startswith("platform/identity/")
        )

    def test_upload_returns_checksum(self):
        result = self.upload_service.upload_file(
            uploaded_file=self.uploaded_file,
            category="IDENTITY",
        )

        self.assertEqual(
            len(result["checksum_sha256"]),
            64,
        )

    def test_upload_rejects_invalid_file(self):
        invalid_file = SimpleUploadedFile(
            "malicious.exe",
            b"invalid-content",
            content_type="application/octet-stream",
        )

        with self.assertRaises(ValidationError):
            self.upload_service.upload_file(
                uploaded_file=invalid_file,
                category="OTHER",
            )

    def test_uploaded_file_exists_in_storage(self):
        result = self.upload_service.upload_file(
            uploaded_file=self.uploaded_file,
            category="IDENTITY",
        )

        self.assertTrue(
            self.upload_service.storage_service.file_exists(
                result["storage_key"]
            )
        )

    def test_uploaded_file_size_matches_metadata(self):
        result = self.upload_service.upload_file(
            uploaded_file=self.uploaded_file,
            category="IDENTITY",
        )

        self.assertEqual(
            result["file_size"],
            len(self.valid_content),
        )

    def test_organisation_upload(self):
        from uuid import uuid4

        organisation_id = uuid4()

        result = self.upload_service.upload_file(
            uploaded_file=self.uploaded_file,
            organisation_id=organisation_id,
            category="IDENTITY",
        )

        self.assertTrue(
            result["storage_key"].startswith(
                f"organisations/{organisation_id}/identity/"
            )
        )