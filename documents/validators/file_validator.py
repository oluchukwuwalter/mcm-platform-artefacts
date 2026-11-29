import hashlib
import os
import warnings
from io import BytesIO

from django.core.exceptions import ValidationError

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError


# File size limits in bytes.
MB = 1024 * 1024

MAX_IMAGE_SIZE = 5 * MB
MAX_DOCUMENT_SIZE = 10 * MB
MAX_GENERAL_SIZE = 10 * MB


# Approved file formats and their binary signatures.
ALLOWED_FORMATS = {
    ".jpg": {
        "mime_type": "image/jpeg",
        "category": "IMAGE",
        "image_format": "JPEG",
    },
    ".jpeg": {
        "mime_type": "image/jpeg",
        "category": "IMAGE",
        "image_format": "JPEG",
    },
    ".png": {
        "mime_type": "image/png",
        "category": "IMAGE",
        "image_format": "PNG",
    },
    ".webp": {
        "mime_type": "image/webp",
        "category": "IMAGE",
        "image_format": "WEBP",
    },
    ".pdf": {
        "mime_type": "application/pdf",
        "category": "DOCUMENT",
        "image_format": None,
    },
}


ALLOWED_CATEGORIES = {
    "IMAGE",
    "DOCUMENT",
    "CERTIFICATE",
    "IDENTITY",
    "SUPPORTING_DOCUMENT",
    "FINANCIAL_DOCUMENT",
    "OTHER",
}


def detect_file_type(file_header):
    """
    Identify file format using its binary signature.

    Returns:
        MIME type string.

    Raises:
        ValidationError if the format is unsupported.
    """

    if file_header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"

    if file_header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"

    if (
        len(file_header) >= 12
        and file_header[:4] == b"RIFF"
        and file_header[8:12] == b"WEBP"
    ):
        return "image/webp"

    if file_header.startswith(b"%PDF-"):
        return "application/pdf"

    raise ValidationError({
        "file": "Unsupported or unrecognised file content."
    })


def validate_filename(filename):
    """
    Validate the uploaded filename.
    """

    if not filename:
        raise ValidationError({
            "file": "A filename is required."
        })

    # Handle both Windows and Unix path separators.
    filename = filename.replace("\\", "/").split("/")[-1]

    if len(filename) > 255:
        raise ValidationError({
            "file": "Filename cannot exceed 255 characters."
        })

    if filename in {"", ".", ".."}:
        raise ValidationError({
            "file": "Invalid filename."
        })

    if any(ord(character) < 32 for character in filename):
        raise ValidationError({
            "file": "Filename contains invalid control characters."
        })

    extension = os.path.splitext(filename)[1].lower()

    if extension not in ALLOWED_FORMATS:
        raise ValidationError({
            "file": "File extension is not permitted."
        })

    return filename, extension


def validate_category(category, mime_type):
    """
    Ensure the detected file type is compatible with its category.
    """

    if category not in ALLOWED_CATEGORIES:
        raise ValidationError({
            "category": "Invalid file category."
        })

    is_image = mime_type.startswith("image/")
    is_pdf = mime_type == "application/pdf"

    if category == "IMAGE" and not is_image:
        raise ValidationError({
            "category": "IMAGE category only accepts image files."
        })

    if category == "DOCUMENT" and not is_pdf:
        raise ValidationError({
            "category": "DOCUMENT category only accepts PDF files."
        })

    if category in {
        "CERTIFICATE",
        "IDENTITY",
        "SUPPORTING_DOCUMENT",
        "FINANCIAL_DOCUMENT",
        "OTHER",
    }:
        if not (is_image or is_pdf):
            raise ValidationError({
                "category": "Unsupported file format for this category."
            })


def get_maximum_file_size(mime_type):
    """
    Return the maximum permitted file size.
    """

    if mime_type.startswith("image/"):
        return MAX_IMAGE_SIZE

    if mime_type == "application/pdf":
        return MAX_DOCUMENT_SIZE

    return MAX_GENERAL_SIZE


