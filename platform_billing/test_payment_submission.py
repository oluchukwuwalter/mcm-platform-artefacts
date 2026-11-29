import tempfile
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from access_control.models import (
    OrganisationMembershipRole,
    Permission,
    Role,
    RolePermission,
)

from documents.models import FileAsset
from documents.services.file_asset_service import FileAssetService
from documents.services.storage_service import StorageService

from organisations.models import (
    Organisation,
    OrganisationMembership,
)

from platform_billing.models import (
    PlatformPayment,
    PlatformPaymentEvent,
)

from platform_billing.services.payment_submission import (
    submit_platform_payment,
)


User = get_user_model()


class PlatformPaymentSubmissionTests(TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.settings_override = override_settings(
            MEDIA_ROOT=self.temp_directory.name
        )
        self.settings_override.enable()

        self.storage_service = StorageService()

        self.user = User.objects.create_user(
            email="payment-submitter@example.com",
            password="TestPassword123!",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Payment Test Association Ltd",
            display_name="Payment Test Association",
            slug="payment-test-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            status=Organisation.Status.ACTIVE,
            default_currency="GBP",
        )

        self.membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        self.submit_permission, _ = Permission.objects.get_or_create(
            code="billing.payment.submit",
            defaults={
                "name": "Submit platform payments",
            },
        )

        self.upload_permission, _ = Permission.objects.get_or_create(
            code="documents.upload",
            defaults={
                "name": "Upload documents",
            },
        )

        self.role = Role.objects.create(
            organisation=self.organisation,
            code="PAYMENT_SUBMITTER",
            name="Payment Submitter",
            scope=Role.Scope.ORGANISATION,
            is_active=True,
        )

        RolePermission.objects.create(
            role=self.role,
            permission=self.submit_permission,
        )

        RolePermission.objects.create(
            role=self.role,
            permission=self.upload_permission,
        )

        OrganisationMembershipRole.objects.create(
            organisation_membership=self.membership,
            role=self.role,
        )

        self.service = submit_platform_payment

    def tearDown(self):
        self.settings_override.disable()
        self.temp_directory.cleanup()

    def make_upload(self):
        buffer = BytesIO()

        image = Image.new(
            "RGB",
            (100, 100),
            color="blue",
        )

        image.save(buffer, format="JPEG")

        return SimpleUploadedFile(
            "payment-evidence.jpg",
            buffer.getvalue(),
            content_type="image/jpeg",
        )

    def submit_payment(self, **overrides):
        data = {
            "organisation": self.organisation,
            "user": self.user,
            "payment_reference": "BANK-REF-001",
            "method": PlatformPayment.Method.BANK_TRANSFER,
            "amount": Decimal("100.00"),
            "currency": "GBP",
            "paid_at": timezone.now(),
            "uploaded_evidence": self.make_upload(),
        }

        data.update(overrides)

        return self.service(**data)

    def test_authorised_user_can_submit_payment(self):
        payment = self.submit_payment()

        self.assertIsInstance(payment, PlatformPayment)

        self.assertEqual(
            payment.status,
            PlatformPayment.Status.PENDING_VERIFICATION,
        )

        self.assertEqual(
            payment.organisation_id,
            self.organisation.pk,
        )

        self.assertEqual(payment.submitted_by_id, self.user.pk)
        self.assertEqual(payment.amount, Decimal("100.00"))
        self.assertEqual(payment.currency, "GBP")

        evidence = payment.evidence_file

        self.assertEqual(
            evidence.category,
            FileAsset.Category.FINANCIAL_DOCUMENT,
        )

        self.assertEqual(
            evidence.visibility,
            FileAsset.Visibility.PRIVATE,
        )

        self.assertEqual(
            evidence.status,
            FileAsset.Status.ACTIVE,
        )

        self.assertEqual(
            evidence.organisation_id,
            self.organisation.pk,
        )

        self.assertTrue(
            self.storage_service.file_exists(evidence.storage_key)
        )

        self.assertEqual(PlatformPayment.objects.count(), 1)
        self.assertEqual(FileAsset.objects.count(), 1)

        event = payment.events.get()

        self.assertEqual(
            event.event_type,
            PlatformPaymentEvent.EventType.PAYMENT_SUBMITTED,
        )

        self.assertEqual(event.actor_id, self.user.pk)
        self.assertEqual(event.amount, Decimal("100.00"))
        self.assertEqual(event.currency, "GBP")

    def test_user_without_payment_permission_is_denied(self):
        RolePermission.objects.filter(
            role=self.role,
            permission=self.submit_permission,
        ).delete()

        with self.assertRaises(PermissionDenied):
            self.submit_payment()

        self.assertEqual(PlatformPayment.objects.count(), 0)
        self.assertEqual(FileAsset.objects.count(), 0)

    def test_user_without_document_upload_permission_is_denied(self):
        RolePermission.objects.filter(
            role=self.role,
            permission=self.upload_permission,
        ).delete()

        with self.assertRaises(PermissionDenied):
            self.submit_payment()

        self.assertEqual(PlatformPayment.objects.count(), 0)
        self.assertEqual(FileAsset.objects.count(), 0)

    def test_user_without_active_membership_is_denied(self):
        self.membership.status = OrganisationMembership.Status.SUSPENDED
        self.membership.save()

        with self.assertRaises(PermissionDenied):
            self.submit_payment()

        self.assertEqual(PlatformPayment.objects.count(), 0)
        self.assertEqual(FileAsset.objects.count(), 0)

    def test_duplicate_payment_reference_is_rejected(self):
        self.submit_payment()

        with self.assertRaises(ValidationError):
            self.submit_payment()

        self.assertEqual(PlatformPayment.objects.count(), 1)
        self.assertEqual(FileAsset.objects.count(), 1)
        self.assertEqual(PlatformPaymentEvent.objects.count(), 1)

    def test_payment_and_evidence_are_rolled_back_when_event_creation_fails(self):
        file_asset_service = FileAssetService()

        storage_service = (
            file_asset_service.upload_service.storage_service
        )

        with patch.object(
            storage_service,
            "delete_physical_file",
            wraps=storage_service.delete_physical_file,
        ) as delete_mock:

            with patch.object(
                PlatformPaymentEvent,
                "save",
                side_effect=RuntimeError(
                    "Simulated event persistence failure."
                ),
            ):

                with self.assertRaises(RuntimeError):
                    self.submit_payment(
                        file_asset_service=file_asset_service,
                    )

        delete_mock.assert_called_once()

        storage_key = delete_mock.call_args.args[0]

        self.assertFalse(
            storage_service.file_exists(storage_key)
        )

        self.assertEqual(PlatformPayment.objects.count(), 0)
        self.assertEqual(PlatformPaymentEvent.objects.count(), 0)
        self.assertEqual(FileAsset.objects.count(), 0)

    def test_payment_reference_and_currency_are_normalised(self):
        payment = self.submit_payment(
            payment_reference="  BANK-REF-002  ",
            currency="gbp",
        )

        self.assertEqual(
            payment.payment_reference,
            "BANK-REF-002",
        )

        self.assertEqual(payment.currency, "GBP")