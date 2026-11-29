import tempfile
from io import BytesIO
from PIL import Image
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import TestCase, override_settings

from access_control.models import (
    OrganisationMembershipRole,
    Permission,
    PlatformUserRole,
    Role,
    RolePermission,
)

from documents.models import FileAsset
from documents.services.file_asset_service import FileAssetService

from organisations.models import (
    Organisation,
    OrganisationMembership,
)


User = get_user_model()

def create_test_image():
    buffer = BytesIO()

    image = Image.new(
        "RGB",
        (100, 100),
        color="blue",
    )

    image.save(buffer, format="JPEG")

    return buffer.getvalue()

class FileAssetServiceTests(TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.settings_override = override_settings(
            MEDIA_ROOT=self.temp_directory.name
        )
        self.settings_override.enable()

        self.service = FileAssetService()

        self.user = User.objects.create_user(
            email="admin@example.com",
            password="TestPassword123!",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Association One Ltd",
            display_name="Association One",
            slug="association-one",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            status=Organisation.Status.ACTIVE,
            default_currency="GBP",
        )

        self.membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        self.upload_permission = Permission.objects.create(
            code="documents.upload",
            name="Upload documents",
        )

        self.organisation_role = Role.objects.create(
            organisation=self.organisation,
            code="DOCUMENT_ADMIN",
            name="Document Administrator",
            scope=Role.Scope.ORGANISATION,
        )

        RolePermission.objects.create(
            role=self.organisation_role,
            permission=self.upload_permission,
        )

        OrganisationMembershipRole.objects.create(
            organisation_membership=self.membership,
            role=self.organisation_role,
        )

    def tearDown(self):
        self.settings_override.disable()
        self.temp_directory.cleanup()

    def make_upload(self):
        return SimpleUploadedFile(
            "identity.jpg",
            create_test_image(),
            content_type="image/jpeg",
        )

    def test_authorised_upload_creates_file_asset(self):
        file_asset = self.service.upload_and_register_file(
            uploaded_file=self.make_upload(),
            user=self.user,
            organisation=self.organisation,
            category="IDENTITY",
        )

        self.assertIsInstance(file_asset, FileAsset)
        self.assertEqual(file_asset.organisation, self.organisation)
        self.assertEqual(file_asset.uploaded_by, self.user)
        self.assertEqual(file_asset.category, "IDENTITY")
        self.assertEqual(file_asset.status, "ACTIVE")
        self.assertEqual(file_asset.visibility, "PRIVATE")

        self.assertTrue(
            self.service.upload_service.storage_service.file_exists(
                file_asset.storage_key
            )
        )

    def test_unauthorised_user_is_denied(self):
        outsider = User.objects.create_user(
            email="outsider@example.com",
            password="TestPassword123!",
        )

        with self.assertRaises(PermissionDenied):
            self.service.upload_and_register_file(
                uploaded_file=self.make_upload(),
                user=outsider,
                organisation=self.organisation,
                category="IDENTITY",
            )

        self.assertEqual(FileAsset.objects.count(), 0)

    def test_cross_organisation_upload_is_denied(self):
        other_organisation = Organisation.objects.create(
            legal_name="Association Two Ltd",
            display_name="Association Two",
            slug="association-two",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            status=Organisation.Status.ACTIVE,
            default_currency="GBP",
        )

        with self.assertRaises(PermissionDenied):
            self.service.upload_and_register_file(
                uploaded_file=self.make_upload(),
                user=self.user,
                organisation=other_organisation,
                category="IDENTITY",
            )

        self.assertEqual(FileAsset.objects.count(), 0)

    def test_database_failure_triggers_storage_cleanup(self):
        storage_service = self.service.upload_service.storage_service

        with patch.object(
            storage_service,
            "delete_physical_file",
            wraps=storage_service.delete_physical_file,
        ) as delete_mock:

            with patch.object(
                FileAsset,
                "save",
                side_effect=IntegrityError("Simulated database failure"),
            ):
                with self.assertRaises(IntegrityError):
                    self.service.upload_and_register_file(
                        uploaded_file=self.make_upload(),
                        user=self.user,
                        organisation=self.organisation,
                        category="IDENTITY",
                    )

        # Confirm that the cleanup operation was invoked.
        delete_mock.assert_called_once()

        # Retrieve the storage key passed to the cleanup operation.
        storage_key = delete_mock.call_args.args[0]

        # Confirm that the physical file no longer exists.
        self.assertFalse(
            storage_service.file_exists(storage_key)
        )

        # Confirm that no FileAsset database record was created.
        self.assertEqual(FileAsset.objects.count(), 0)

    def test_platform_upload(self):
        platform_role = Role.objects.create(
            organisation=None,
            code="PLATFORM_DOCUMENT_ADMIN",
            name="Platform Document Administrator",
            scope=Role.Scope.PLATFORM,
        )

        RolePermission.objects.create(
            role=platform_role,
            permission=self.upload_permission,
        )

        PlatformUserRole.objects.create(
            user=self.user,
            role=platform_role,
        )

        file_asset = self.service.upload_and_register_file(
            uploaded_file=self.make_upload(),
            user=self.user,
            organisation=None,
            category="IDENTITY",
        )

        self.assertIsNone(file_asset.organisation)
        self.assertEqual(file_asset.uploaded_by, self.user)

        self.assertTrue(
            file_asset.storage_key.startswith("platform/identity/")
        )