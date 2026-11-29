from rest_framework import serializers

from documents.models import FileAsset


class FileUploadSerializer(serializers.Serializer):
    """
    Validates document upload requests.
    """

    file = serializers.FileField(
        required=True
    )

    category = serializers.ChoiceField(
        choices=FileAsset.Category.choices,
        default=FileAsset.Category.OTHER,
    )

    organisation_id = serializers.UUIDField(
        required=False,
        allow_null=True,
    )


class FileAssetReadSerializer(serializers.ModelSerializer):
    """
    Exposes safe FileAsset metadata to API consumers.
    """

    organisation_id = serializers.UUIDField(
        read_only=True,
        allow_null=True,
    )

    class Meta:
        model = FileAsset

        fields = [
            "id",
            "organisation_id",
            "original_filename",
            "category",
            "mime_type",
            "file_extension",
            "file_size",
            "visibility",
            "status",
            "created_at",
            "updated_at",
        ]

        read_only_fields = fields