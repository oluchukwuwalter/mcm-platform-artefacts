import uuid

from django.utils import timezone


ALLOWED_CATEGORIES = {
    "IMAGE",
    "DOCUMENT",
    "CERTIFICATE",
    "IDENTITY",
    "SUPPORTING_DOCUMENT",
    "FINANCIAL_DOCUMENT",
    "OTHER",
}

ALLOWED_EXTENSIONS = {
    "jpg",
    "jpeg",
    "png",
    "webp",
    "pdf",
}


def generate_storage_key(
    organisation_id,
    category,
    file_extension,
    *,
    now=None,
):
    """
    Generate a unique storage key for an uploaded file.

    Organisation files:
        organisations/{organisation_id}/{category}/{year}/{month}/{uuid}.{ext}

    Platform files:
        platform/{category}/{year}/{month}/{uuid}.{ext}
    """

    if category not in ALLOWED_CATEGORIES:
        raise ValueError("Invalid file category.")

    extension = str(file_extension).lower().lstrip(".")

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported file extension.")

    timestamp = now or timezone.now()

    year = timestamp.strftime("%Y")
    month = timestamp.strftime("%m")

    unique_filename = f"{uuid.uuid4()}.{extension}"

    category_path = category.lower()

    if organisation_id is None:
        base_path = "platform"
    else:
        try:
            organisation_uuid = uuid.UUID(str(organisation_id))
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Invalid organisation ID.")

        base_path = f"organisations/{organisation_uuid}"

    return (
        f"{base_path}/"
        f"{category_path}/"
        f"{year}/"
        f"{month}/"
        f"{unique_filename}"
    )