def validate_image_structure(file_content, expected_format):
    """
    Validate image structure using Pillow.

    Performs:
        1. Image identification.
        2. Actual format verification.
        3. Image integrity verification.
        4. Full image decoding.

    Rejects corrupted images and format mismatches.
    """

    try:
        with warnings.catch_warnings():
            warnings.simplefilter(
                "error",
                Image.DecompressionBombWarning,
            )

            with Image.open(BytesIO(file_content)) as image:

                if image.format != expected_format:
                    raise ValidationError({
                        "file": (
                            "Image content does not match "
                            "the declared file format."
                        )
                    })

                image.verify()

            # Reopen after verify because verify() invalidates
            # the image object for subsequent decoding.
            with Image.open(BytesIO(file_content)) as image:

                if image.format != expected_format:
                    raise ValidationError({
                        "file": (
                            "Image content does not match "
                            "the declared file format."
                        )
                    })

                image.load()

    except ValidationError:
        raise

    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:

        raise ValidationError({
            "file": "The uploaded image is corrupted or invalid."
        }) from exc


def validate_pdf_structure(file_content):
    """
    Validate PDF structure using pypdf.

    Rejects:
        - Malformed PDFs.
        - Unreadable PDFs.
        - Encrypted PDFs.
        - PDFs without a valid document structure.
    """

    try:
        reader = PdfReader(
            BytesIO(file_content),
            strict=True,
        )

        if reader.is_encrypted:
            raise ValidationError({
                "file": "Encrypted PDF documents are not permitted."
            })

        # Force parsing of the document page tree.
        pages = reader.pages

        # Accessing the trailer and root verifies that the
        # document has a readable PDF structure.
        if reader.trailer is None or reader.trailer.get("/Root") is None:
            raise ValidationError({
                "file": "The uploaded PDF has an invalid structure."
            })

        if len(pages) < 1:
            raise ValidationError({
                "file": "PDF documents must contain at least one page."
            })

    except ValidationError:
        raise

    except (
        PdfReadError,
        OSError,
        EOFError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    ) as exc:

        raise ValidationError({
            "file": "The uploaded PDF is corrupted or invalid."
        }) from exc


def validate_uploaded_file(uploaded_file, category="OTHER"):
    """
    Validate an uploaded file.

    Checks:
        1. Filename.
        2. Extension.
        3. Actual binary content.
        4. MIME type consistency.
        5. File size.
        6. Category compatibility.
        7. Structural image/PDF validation.
        8. SHA-256 checksum.

    Returns:
        Dictionary containing validated file metadata.
    """

    if uploaded_file is None:
        raise ValidationError({
            "file": "No file was provided."
        })

    original_position = uploaded_file.tell()

    try:
        uploaded_file.seek(0)

        filename, extension = validate_filename(
            uploaded_file.name
        )

        digest = hashlib.sha256()
        file_header = bytearray()
        total_size = 0

        # Read and hash the file in chunks.
        # Retain the content for structural validation.
        file_content = bytearray()

        for chunk in uploaded_file.chunks():

            total_size += len(chunk)

            if len(file_header) < 16:
                remaining = 16 - len(file_header)
                file_header.extend(chunk[:remaining])

            digest.update(chunk)
            file_content.extend(chunk)

        if total_size == 0:
            raise ValidationError({
                "file": "Empty files are not permitted."
            })

        detected_mime_type = detect_file_type(
            bytes(file_header)
        )

        expected_mime_type = ALLOWED_FORMATS[extension][
            "mime_type"
        ]

        if detected_mime_type != expected_mime_type:
            raise ValidationError({
                "file": (
                    "File extension does not match "
                    "the actual file content."
                )
            })

        maximum_size = get_maximum_file_size(
            detected_mime_type
        )

        if total_size > maximum_size:
            raise ValidationError({
                "file": (
                    f"File exceeds the permitted "
                    f"size of {maximum_size // MB} MB."
                )
            })

        validate_category(
            category,
            detected_mime_type,
        )

        # Structural validation.
        if detected_mime_type.startswith("image/"):

            expected_format = ALLOWED_FORMATS[extension][
                "image_format"
            ]

            validate_image_structure(
                bytes(file_content),
                expected_format,
            )

        elif detected_mime_type == "application/pdf":

            validate_pdf_structure(
                bytes(file_content)
            )

        return {
            "original_filename": filename,
            "file_extension": extension.lstrip("."),
            "mime_type": detected_mime_type,
            "file_size": total_size,
            "checksum_sha256": digest.hexdigest(),
        }

    finally:
        uploaded_file.seek(original_position)