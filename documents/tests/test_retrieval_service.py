import hashlib
import tempfile

from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from access_control.models import (
    OrganisationMembershipRole,
    Permission,
    PlatformUserRole,
    Role,
    RolePermission,
)

from documents.models import FileAsset
from documents.services.retrieval_service import FileRetrievalService
from documents.services.storage_service import StorageService

from organisations.models import (
    Organisation,
    OrganisationMembership,
)


User = get_user_model()


class FileRetrievalServiceTests(TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.settings_override = override_settings(
            MEDIA_ROOT=self.temp_directory.name
        )
        self.settings_override.enable()

        self.storage_service = StorageService()

        self.service = FileRetrievalService(
            storage_service=self.storage_service
        )

        # Create the primary organisation.
        self.organisation = Organisation.objects.create(
            legal_name="Association One Ltd",
            display_name="Association One",
            slug="association-one",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            status=Organisation.Status.ACTIVE,
            default_currency="GBP",
        )

        # Create the authorised organisation user.
        self.user = User.objects.create_user(
            email="admin@example.com",
            password="TestPassword123!",
        )

        self.membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        # Create the document viewing permission.
        self.view_permission = Permission.objects.create(
            code="documents.view",
            name="View documents",
        )

        # Create an organisation-level document role.
        self.organisation_role = Role.objects.create(
            organisation=self.organisation,
            code="DOCUMENT_VIEWER",
            name="Document Viewer",
            scope=Role.Scope.ORGANISATION,
        )

        RolePermission.objects.create(
            role=self.organisation_role,
            permission=self.view_permission,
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
            b"\xff\xd8\xff\xe0test-image-content",
            content_type="image/jpeg",
        )

    def create_file_asset(
        self,
        *,
        organisation=None,
        category=FileAsset.Category.IDENTITY,
        visibility=FileAsset.Visibility.PRIVATE,
        status=FileAsset.Status.ACTIVE,
        save_physical_file=True,
    ):
        """
        Create a FileAsset and optionally store its physical file.
        """

        uploaded_file = self.make_upload()

        file_content = uploaded_file.read()

        uploaded_file.seek(0)

        storage_key = self.storage_service.save_file(
            uploaded_file=uploaded_file,
            organisation_id=(
                organisation.pk if organisation else None
            ),
            category=category,
            file_extension="jpg",
        )

        if not save_physical_file:
            self.storage_service.delete_physical_file(
                storage_key
            )

        file_asset = FileAsset(
            organisation=organisation,
            uploaded_by=self.user,
            original_filename="identity.jpg",
            stored_filename=storage_key.rsplit("/", 1)[-1],
            storage_key=storage_key,
            storage_backend=FileAsset.StorageBackend.LOCAL,
            category=category,
            mime_type="image/jpeg",
            file_extension="jpg",
            file_size=len(file_content),
            checksum_sha256=hashlib.sha256(
                file_content
            ).hexdigest(),
            visibility=visibility,
            status=status,
            deleted_at=(
                timezone.now()
                if status == FileAsset.Status.DELETED
                else None
            ),
        )

        file_asset.full_clean()
        file_asset.save()

        return file_asset

    # ---------------------------------------------------------
    # TEST 1: Public file access without authentication
    # ---------------------------------------------------------

    def test_public_file_can_be_accessed_without_authentication(self):
        file_asset = self.create_file_asset(
            organisation=self.organisation,
            category=FileAsset.Category.CERTIFICATE,
            visibility=FileAsset.Visibility.PUBLIC,
        )

        retrieved_file = self.service.get_authorised_file(
            file_asset_id=file_asset.id,
            user=None,
        )

        self.assertEqual(
            retrieved_file.id,
            file_asset.id,
        )

    # ---------------------------------------------------------
    # TEST 2: Authorised organisation user accesses private file
    # ---------------------------------------------------------

    def test_authorised_organisation_user_can_access_private_file(self):
        file_asset = self.create_file_asset(
            organisation=self.organisation,
            category=FileAsset.Category.IDENTITY,
            visibility=FileAsset.Visibility.PRIVATE,
        )

        retrieved_file = self.service.get_authorised_file(
            file_asset_id=file_asset.id,
            user=self.user,
        )

        self.assertEqual(
            retrieved_file.id,
            file_asset.id,
        )

    # ---------------------------------------------------------
    # TEST 3: Unauthorised user cannot access private file
    # ---------------------------------------------------------

    def test_unauthorised_user_cannot_access_private_file(self):
        file_asset = self.create_file_asset(
            organisation=self.organisation,
            visibility=FileAsset.Visibility.PRIVATE,
        )

        outsider = User.objects.create_user(
            email="outsider@example.com",
            password="TestPassword123!",
        )

        with self.assertRaises(PermissionDenied):
            self.service.get_authorised_file(
                file_asset_id=file_asset.id,
                user=outsider,
            )

    # ---------------------------------------------------------
    # TEST 4: Cross-organisation access is denied
    # ---------------------------------------------------------

    def test_cross_organisation_access_is_denied(self):
        file_asset = self.create_file_asset(
            organisation=self.organisation,
            visibility=FileAsset.Visibility.PRIVATE,
        )

        other_organisation = Organisation.objects.create(
            legal_name="Association Two Ltd",
            display_name="Association Two",
            slug="association-two",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            status=Organisation.Status.ACTIVE,
            default_currency="GBP",
        )

        other_user = User.objects.create_user(
            email="other@example.com",
            password="TestPassword123!",
        )

        other_membership = OrganisationMembership.objects.create(
            organisation=other_organisation,
            user=other_user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        other_role = Role.objects.create(
            organisation=other_organisation,
            code="DOCUMENT_VIEWER",
            name="Document Viewer",
            scope=Role.Scope.ORGANISATION,
        )

        RolePermission.objects.create(
            role=other_role,
            permission=self.view_permission,
        )

        OrganisationMembershipRole.objects.create(
            organisation_membership=other_membership,
            role=other_role,
        )

        with self.assertRaises(PermissionDenied):
            self.service.get_authorised_file(
                file_asset_id=file_asset.id,
                user=other_user,
            )

    # ---------------------------------------------------------
    # TEST 5: Platform user accesses platform-level private file
    # ---------------------------------------------------------

    def test_platform_user_can_access_platform_private_file(self):
        platform_role = Role.objects.create(
            organisation=None,
            code="PLATFORM_DOCUMENT_VIEWER",
            name="Platform Document Viewer",
            scope=Role.Scope.PLATFORM,
        )

        RolePermission.objects.create(
            role=platform_role,
            permission=self.view_permission,
        )

        PlatformUserRole.objects.create(
            user=self.user,
            role=platform_role,
        )

        file_asset = self.create_file_asset(
            organisation=None,
            visibility=FileAsset.Visibility.PRIVATE,
        )

        retrieved_file = self.service.get_authorised_file(
            file_asset_id=file_asset.id,
            user=self.user,
        )

        self.assertEqual(
            retrieved_file.id,
            file_asset.id,
        )

    # ---------------------------------------------------------
    # TEST 6: Quarantined files cannot be retrieved
    # ---------------------------------------------------------

    def test_quarantined_file_cannot_be_retrieved(self):
        file_asset = self.create_file_asset(
            organisation=self.organisation,
            category=FileAsset.Category.CERTIFICATE,
            visibility=FileAsset.Visibility.PUBLIC,
            status=FileAsset.Status.QUARANTINED,
        )

        with self.assertRaises(PermissionDenied):
            self.service.get_authorised_file(
                file_asset_id=file_asset.id,
                user=None,
            )

    # ---------------------------------------------------------
    # TEST 7: Deleted files cannot be retrieved
    # ---------------------------------------------------------

    def test_deleted_file_cannot_be_retrieved(self):
        file_asset = self.create_file_asset(
            organisation=self.organisation,
            category=FileAsset.Category.CERTIFICATE,
            visibility=FileAsset.Visibility.PUBLIC,
            status=FileAsset.Status.DELETED,
        )

        with self.assertRaises(PermissionDenied):
            self.service.get_authorised_file(
                file_asset_id=file_asset.id,
                user=None,
            )

    # ---------------------------------------------------------
    # TEST 8: Missing physical file returns controlled error
    # ---------------------------------------------------------

    def test_missing_physical_file_returns_controlled_error(self):
        file_asset = self.create_file_asset(
            organisation=self.organisation,
            category=FileAsset.Category.CERTIFICATE,
            visibility=FileAsset.Visibility.PUBLIC,
            save_physical_file=False,
        )

        with self.assertRaises(ObjectDoesNotExist):
            self.service.open_file(
                file_asset_id=file_asset.id,
                user=None,
            )