from django.urls import path

from documents.views import (
    DocumentUploadView,
    DocumentDetailView,
    DocumentDownloadView,
    DocumentDeleteView,
)


urlpatterns = [
    path(
        "upload/",
        DocumentUploadView.as_view(),
        name="document-upload",
    ),

    path(
        "<uuid:file_asset_id>/",
        DocumentDetailView.as_view(),
        name="document-detail",
    ),

    path(
        "<uuid:file_asset_id>/download/",
        DocumentDownloadView.as_view(),
        name="document-download",
    ),

    path(
        "<uuid:file_asset_id>/delete/",
        DocumentDeleteView.as_view(),
        name="document-delete",
    ),
]