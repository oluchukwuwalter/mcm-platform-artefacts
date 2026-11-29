import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase
from io import BytesIO
from PIL import Image

from rest_framework_simplejwt.tokens import RefreshToken

from access_control.models import (
    OrganisationMembershipRole,
    PlatformUserRole,
    Permission,
    Role,
    RolePermission,
)

from documents.models import FileAsset
from organisations.models import (
    Organisation,
    OrganisationMembership,
)


User = get_user_model()


class DocumentAPITests(APITestCase):

    def setUp(self):

        # Temporary storage for uploaded files.
        self.temp_media = tempfile.TemporaryDirectory()

        self.settings_override = override_settings(
            MEDIA_ROOT=self.temp_media.name
        )

        self.settings_override.enable()

        self.addCleanup(self.settings_override.disable)
        self.addCleanup(self.temp_media.cleanup)

        # Create organisation one.
        self.organisation = Organisation.objects.create(
            legal_name="Association One Ltd",
            display_name="Association One",
            slug="association-one",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            status=Organisation.Status.ACTIVE,
            default_currency="GBP",
        )

        # Create organisation two.
        self.other_organisation = Organisation.objects.create(
            legal_name="Association Two Ltd",
            display_name="Association Two",
            slug="association-two",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            status=Organisation.Status.ACTIVE,
            default_currency="GBP",
        )

        # Create organisation administrator.
        self.user = User.objects.create_user(
            email="admin@example.com",
            password="TestPassword123!",
        )

        # Create user belonging to another organisation.
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="TestPassword123!",
        )

        # Create organisation memberships.
        self.membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        self.other_membership = OrganisationMembership.objects.create(
            organisation=self.other_organisation,
            user=self.other_user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        # Create API permissions.
        self.upload_permission = Permission.objects.create(
            code="documents.upload",
            name="Upload documents",
        )

        self.view_permission = Permission.objects.create(
            code="documents.view",
            name="View documents",
        )

        self.delete_permission = Permission.objects.create(
            code="documents.delete",
            name="Delete documents",
        )

        # Give organisation administrator upload and view permissions.
        self.grant_organisation_permissions(
            user=self.user,
            organisation=self.organisation,
            membership=self.membership,
            permissions=[
                self.upload_permission,
                self.view_permission,
                self.delete_permission,
            ],
        )

        # Create another organisation's document administrator.
        self.grant_organisation_permissions(
            user=self.other_user,
            organisation=self.other_organisation,
            membership=self.other_membership,
            permissions=[
                self.upload_permission,
                self.view_permission,
            ],
        )

        # Create JWT authentication tokens.
        self.authenticate(self.user)

    def grant_organisation_permissions(
        self,
        *,
        user,
        organisation,
        membership,
        permissions,
    ):

        role = Role.objects.create(
            organisation=organisation,
            code="DOCUMENT_ADMIN",
            name="Document Administrator",
            scope=Role.Scope.ORGANISATION,
            is_active=True,
        )

        for permission in permissions:
            RolePermission.objects.create(
                role=role,
                permission=permission,
            )

        OrganisationMembershipRole.objects.create(
            organisation_membership=membership,
            role=role,
        )

    def authenticate(self, user):

        refresh = RefreshToken.for_user(user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}"
        )

    def make_test_file(self):

        buffer = BytesIO()

        image = Image.new(
            "RGB",
            (100, 100),
            color="blue",
        )

        image.save(buffer, format="PNG")

        return SimpleUploadedFile(
            "test-image.png",
            buffer.getvalue(),
            content_type="image/png",
        )

    def upload_url(self):

        return reverse("document-upload")

    def detail_url(self, file_asset):

        return reverse(
            "document-detail",
            kwargs={"file_asset_id": file_asset.id},
        )

    def download_url(self, file_asset):

        return reverse(
            "document-download",
            kwargs={"file_asset_id": file_asset.id},
        )

    def delete_url(self, file_asset):

        return reverse(
            "document-delete",
            kwargs={"file_asset_id": file_asset.id},
        )

    def create_file_asset(
        self,
        *,
        category=FileAsset.Category.IMAGE,
        visibility=FileAsset.Visibility.PRIVATE,
        organisation=None,
    ):

        return FileAsset.objects.create(
            organisation=organisation or self.organisation,
            uploaded_by=self.user,
            original_filename="test-image.png",
            stored_filename="test-image.png",
            storage_key="test/test-image.png",
            storage_backend=FileAsset.StorageBackend.LOCAL,
            category=category,
            mime_type="image/png",
            file_extension=".png",
            file_size=40,
            checksum_sha256="a" * 64,
            visibility=visibility,
            status=FileAsset.Status.ACTIVE,
        )

    # --------------------------------------------------
    # 1. Organisation upload
    # --------------------------------------------------

    def test_organisation_user_can_upload_file(self):

        response = self.client.post(
            self.upload_url(),
            {
                "file": self.make_test_file(),
                "category": FileAsset.Category.IMAGE,
                "organisation_id": str(self.organisation.id),
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertEqual(
            response.data["organisation_id"],
            str(self.organisation.id),
        )

        self.assertEqual(
            response.data["category"],
            FileAsset.Category.IMAGE,
        )

        self.assertTrue(
            FileAsset.objects.filter(
                id=response.data["id"]
            ).exists()
        )

    # --------------------------------------------------
    # 2. Upload without permission
    # --------------------------------------------------

    def test_user_without_upload_permission_is_denied(self):

        unauthorised_user = User.objects.create_user(
            email="unauthorised@example.com",
            password="TestPassword123!",
        )

        self.authenticate(unauthorised_user)

        response = self.client.post(
            self.upload_url(),
            {
                "file": self.make_test_file(),
                "category": FileAsset.Category.IMAGE,
                "organisation_id": str(self.organisation.id),
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertEqual(
            FileAsset.objects.count(),
            0,
        )

    # --------------------------------------------------
    # 3. Platform upload
    # --------------------------------------------------

    def test_platform_user_can_upload_platform_file(self):

        platform_role = Role.objects.create(
            organisation=None,
            code="PLATFORM_DOCUMENT_ADMIN",
            name="Platform Document Administrator",
            scope=Role.Scope.PLATFORM,
            is_active=True,
        )

        RolePermission.objects.create(
            role=platform_role,
            permission=self.upload_permission,
        )

        PlatformUserRole.objects.create(
            user=self.user,
            role=platform_role,
        )

        response = self.client.post(
            self.upload_url(),
            {
                "file": self.make_test_file(),
                "category": FileAsset.Category.IMAGE,
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertIsNone(
            response.data["organisation_id"]
        )

        # --------------------------------------------------
    # 4. Public certificate metadata
    # --------------------------------------------------

    def test_anonymous_user_can_retrieve_public_certificate(self):

        file_asset = self.create_file_asset(
            category=FileAsset.Category.CERTIFICATE,
            visibility=FileAsset.Visibility.PUBLIC,
        )

        self.client.credentials()

        response = self.client.get(
            self.detail_url(file_asset)
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    # --------------------------------------------------
    # 5. Public identity document restriction
    # --------------------------------------------------

    def test_anonymous_user_cannot_retrieve_public_identity_document(self):

        file_asset = self.create_file_asset(
            category=FileAsset.Category.IDENTITY,
            visibility=FileAsset.Visibility.PUBLIC,
        )

        self.client.credentials()

        response = self.client.get(
            self.detail_url(file_asset)
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------
    # 6. Authenticated public identity document restriction
    # --------------------------------------------------

    def test_authenticated_user_cannot_retrieve_public_identity_document(self):

        file_asset = self.create_file_asset(
            category=FileAsset.Category.IDENTITY,
            visibility=FileAsset.Visibility.PUBLIC,
        )

        response = self.client.get(
            self.detail_url(file_asset)
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------
    # 6. Private file access
    # --------------------------------------------------

    def test_authorised_organisation_user_can_retrieve_private_file(self):

        file_asset = self.create_file_asset()

        response = self.client.get(
            self.detail_url(file_asset)
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["id"],
            str(file_asset.id),
        )

    # --------------------------------------------------
    # 7. Cross-organisation access
    # --------------------------------------------------

    def test_other_organisation_user_cannot_retrieve_private_file(self):

        file_asset = self.create_file_asset()

        self.authenticate(self.other_user)

        response = self.client.get(
            self.detail_url(file_asset)
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------
    # 8. File download
    # --------------------------------------------------

    def test_authorised_user_can_download_file(self):

        response = self.client.post(
            self.upload_url(),
            {
                "file": self.make_test_file(),
                "category": FileAsset.Category.IMAGE,
                "organisation_id": str(self.organisation.id),
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        file_asset = FileAsset.objects.get(
            id=response.data["id"]
        )

        response = self.client.get(
            self.download_url(file_asset)
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response["X-Content-Type-Options"],
            "nosniff",
        )

        self.assertEqual(
            response["Cache-Control"],
            "private, no-store",
        )

        downloaded_content = b"".join(
            response.streaming_content
        )

        self.assertIn(
            b"\x89PNG",
            downloaded_content,
        )

    # --------------------------------------------------
    # 9. Soft deletion
    # --------------------------------------------------

    def test_authorised_user_can_soft_delete_file(self):

        file_asset = self.create_file_asset()

        response = self.client.delete(
            self.delete_url(file_asset)
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        file_asset.refresh_from_db()

        self.assertEqual(
            file_asset.status,
            FileAsset.Status.DELETED,
        )

        self.assertIsNotNone(
            file_asset.deleted_at
        )

    # --------------------------------------------------
    # 10. Deletion without permission
    # --------------------------------------------------

    def test_user_without_delete_permission_is_denied(self):

        file_asset = self.create_file_asset()

        self.authenticate(self.other_user)

        response = self.client.delete(
            self.delete_url(file_asset)
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------
    # 11. Missing document
    # --------------------------------------------------

    def test_missing_document_returns_404(self):

        missing_id = (
            "00000000-0000-0000-0000-000000000001"
        )

        self.client.credentials()

        response = self.client.get(
            f"/api/v1/documents/{missing_id}/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    # --------------------------------------------------
    # 12. Invalid upload
    # --------------------------------------------------

    def test_invalid_upload_returns_400(self):

        response = self.client.post(
            self.upload_url(),
            {
                "file": SimpleUploadedFile(
                    "invalid.exe",
                    b"invalid file content",
                    content_type="application/octet-stream",
                ),
                "category": FileAsset.Category.IMAGE,
                "organisation_id": str(self.organisation.id),
            },
            format="multipart",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )