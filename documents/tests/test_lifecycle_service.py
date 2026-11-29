import hashlib
import tempfile
from decimal import Decimal

from django.utils import timezone

from platform_billing.models import PlatformPayment

from io import BytesIO
from PIL import Image

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from access_control.models import (
    OrganisationMembershipRole,
    Permission,
    PlatformUserRole,
    Role,
    RolePermission,
)

from documents.models import FileAsset
from documents.services.lifecycle_service import FileLifecycleService
from documents.services.storage_service import StorageService

from organisations.models import (
    Organisation,
    OrganisationMembership,
    OrganisationBranding,
)


User = get_user_model()


class FileLifecycleServiceTests(TestCase):

    def setUp(self):

        self.temp_directory = tempfile.TemporaryDirectory()

        self.settings_override = override_settings(
            MEDIA_ROOT=self.temp_directory.name
        )

        self.settings_override.enable()

        self.storage_service = StorageService()
        self.service = FileLifecycleService()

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

        self.delete_permission = Permission.objects.create(
            code="documents.delete",
            name="Delete documents",
        )

        self.organisation_role = Role.objects.create(
            organisation=self.organisation,
            code="DOCUMENT_ADMIN",
            name="Document Administrator",
            scope=Role.Scope.ORGANISATION,
        )

        RolePermission.objects.create(
            role=self.organisation_role,
            permission=self.delete_permission,
        )

        OrganisationMembershipRole.objects.create(
            organisation_membership=self.membership,
            role=self.organisation_role,
        )

    def tearDown(self):

        self.settings_override.disable()
        self.temp_directory.cleanup()

    # ---------------------------------------------------------
    # FILE ASSET FIXTURES
    # ---------------------------------------------------------

    def create_file_asset(self, organisation=None):
        """
        Create a standard private identity FileAsset.

        This fixture is used by the existing document lifecycle tests.
        """

        uploaded_file = SimpleUploadedFile(
            "identity.jpg",
            b"\xff\xd8\xff\xe0test-image-content",
            content_type="image/jpeg",
        )

        content = uploaded_file.read()
        uploaded_file.seek(0)

        storage_key = self.storage_service.save_file(
            uploaded_file=uploaded_file,
            organisation_id=(
                organisation.pk if organisation else None
            ),
            category="IDENTITY",
            file_extension="jpg",
        )

        file_asset = FileAsset(
            organisation=organisation,
            uploaded_by=self.user,
            original_filename="identity.jpg",
            stored_filename=storage_key.rsplit("/", 1)[-1],
            storage_key=storage_key,
            storage_backend=FileAsset.StorageBackend.LOCAL,
            category=FileAsset.Category.IDENTITY,
            mime_type="image/jpeg",
            file_extension="jpg",
            file_size=len(content),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            visibility=FileAsset.Visibility.PRIVATE,
            status=FileAsset.Status.ACTIVE,
        )

        file_asset.full_clean()
        file_asset.save()

        return file_asset


    def create_payment_evidence_asset(self):
        """Create private financial evidence for payment tests."""

        uploaded_file = SimpleUploadedFile(
            "payment-evidence.jpg",
            b"\xff\xd8\xff\xe0test-payment-evidence",
            content_type="image/jpeg",
        )

        content = uploaded_file.read()
        uploaded_file.seek(0)

        storage_key = self.storage_service.save_file(
            uploaded_file=uploaded_file,
            organisation_id=self.organisation.pk,
            category=FileAsset.Category.FINANCIAL_DOCUMENT,
            file_extension="jpg",
        )

        file_asset = FileAsset(
            organisation=self.organisation,
            uploaded_by=self.user,
            original_filename="payment-evidence.jpg",
            stored_filename=storage_key.rsplit("/", 1)[-1],
            storage_key=storage_key,
            storage_backend=FileAsset.StorageBackend.LOCAL,
            category=FileAsset.Category.FINANCIAL_DOCUMENT,
            mime_type="image/jpeg",
            file_extension="jpg",
            file_size=len(content),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            visibility=FileAsset.Visibility.PRIVATE,
            status=FileAsset.Status.ACTIVE,
        )

        file_asset.full_clean()
        file_asset.save()

        return file_asset

    def create_linked_payment(self, evidence_file, target_status):
        """Create a payment linked to financial evidence."""

        payment = PlatformPayment(
            organisation=self.organisation,
            payment_reference=f"PAY-EVIDENCE-{target_status}",
            method=PlatformPayment.Method.BANK_TRANSFER,
            status=PlatformPayment.Status.PENDING_VERIFICATION,
            amount=Decimal("100.00"),
            currency=self.organisation.default_currency,
            paid_at=timezone.now(),
            evidence_file=evidence_file,
            submitted_by=self.user,
        )
        payment.save()

        if target_status == PlatformPayment.Status.PENDING_VERIFICATION:
            return payment

        reviewer = User.objects.create_user(
            email=f"payment-reviewer-{target_status.lower()}@example.com",
            password="TestPassword123!",
        )

        payment.verified_by = reviewer
        payment.verified_at = timezone.now()

        if target_status == PlatformPayment.Status.REJECTED:
            payment.status = PlatformPayment.Status.REJECTED
            payment.verification_note = "Test rejection reason."
            payment.save()
            return payment

        if target_status == PlatformPayment.Status.REVERSED:
            payment.status = PlatformPayment.Status.VERIFIED
            payment.save()

            payment.status = PlatformPayment.Status.REVERSED
            payment.save()
            return payment

        raise ValueError(f"Unsupported test payment status: {target_status}")

    def create_branding_image_asset(self):
        """
        Create a genuine PNG image for organisation branding tests.

        The resulting FileAsset is organisation-owned, active,
        categorised as IMAGE and publicly visible.
        """

        image_buffer = BytesIO()

        image = Image.new(
            "RGB",
            (64, 64),
            color="white",
        )

        image.save(
            image_buffer,
            format="PNG",
        )

        image_content = image_buffer.getvalue()

        uploaded_file = SimpleUploadedFile(
            "branding.png",
            image_content,
            content_type="image/png",
        )

        storage_key = self.storage_service.save_file(
            uploaded_file=uploaded_file,
            organisation_id=self.organisation.pk,
            category="IMAGE",
            file_extension="png",
        )

        file_asset = FileAsset(
            organisation=self.organisation,
            uploaded_by=self.user,
            original_filename="branding.png",
            stored_filename=storage_key.rsplit("/", 1)[-1],
            storage_key=storage_key,
            storage_backend=FileAsset.StorageBackend.LOCAL,
            category=FileAsset.Category.IMAGE,
            mime_type="image/png",
            file_extension="png",
            file_size=len(image_content),
            checksum_sha256=hashlib.sha256(
                image_content
            ).hexdigest(),
            visibility=FileAsset.Visibility.PUBLIC,
            status=FileAsset.Status.ACTIVE,
        )

        file_asset.full_clean()
        file_asset.save()

        return file_asset

    # ---------------------------------------------------------
    # EXISTING DOCUMENT LIFECYCLE TESTS
    # ---------------------------------------------------------

    def test_authorised_user_can_soft_delete_file(self):

        file_asset = self.create_file_asset(
            self.organisation
        )

        deleted_file = self.service.soft_delete_file(
            file_asset_id=file_asset.id,
            user=self.user,
        )

        self.assertEqual(
            deleted_file.status,
            FileAsset.Status.DELETED,
        )

        self.assertIsNotNone(
            deleted_file.deleted_at
        )

        self.assertTrue(
            FileAsset.objects.filter(
                id=file_asset.id,
                status=FileAsset.Status.DELETED,
            ).exists()
        )

    def test_unauthorised_user_cannot_delete_file(self):

        file_asset = self.create_file_asset(
            self.organisation
        )

        outsider = User.objects.create_user(
            email="outsider@example.com",
            password="TestPassword123!",
        )

        with self.assertRaises(PermissionDenied):

            self.service.soft_delete_file(
                file_asset_id=file_asset.id,
                user=outsider,
            )

        file_asset.refresh_from_db()

        self.assertEqual(
            file_asset.status,
            FileAsset.Status.ACTIVE,
        )

    def test_cross_organisation_deletion_is_denied(self):

        file_asset = self.create_file_asset(
            self.organisation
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
            code="DOCUMENT_ADMIN",
            name="Document Administrator",
            scope=Role.Scope.ORGANISATION,
        )

        RolePermission.objects.create(
            role=other_role,
            permission=self.delete_permission,
        )

        OrganisationMembershipRole.objects.create(
            organisation_membership=other_membership,
            role=other_role,
        )

        with self.assertRaises(PermissionDenied):

            self.service.soft_delete_file(
                file_asset_id=file_asset.id,
                user=other_user,
            )

        file_asset.refresh_from_db()

        self.assertEqual(
            file_asset.status,
            FileAsset.Status.ACTIVE,
        )

    def test_platform_user_can_delete_platform_file(self):

        platform_role = Role.objects.create(
            organisation=None,
            code="PLATFORM_DOCUMENT_ADMIN",
            name="Platform Document Administrator",
            scope=Role.Scope.PLATFORM,
        )

        RolePermission.objects.create(
            role=platform_role,
            permission=self.delete_permission,
        )

        PlatformUserRole.objects.create(
            user=self.user,
            role=platform_role,
        )

        file_asset = self.create_file_asset(
            organisation=None
        )

        deleted_file = self.service.soft_delete_file(
            file_asset_id=file_asset.id,
            user=self.user,
        )

        self.assertIsNone(
            deleted_file.organisation
        )

        self.assertEqual(
            deleted_file.status,
            FileAsset.Status.DELETED,
        )

    def test_already_deleted_file_cannot_be_deleted_again(self):

        file_asset = self.create_file_asset(
            self.organisation
        )

        self.service.soft_delete_file(
            file_asset_id=file_asset.id,
            user=self.user,
        )

        with self.assertRaises(PermissionDenied):

            self.service.soft_delete_file(
                file_asset_id=file_asset.id,
                user=self.user,
            )

    def test_soft_deletion_preserves_physical_file(self):

        file_asset = self.create_file_asset(
            self.organisation
        )

        storage_key = file_asset.storage_key

        self.assertTrue(
            self.storage_service.file_exists(storage_key)
        )

        self.service.soft_delete_file(
            file_asset_id=file_asset.id,
            user=self.user,
        )

        self.assertTrue(
            self.storage_service.file_exists(storage_key)
        )

    # ---------------------------------------------------------
    # ORGANISATION BRANDING LIFECYCLE TESTS
    # ---------------------------------------------------------

    def test_assigned_logo_cannot_be_soft_deleted(self):

        file_asset = self.create_branding_image_asset()

        branding = OrganisationBranding(
            organisation=self.organisation,
            logo=file_asset,
        )

        branding.full_clean()
        branding.save()

        with self.assertRaises(PermissionDenied):

            self.service.soft_delete_file(
                file_asset_id=file_asset.id,
                user=self.user,
            )

        file_asset.refresh_from_db()

        self.assertEqual(
            file_asset.status,
            FileAsset.Status.ACTIVE,
        )

    def test_assigned_favicon_cannot_be_soft_deleted(self):

        file_asset = self.create_branding_image_asset()

        branding = OrganisationBranding(
            organisation=self.organisation,
            favicon=file_asset,
        )

        branding.full_clean()
        branding.save()

        with self.assertRaises(PermissionDenied):

            self.service.soft_delete_file(
                file_asset_id=file_asset.id,
                user=self.user,
            )

        file_asset.refresh_from_db()

        self.assertEqual(
            file_asset.status,
            FileAsset.Status.ACTIVE,
        )

    def test_assigned_social_image_cannot_be_soft_deleted(self):

        file_asset = self.create_branding_image_asset()

        branding = OrganisationBranding(
            organisation=self.organisation,
            social_image=file_asset,
        )

        branding.full_clean()
        branding.save()

        with self.assertRaises(PermissionDenied):

            self.service.soft_delete_file(
                file_asset_id=file_asset.id,
                user=self.user,
            )

        file_asset.refresh_from_db()

        self.assertEqual(
            file_asset.status,
            FileAsset.Status.ACTIVE,
        )

    def test_unassigned_branding_image_can_be_soft_deleted(self):

        file_asset = self.create_branding_image_asset()

        deleted_file = self.service.soft_delete_file(
            file_asset_id=file_asset.id,
            user=self.user,
        )

        self.assertEqual(
            deleted_file.status,
            FileAsset.Status.DELETED,
        )

        self.assertIsNotNone(
            deleted_file.deleted_at
        )

    def test_removed_branding_reference_allows_image_deletion(self):

        file_asset = self.create_branding_image_asset()

        branding = OrganisationBranding(
            organisation=self.organisation,
            logo=file_asset,
        )

        branding.full_clean()
        branding.save()

        # Remove the branding reference.
        branding.logo = None

        branding.full_clean()

        branding.save(
            update_fields=[
                "logo",
                "updated_at",
            ]
        )

        # The image can now be soft-deleted.
        deleted_file = self.service.soft_delete_file(
            file_asset_id=file_asset.id,
            user=self.user,
        )

        self.assertEqual(
            deleted_file.status,
            FileAsset.Status.DELETED,
        )
    def test_payment_evidence_cannot_be_deleted_in_any_payment_state(self):
        payment_states = [
            PlatformPayment.Status.PENDING_VERIFICATION,
            PlatformPayment.Status.REJECTED,
            PlatformPayment.Status.REVERSED,
        ]

        for target_status in payment_states:
            with self.subTest(payment_status=target_status):
                evidence_file = self.create_payment_evidence_asset()

                self.create_linked_payment(
                    evidence_file,
                    target_status,
                )

                storage_key = evidence_file.storage_key

                with self.assertRaises(PermissionDenied):
                    self.service.soft_delete_file(
                        file_asset_id=evidence_file.id,
                        user=self.user,
                    )

                evidence_file.refresh_from_db()

                self.assertEqual(
                    evidence_file.status,
                    FileAsset.Status.ACTIVE,
                )
                self.assertIsNone(evidence_file.deleted_at)

                self.assertTrue(
                    self.storage_service.file_exists(storage_key)
                )