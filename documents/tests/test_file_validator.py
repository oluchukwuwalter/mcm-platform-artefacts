import hashlib
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from PIL import Image
from pypdf import PdfWriter

from documents.validators.file_validator import (
    validate_uploaded_file,
    validate_filename,
    detect_file_type,
)


def create_test_image(image_format):
    """
    Generate a genuine image file in memory.
    """

    buffer = BytesIO()

    image = Image.new(
        "RGB",
        (100, 100),
        color="blue",
    )

    image.save(
        buffer,
        format=image_format,
    )

    return buffer.getvalue()


def create_test_pdf(encrypted=False):
    """
    Generate a genuine PDF document in memory.
    """

    writer = PdfWriter()

    writer.add_blank_page(
        width=300,
        height=400,
    )

    if encrypted:
        writer.encrypt("test-password")

    buffer = BytesIO()

    writer.write(buffer)

    return buffer.getvalue()


class FileValidatorTests(SimpleTestCase):

    # -------------------------------------------------
    # VALID IMAGE TESTS
    # -------------------------------------------------

    def test_valid_jpeg_upload(self):
        content = create_test_image("JPEG")

        uploaded_file = SimpleUploadedFile(
            "photo.jpg",
            content,
            content_type="image/jpeg",
        )

        result = validate_uploaded_file(
            uploaded_file,
            category="IMAGE",
        )

        self.assertEqual(
            result["mime_type"],
            "image/jpeg",
        )

        self.assertEqual(
            result["file_extension"],
            "jpg",
        )

        self.assertEqual(
            result["file_size"],
            len(content),
        )

    def test_valid_png_upload(self):
        content = create_test_image("PNG")

        uploaded_file = SimpleUploadedFile(
            "photo.png",
            content,
            content_type="image/png",
        )

        result = validate_uploaded_file(
            uploaded_file,
            category="IMAGE",
        )

        self.assertEqual(
            result["mime_type"],
            "image/png",
        )

    def test_valid_webp_upload(self):
        content = create_test_image("WEBP")

        uploaded_file = SimpleUploadedFile(
            "photo.webp",
            content,
            content_type="image/webp",
        )

        result = validate_uploaded_file(
            uploaded_file,
            category="IMAGE",
        )

        self.assertEqual(
            result["mime_type"],
            "image/webp",
        )

    # -------------------------------------------------
    # VALID PDF TESTS
    # -------------------------------------------------

    def test_valid_pdf_upload(self):
        content = create_test_pdf()

        uploaded_file = SimpleUploadedFile(
            "document.pdf",
            content,
            content_type="application/pdf",
        )

        result = validate_uploaded_file(
            uploaded_file,
            category="DOCUMENT",
        )

        self.assertEqual(
            result["mime_type"],
            "application/pdf",
        )

    # -------------------------------------------------
    # IMAGE STRUCTURAL VALIDATION
    # -------------------------------------------------

    def test_reject_corrupted_jpeg(self):
        content = b"\xff\xd8\xff" + b"\x00" * 100

        uploaded_file = SimpleUploadedFile(
            "corrupted.jpg",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="IMAGE",
            )

    def test_reject_corrupted_png(self):
        content = (
            b"\x89PNG\r\n\x1a\n"
            + b"\x00" * 100
        )

        uploaded_file = SimpleUploadedFile(
            "corrupted.png",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="IMAGE",
            )

    def test_reject_corrupted_webp(self):
        content = (
            b"RIFF"
            + b"\x00\x00\x00\x00"
            + b"WEBP"
            + b"\x00" * 100
        )

        uploaded_file = SimpleUploadedFile(
            "corrupted.webp",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="IMAGE",
            )

    def test_reject_image_format_mismatch(self):
        content = create_test_image("PNG")

        uploaded_file = SimpleUploadedFile(
            "photo.jpg",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="IMAGE",
            )

    # -------------------------------------------------
    # PDF STRUCTURAL VALIDATION
    # -------------------------------------------------

    def test_reject_invalid_pdf(self):
        content = (
            b"%PDF-1.7\n"
            + b"This is not a valid PDF document."
        )

        uploaded_file = SimpleUploadedFile(
            "invalid.pdf",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="DOCUMENT",
            )

    def test_reject_encrypted_pdf(self):
        content = create_test_pdf(
            encrypted=True,
        )

        uploaded_file = SimpleUploadedFile(
            "encrypted.pdf",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="DOCUMENT",
            )

    # -------------------------------------------------
    # EXTENSION AND CONTENT VALIDATION
    # -------------------------------------------------

    def test_reject_unsupported_extension(self):
        uploaded_file = SimpleUploadedFile(
            "program.exe",
            b"executable content",
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(uploaded_file)

    def test_reject_mismatched_extension(self):
        content = create_test_pdf()

        uploaded_file = SimpleUploadedFile(
            "document.jpg",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(uploaded_file)

    def test_reject_unrecognised_file_content(self):
        uploaded_file = SimpleUploadedFile(
            "document.pdf",
            b"This is not a real PDF signature.",
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(uploaded_file)

    def test_reject_empty_file(self):
        uploaded_file = SimpleUploadedFile(
            "empty.pdf",
            b"",
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(uploaded_file)

    # -------------------------------------------------
    # FILE SIZE VALIDATION
    # -------------------------------------------------

    def test_reject_image_exceeding_size_limit(self):
        content = (
            b"\xff\xd8\xff"
            + b"\x00" * (5 * 1024 * 1024)
        )

        uploaded_file = SimpleUploadedFile(
            "large.jpg",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="IMAGE",
            )

    def test_reject_pdf_exceeding_size_limit(self):
        content = (
            b"%PDF-1.7\n"
            + b"\x00" * (10 * 1024 * 1024)
        )

        uploaded_file = SimpleUploadedFile(
            "large.pdf",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="DOCUMENT",
            )

    # -------------------------------------------------
    # CATEGORY VALIDATION
    # -------------------------------------------------

    def test_reject_invalid_category(self):
        content = create_test_pdf()

        uploaded_file = SimpleUploadedFile(
            "document.pdf",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="INVALID_CATEGORY",
            )

    def test_reject_incompatible_category(self):
        content = create_test_pdf()

        uploaded_file = SimpleUploadedFile(
            "document.pdf",
            content,
        )

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="IMAGE",
            )

    # -------------------------------------------------
    # CHECKSUM VALIDATION
    # -------------------------------------------------

    def test_checksum_generation(self):
        content = create_test_pdf()

        uploaded_file = SimpleUploadedFile(
            "document.pdf",
            content,
        )

        result = validate_uploaded_file(
            uploaded_file,
        )

        expected_checksum = hashlib.sha256(
            content
        ).hexdigest()

        self.assertEqual(
            result["checksum_sha256"],
            expected_checksum,
        )

    # -------------------------------------------------
    # FILE POINTER RESTORATION
    # -------------------------------------------------

    def test_uploaded_file_pointer_is_restored(self):
        content = create_test_pdf()

        uploaded_file = SimpleUploadedFile(
            "document.pdf",
            content,
        )

        uploaded_file.seek(3)

        validate_uploaded_file(uploaded_file)

        self.assertEqual(
            uploaded_file.tell(),
            3,
        )

    def test_uploaded_file_pointer_restored_after_failure(self):
        content = b"\xff\xd8\xff" + b"\x00" * 100

        uploaded_file = SimpleUploadedFile(
            "corrupted.jpg",
            content,
        )

        uploaded_file.seek(2)

        with self.assertRaises(ValidationError):
            validate_uploaded_file(
                uploaded_file,
                category="IMAGE",
            )

        self.assertEqual(
            uploaded_file.tell(),
            2,
        )

    # -------------------------------------------------
    # FILENAME VALIDATION
    # -------------------------------------------------

    def test_reject_invalid_filename(self):
        with self.assertRaises(ValidationError):
            validate_filename("")

    # -------------------------------------------------
    # SIGNATURE DETECTION
    # -------------------------------------------------

    def test_detect_pdf_signature(self):
        result = detect_file_type(
            b"%PDF-1.7"
        )

        self.assertEqual(
            result,
            "application/pdf",
        )

    def test_reject_invalid_file_signature(self):
        with self.assertRaises(ValidationError):
            detect_file_type(
                b"INVALID FILE CONTENT"
            )