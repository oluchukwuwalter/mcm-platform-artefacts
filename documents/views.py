from django.core.exceptions import (
    ObjectDoesNotExist,
    ValidationError as DjangoValidationError,
)
from django.http import FileResponse

from rest_framework import status
from rest_framework.exceptions import (
    NotFound,
    ValidationError as DRFValidationError,
)
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from documents.serializers import (
    FileAssetReadSerializer,
    FileUploadSerializer,
)

from documents.services.file_asset_service import FileAssetService
from documents.services.lifecycle_service import FileLifecycleService
from documents.services.retrieval_service import FileRetrievalService

from organisations.models import Organisation


def translate_django_validation_error(exception):
    """
    Convert Django ValidationError into a DRF ValidationError.
    """

    if hasattr(exception, "message_dict"):
        detail = exception.message_dict
    else:
        detail = exception.messages

    raise DRFValidationError(detail=detail)


class DocumentUploadView(APIView):
    """
    Upload and register a document.

    Requires authentication and appropriate upload permission.
    """

    parser_classes = [
        MultiPartParser,
        FormParser,
    ]

    def post(self, request):

        serializer = FileUploadSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        uploaded_file = serializer.validated_data["file"]

        category = serializer.validated_data["category"]

        organisation_id = serializer.validated_data.get(
            "organisation_id"
        )

        organisation = None

        # Resolve the requested organisation.
        if organisation_id is not None:

            organisation = Organisation.objects.filter(
                id=organisation_id
            ).first()

            if organisation is None:
                raise NotFound("Organisation not found.")

        # Delegate authorisation, validation, storage
        # and database persistence to the service layer.
        try:

            file_asset = FileAssetService().upload_and_register_file(
                uploaded_file=uploaded_file,
                user=request.user,
                organisation=organisation,
                category=category,
            )

        except DjangoValidationError as exception:

            translate_django_validation_error(exception)

        return Response(
            FileAssetReadSerializer(file_asset).data,
            status=status.HTTP_201_CREATED,
        )


class DocumentDetailView(APIView):
    """
    Retrieve document metadata.

    Public access is governed by FileRetrievalService.
    Private access requires the appropriate permission.
    """

    permission_classes = [AllowAny]

    def get(self, request, file_asset_id):

        try:

            file_asset = FileRetrievalService().get_authorised_file(
                file_asset_id=file_asset_id,
                user=request.user,
            )

        except ObjectDoesNotExist:

            raise NotFound(
                "The requested document does not exist."
            )

        return Response(
            FileAssetReadSerializer(file_asset).data,
            status=status.HTTP_200_OK,
        )


class DocumentDownloadView(APIView):
    """
    Securely download a stored document.

    All downloads pass through the retrieval service.
    """

    permission_classes = [AllowAny]

    def get(self, request, file_asset_id):

        try:

            file_asset, file_object = FileRetrievalService().open_file(
                file_asset_id=file_asset_id,
                user=request.user,
            )

        except ObjectDoesNotExist:

            raise NotFound(
                "The requested file could not be found."
            )

        response = FileResponse(
            file_object,
            as_attachment=True,
            filename=file_asset.original_filename,
            content_type=file_asset.mime_type,
        )

        # Prevent browsers from interpreting content
        # as a different MIME type.
        response["X-Content-Type-Options"] = "nosniff"

        # Prevent caching of sensitive documents.
        response["Cache-Control"] = "private, no-store"

        # Prevent framing of document responses.
        response["X-Frame-Options"] = "DENY"

        # Restrict browser behaviour for downloaded content.
        response["Content-Security-Policy"] = "default-src 'none'; sandbox"

        response["Referrer-Policy"] = "no-referrer"

        return response


class DocumentDeleteView(APIView):
    """
    Soft-delete a document.

    Physical storage is preserved.
    """

    def delete(self, request, file_asset_id):

        try:

            file_asset = FileLifecycleService().soft_delete_file(
                file_asset_id=file_asset_id,
                user=request.user,
            )

        except ObjectDoesNotExist:

            raise NotFound(
                "The requested document does not exist."
            )

        return Response(
            {
                "message": "Document successfully deleted.",
                "id": str(file_asset.id),
                "status": file_asset.status,
                "deleted_at": file_asset.deleted_at,
            },
            status=status.HTTP_200_OK,
        )