from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.contrib.admin.sites import AdminSite
from django.test import RequestFactory
from datetime import timedelta
from django.core import mail

from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from django.urls import reverse

from .admin import (
    OrganisationSettingsAdmin,
    OrganisationDomainAdmin,
)

from access_control.models import (
    Permission,
    Role,
    RolePermission,
    OrganisationMembershipRole,
)
from access_control.services import (
    assign_organisation_role,
    assign_platform_role,
)

from access_control.permissions import (
    has_organisation_permission,
    has_platform_permission,
)

from .settings_schema import get_default_organisation_settings
from .settings_validators import validate_organisation_settings

from .models import (
    Organisation,
    OrganisationMembership,
    OrganisationDomain,
    OrganisationAddress,
    OrganisationSettings,
    OrganisationBranding,
    Invitation,
    InvitationEvent,
)
from .settings_services import (
    get_or_create_organisation_settings,
    get_organisation_settings,
    update_organisation_settings,
    reset_organisation_settings,
)
import hashlib
import uuid


from django.utils import timezone

from documents.models import FileAsset


from .branding_services import (
    get_or_create_organisation_branding,
    get_organisation_branding,
    update_organisation_branding,
)


from unittest.mock import patch
from django.test.utils import override_settings
from .invitation_services import (
    create_initial_admin_invitation,
    create_member_invitation,
    validate_organisation_invitation,
    accept_organisation_invitation,
    revoke_organisation_invitation,
    resend_organisation_invitation,
    expire_pending_organisation_invitations,
)
from access_control.role_provisioning import (
    ensure_organisation_admin_role,
)


User = get_user_model()


class OrganisationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="admin@example.org",
            password="StrongPass!234"
        )

    def test_slug_and_currency_normalised(self):
        org = Organisation.objects.create(
            legal_name="Example Association Ltd",
            display_name="Example Association",
            slug="EXAMPLE-ASSOCIATION",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="gbp",
        )

        self.assertEqual(org.slug, "example-association")
        self.assertEqual(org.default_currency, "GBP")

    def test_membership_unique_per_user_and_organisation(self):
        org = Organisation.objects.create(
            legal_name="Example Ltd",
            display_name="Example",
            slug="example",
            organisation_type=Organisation.OrganisationType.OTHER,
            default_currency="GBP",
        )

        OrganisationMembership.objects.create(
            organisation=org,
            user=self.user
        )

        self.assertEqual(org.user_memberships.count(), 1)

    def test_domain_hostname_normalised(self):
        org = Organisation.objects.create(
            legal_name="Example Ltd",
            display_name="Example",
            slug="example-domain",
            organisation_type=Organisation.OrganisationType.OTHER,
            default_currency="GBP",
        )

        domain = OrganisationDomain.objects.create(
            organisation=org,
            hostname="WWW.Example.ORG."
        )

        self.assertEqual(domain.hostname, "www.example.org")


class OrganisationAddressTests(TestCase):

    def create_organisation(self, slug):
        return Organisation.objects.create(
            legal_name=f"{slug.title()} Limited",
            display_name=slug.title(),
            slug=slug,
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
        )

    def create_address(
        self,
        organisation,
        address_type=OrganisationAddress.AddressType.REGISTERED,
        country_code="NG",
    ):
        address = OrganisationAddress(
            organisation=organisation,
            address_type=address_type,
            address_line_1="10 Example Street",
            address_line_2="",
            city="Lagos",
            state_region="Lagos State",
            postal_code="100001",
            country_code=country_code,
        )

        address.save()
        return address

    def test_organisation_can_have_registered_and_operational_addresses(self):
        organisation = self.create_organisation("address-example")

        self.create_address(
            organisation,
            OrganisationAddress.AddressType.REGISTERED
        )

        self.create_address(
            organisation,
            OrganisationAddress.AddressType.OPERATIONAL
        )

        self.assertEqual(
            organisation.addresses.count(),
            2
        )

        self.assertEqual(
            set(
                organisation.addresses.values_list(
                    "address_type",
                    flat=True
                )
            ),
            {
                OrganisationAddress.AddressType.REGISTERED,
                OrganisationAddress.AddressType.OPERATIONAL,
            }
        )

    def test_duplicate_address_type_is_rejected(self):
        organisation = self.create_organisation("duplicate-address")

        self.create_address(
            organisation,
            OrganisationAddress.AddressType.REGISTERED
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_address(
                    organisation,
                    OrganisationAddress.AddressType.REGISTERED
                )

        self.assertEqual(organisation.addresses.count(), 1)

    def test_different_organisations_can_have_registered_addresses(self):
        organisation_one = self.create_organisation("organisation-one")
        organisation_two = self.create_organisation("organisation-two")

        self.create_address(
            organisation_one,
            OrganisationAddress.AddressType.REGISTERED
        )

        self.create_address(
            organisation_two,
            OrganisationAddress.AddressType.REGISTERED
        )

        self.assertEqual(
            OrganisationAddress.objects.filter(
                address_type=OrganisationAddress.AddressType.REGISTERED
            ).count(),
            2
        )

    def test_country_code_normalised_to_uppercase(self):
        organisation = self.create_organisation("country-test")

        address = self.create_address(
            organisation,
            country_code="ng"
        )

        address.refresh_from_db()

        self.assertEqual(address.country_code, "NG")

    def test_invalid_country_code_fails_model_validation(self):
        organisation = self.create_organisation("invalid-country")

        address = OrganisationAddress(
            organisation=organisation,
            address_type=OrganisationAddress.AddressType.REGISTERED,
            address_line_1="10 Example Street",
            city="Lagos",
            state_region="Lagos State",
            postal_code="100001",
            country_code="1!",
        )

        with self.assertRaises(ValidationError):
            address.full_clean()

    def test_deleting_organisation_deletes_its_addresses(self):
        organisation = self.create_organisation("delete-address")

        address = self.create_address(organisation)

        address_id = address.id

        organisation.delete()

        self.assertFalse(
            OrganisationAddress.objects.filter(
                id=address_id
            ).exists()
        )

class OrganisationSettingsValidationTests(TestCase):

    def setUp(self):
        self.settings = get_default_organisation_settings()

    def test_default_settings_are_valid(self):
        validated = validate_organisation_settings(self.settings)

        self.assertEqual(
            validated["schema_version"],
            1
        )

    def test_missing_required_section_is_rejected(self):
        invalid_settings = get_default_organisation_settings()

        del invalid_settings["notification_preferences"]

        with self.assertRaises(ValidationError):
            validate_organisation_settings(invalid_settings)

    def test_unknown_top_level_setting_is_rejected(self):
        invalid_settings = get_default_organisation_settings()

        invalid_settings["subscription"] = {
            "plan": "ENTERPRISE"
        }

        with self.assertRaises(ValidationError):
            validate_organisation_settings(invalid_settings)

    def test_unsupported_schema_version_is_rejected(self):
        invalid_settings = get_default_organisation_settings()

        invalid_settings["schema_version"] = 2

        with self.assertRaises(ValidationError):
            validate_organisation_settings(invalid_settings)

    def test_invalid_locale_is_rejected(self):
        invalid_settings = get_default_organisation_settings()

        invalid_settings["regional_preferences"]["locale"] = "123!"

        with self.assertRaises(ValidationError):
            validate_organisation_settings(invalid_settings)

    def test_string_boolean_is_rejected(self):
        invalid_settings = get_default_organisation_settings()

        invalid_settings["notification_preferences"]["email_enabled"] = "false"

        with self.assertRaises(ValidationError):
            validate_organisation_settings(invalid_settings)

    def test_unknown_nested_setting_is_rejected(self):
        invalid_settings = get_default_organisation_settings()

        invalid_settings["application_preferences"]["custom_option"] = True

        with self.assertRaises(ValidationError):
            validate_organisation_settings(invalid_settings)

    def test_default_settings_are_independent_copies(self):
        first_settings = get_default_organisation_settings()
        second_settings = get_default_organisation_settings()

        first_settings["notification_preferences"]["email_enabled"] = False

        self.assertTrue(
            second_settings["notification_preferences"]["email_enabled"]
        )


class OrganisationSettingsServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="settings-admin@example.org",
            password="StrongPass!234"
        )

        self.organisation = Organisation.objects.create(
            legal_name="Settings Example Association Ltd",
            display_name="Settings Example Association",
            slug="settings-example",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.PENDING,
        )

        self.membership, self.manager_role = self.assign_role(
            user=self.user,
            role_code="SETTINGS_MANAGER",
            permission_codes=[
                "organisation.settings.view",
                "organisation.settings.manage",
            ],
        )

    def assign_role(self, *, user, role_code, permission_codes):

        membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        role = Role.objects.create(
            organisation=self.organisation,
            code=role_code,
            name=role_code.replace("_", " ").title(),
            scope=Role.Scope.ORGANISATION,
        )

        for permission_code in permission_codes:

            permission = Permission.objects.get(
                code=permission_code
            )

            RolePermission.objects.create(
                role=role,
                permission=permission,
            )

        assign_organisation_role(
            membership=membership,
            role=role,
            assigned_by=self.user,
        )

        return membership, role

    def test_pending_organisation_can_initialise_settings(self):
        record = get_or_create_organisation_settings(
            user=self.user,
            organisation=self.organisation,
        )

        self.assertEqual(
            self.organisation.status,
            Organisation.Status.PENDING,
        )
        self.assertEqual(
            record.settings,
            get_default_organisation_settings(),
        )

    def test_reading_settings_does_not_create_database_record(self):
        settings = get_organisation_settings(
            user=self.user,
            organisation=self.organisation,
        )

        self.assertEqual(
            settings,
            get_default_organisation_settings(),
        )

        self.assertFalse(
            OrganisationSettings.objects.filter(
                organisation=self.organisation
            ).exists()
        )

    def test_active_organisation_can_manage_settings(self):
        self.organisation.status = Organisation.Status.ACTIVE
        self.organisation.save(
            update_fields=["status", "updated_at"]
        )

        record = get_or_create_organisation_settings(
            user=self.user,
            organisation=self.organisation,
        )

        self.assertEqual(
            record.settings,
            get_default_organisation_settings(),
        )

    def test_settings_update_creates_record_when_missing(self):
        custom_settings = get_default_organisation_settings()
        custom_settings["notification_preferences"]["sms_enabled"] = True

        record = update_organisation_settings(
            user=self.user,
            organisation=self.organisation,
            settings=custom_settings,
        )

        self.assertEqual(
            record.settings["notification_preferences"]["sms_enabled"],
            True,
        )

    def test_settings_update_preserves_existing_record(self):
        get_or_create_organisation_settings(
            user=self.user,
            organisation=self.organisation,
        )

        custom_settings = get_default_organisation_settings()
        custom_settings["notification_preferences"]["sms_enabled"] = True

        record = update_organisation_settings(
            user=self.user,
            organisation=self.organisation,
            settings=custom_settings,
        )

        self.assertEqual(record.settings, custom_settings)

        self.assertEqual(
            OrganisationSettings.objects.filter(
                organisation=self.organisation
            ).count(),
            1,
        )

    def test_existing_settings_are_preserved_during_initialisation(self):
        custom_settings = get_default_organisation_settings()
        custom_settings["application_preferences"]["applications_enabled"] = False

        update_organisation_settings(
            user=self.user,
            organisation=self.organisation,
            settings=custom_settings,
        )

        record = get_or_create_organisation_settings(
            user=self.user,
            organisation=self.organisation,
        )

        self.assertFalse(
            record.settings["application_preferences"]["applications_enabled"]
        )

    def test_reset_restores_default_settings(self):
        custom_settings = get_default_organisation_settings()
        custom_settings["notification_preferences"]["sms_enabled"] = True

        update_organisation_settings(
            user=self.user,
            organisation=self.organisation,
            settings=custom_settings,
        )

        record = reset_organisation_settings(
            user=self.user,
            organisation=self.organisation,
        )

        self.assertEqual(
            record.settings,
            get_default_organisation_settings(),
        )

    def test_user_without_permission_cannot_view_settings(self):
        unauthorised_user = User.objects.create_user(
            email="no-permission@example.org",
            password="StrongPass!234",
        )

        OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=unauthorised_user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        with self.assertRaises(PermissionDenied):
            get_organisation_settings(
                user=unauthorised_user,
                organisation=self.organisation,
            )

    def test_view_only_role_cannot_update_settings(self):
        viewer = User.objects.create_user(
            email="settings-viewer@example.org",
            password="StrongPass!234",
        )

        self.assign_role(
            user=viewer,
            role_code="SETTINGS_VIEWER",
            permission_codes=["organisation.settings.view"],
        )

        custom_settings = get_default_organisation_settings()
        custom_settings["notification_preferences"]["sms_enabled"] = True

        with self.assertRaises(PermissionDenied):
            update_organisation_settings(
                user=viewer,
                organisation=self.organisation,
                settings=custom_settings,
            )

    def test_user_cannot_access_another_organisation_settings(self):
        other_organisation = Organisation.objects.create(
            legal_name="Other Association Ltd",
            display_name="Other Association",
            slug="other-settings-organisation",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        with self.assertRaises(PermissionDenied):
            get_organisation_settings(
                user=self.user,
                organisation=other_organisation,
            )

    def test_suspended_and_closed_organisations_are_blocked(self):
        for status in [
            Organisation.Status.SUSPENDED,
            Organisation.Status.CLOSED,
        ]:
            with self.subTest(status=status):
                Organisation.objects.filter(
                    pk=self.organisation.pk
                ).update(status=status)

                with self.assertRaises(PermissionDenied):
                    get_organisation_settings(
                        user=self.user,
                        organisation=self.organisation,
                    )

    def test_removed_membership_cannot_manage_settings(self):
        self.membership.status = OrganisationMembership.Status.REMOVED
        self.membership.save(
            update_fields=["status", "updated_at"]
        )

        with self.assertRaises(PermissionDenied):
            get_organisation_settings(
                user=self.user,
                organisation=self.organisation,
            )

    def test_inactive_role_cannot_manage_settings(self):
        self.manager_role.is_active = False
        self.manager_role.save(update_fields=["is_active", "updated_at"])

        with self.assertRaises(PermissionDenied):
            get_organisation_settings(
                user=self.user,
                organisation=self.organisation,
            )

    def test_invalid_settings_are_rejected_before_persistence(self):
        invalid_settings = get_default_organisation_settings()
        del invalid_settings["notification_preferences"]

        with self.assertRaises(ValidationError):
            update_organisation_settings(
                user=self.user,
                organisation=self.organisation,
                settings=invalid_settings,
            )

        self.assertFalse(
            OrganisationSettings.objects.filter(
                organisation=self.organisation
            ).exists()
        )

class OrganisationSettingsAdminTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            email="platform-admin@example.org",
            password="StrongPass!234",
        )

        self.user.is_staff = True
        self.user.is_superuser = True

        self.user.save(
            update_fields=["is_staff", "is_superuser"]
        )

        self.factory = RequestFactory()

        self.request = self.factory.get(
            "/admin/organisations/organisationsettings/"
        )

        self.request.user = self.user

        self.model_admin = OrganisationSettingsAdmin(
            OrganisationSettings,
            AdminSite(),
        )

    def test_authorised_platform_staff_can_view_settings(self):

        self.assertTrue(
            self.model_admin.has_view_permission(
                self.request
            )
        )

    def test_admin_cannot_add_settings_directly(self):

        self.assertFalse(
            self.model_admin.has_add_permission(
                self.request
            )
        )

    def test_admin_cannot_edit_settings_directly(self):

        self.assertFalse(
            self.model_admin.has_change_permission(
                self.request
            )
        )

    def test_admin_cannot_delete_settings(self):

        self.assertFalse(
            self.model_admin.has_delete_permission(
                self.request
            )
        )

    def test_all_settings_fields_are_read_only(self):

        readonly_fields = set(
            self.model_admin.get_readonly_fields(
                self.request
            )
        )

        self.assertTrue(
            {
                "organisation",
                "settings",
                "created_at",
                "updated_at",
            }.issubset(readonly_fields)
        )


class OrganisationSettingsAPITests(APITestCase):

    def setUp(self):

        self.user = User.objects.create_user(
            email="api-admin@example.org",
            password="StrongPass!234",
        )

        self.organisation = Organisation.objects.create(
            legal_name="API Example Association Ltd",
            display_name="API Example Association",
            slug="api-example",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.PENDING,
        )

        self.grant_permissions(
            user=self.user,
            role_code="API_SETTINGS_MANAGER",
            permission_codes=[
                "organisation.settings.view",
                "organisation.settings.manage",
            ],
        )

        self.authenticate(self.user)

        self.settings_url = reverse(
            "organisation-settings",
            kwargs={
                "organisation_id": self.organisation.id
            },
        )

        self.reset_url = reverse(
            "organisation-settings-reset",
            kwargs={
                "organisation_id": self.organisation.id
            },
        )

    def authenticate(self, user):

        refresh = RefreshToken.for_user(user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}"
        )

    def grant_permissions(
        self,
        *,
        user,
        role_code,
        permission_codes,
    ):

        membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        role = Role.objects.create(
            organisation=self.organisation,
            code=role_code,
            name=role_code.replace("_", " ").title(),
            scope=Role.Scope.ORGANISATION,
        )

        for permission_code in permission_codes:

            permission = Permission.objects.get(
                code=permission_code
            )

            RolePermission.objects.create(
                role=role,
                permission=permission,
            )

        assign_organisation_role(
            membership=membership,
            role=role,
            assigned_by=self.user,
        )

        return membership, role

    def test_unauthenticated_user_cannot_view_settings(self):

        self.client.credentials()

        response = self.client.get(self.settings_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_authorised_user_can_retrieve_settings(self):

        response = self.client.get(self.settings_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["organisation_id"],
            str(self.organisation.id),
        )

        self.assertEqual(
            response.data["settings"],
            get_default_organisation_settings(),
        )

        self.assertFalse(
            OrganisationSettings.objects.filter(
                organisation=self.organisation
            ).exists()
        )

    def test_authorised_user_can_update_settings(self):

        custom_settings = get_default_organisation_settings()

        custom_settings["notification_preferences"]["sms_enabled"] = True

        response = self.client.put(
            self.settings_url,
            data=custom_settings,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(
            response.data["settings"]["notification_preferences"]["sms_enabled"]
        )

        record = OrganisationSettings.objects.get(
            organisation=self.organisation
        )

        self.assertTrue(
            record.settings["notification_preferences"]["sms_enabled"]
        )

    def test_authorised_user_can_reset_settings(self):

        custom_settings = get_default_organisation_settings()

        custom_settings["notification_preferences"]["sms_enabled"] = True

        update_organisation_settings(
            user=self.user,
            organisation=self.organisation,
            settings=custom_settings,
        )

        response = self.client.post(self.reset_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["settings"],
            get_default_organisation_settings(),
        )

    def test_user_without_view_permission_is_forbidden(self):

        viewer = User.objects.create_user(
            email="api-no-permission@example.org",
            password="StrongPass!234",
        )

        OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=viewer,
            status=OrganisationMembership.Status.ACTIVE,
        )

        self.authenticate(viewer)

        response = self.client.get(self.settings_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_view_only_user_cannot_update_settings(self):

        viewer = User.objects.create_user(
            email="api-viewer@example.org",
            password="StrongPass!234",
        )

        self.grant_permissions(
            user=viewer,
            role_code="API_SETTINGS_VIEWER",
            permission_codes=[
                "organisation.settings.view",
            ],
        )

        self.authenticate(viewer)

        response = self.client.put(
            self.settings_url,
            data=get_default_organisation_settings(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_user_cannot_view_another_organisation_settings(self):

        other_organisation = Organisation.objects.create(
            legal_name="Other API Association Ltd",
            display_name="Other API Association",
            slug="other-api-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        other_url = reverse(
            "organisation-settings",
            kwargs={
                "organisation_id": other_organisation.id
            },
        )

        response = self.client.get(other_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_suspended_organisation_settings_are_blocked(self):

        self.organisation.status = Organisation.Status.SUSPENDED

        self.organisation.save(
            update_fields=["status", "updated_at"]
        )

        response = self.client.get(self.settings_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_unknown_organisation_returns_404(self):

        missing_url = reverse(
            "organisation-settings",
            kwargs={
                "organisation_id": "12345678-1234-5678-1234-567812345678"
            },
        )

        response = self.client.get(missing_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_invalid_settings_payload_returns_400(self):

        invalid_settings = get_default_organisation_settings()

        del invalid_settings["notification_preferences"]

        response = self.client.put(
            self.settings_url,
            data=invalid_settings,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            OrganisationSettings.objects.filter(
                organisation=self.organisation
            ).exists()
        )


class OrganisationBrandingServiceTests(TestCase):

    def setUp(self):

        self.user = User.objects.create_user(
            email="branding-admin@example.org",
            password="StrongPass!234",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Branding Example Association Ltd",
            display_name="Branding Example Association",
            slug="branding-example",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.PENDING,
        )

        self.assign_permissions(
            user=self.user,
            role_code="BRANDING_MANAGER",
            permission_codes=[
                "organisation.branding.view",
                "organisation.branding.manage",
            ],
        )

    def assign_permissions(
        self,
        *,
        user,
        role_code,
        permission_codes,
    ):

        membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        role = Role.objects.create(
            organisation=self.organisation,
            code=role_code,
            name=role_code.replace("_", " ").title(),
            scope=Role.Scope.ORGANISATION,
        )

        for permission_code in permission_codes:

            permission = Permission.objects.get(
                code=permission_code
            )

            RolePermission.objects.create(
                role=role,
                permission=permission,
            )

        assign_organisation_role(
            membership=membership,
            role=role,
            assigned_by=self.user,
        )

        return membership, role

    def create_file_asset(
        self,
        *,
        organisation=None,
        category=FileAsset.Category.IMAGE,
        status=FileAsset.Status.ACTIVE,
        visibility=FileAsset.Visibility.PRIVATE,
    ):

        organisation = organisation or self.organisation

        content = b"test-branding-image-content"

        asset = FileAsset.objects.create(
            organisation=organisation,
            uploaded_by=self.user,
            original_filename="branding.png",
            stored_filename=f"{uuid.uuid4()}.png",
            storage_key=f"test-branding/{uuid.uuid4()}.png",
            storage_backend=FileAsset.StorageBackend.LOCAL,
            category=category,
            mime_type="image/png",
            file_extension="png",
            file_size=len(content),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            visibility=visibility,
            status=status,
            deleted_at=(
                timezone.now()
                if status == FileAsset.Status.DELETED
                else None
            ),
        )

        return asset

    def test_pending_organisation_can_create_branding(self):

        branding = get_or_create_organisation_branding(
            user=self.user,
            organisation=self.organisation,
        )

        self.assertEqual(
            branding.organisation_id,
            self.organisation.id,
        )

        self.assertIsNone(branding.logo)

    def test_private_image_is_published_when_assigned_as_logo(self):

        asset = self.create_file_asset()

        branding = update_organisation_branding(
            user=self.user,
            organisation=self.organisation,
            assets={
                "logo": asset.id,
            },
        )

        asset.refresh_from_db()

        self.assertEqual(
            branding.logo_id,
            asset.id,
        )

        self.assertEqual(
            asset.visibility,
            FileAsset.Visibility.PUBLIC,
        )

    def test_image_belonging_to_another_organisation_is_rejected(self):

        other_organisation = Organisation.objects.create(
            legal_name="Other Association Ltd",
            display_name="Other Association",
            slug="other-branding-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        asset = self.create_file_asset(
            organisation=other_organisation,
        )

        with self.assertRaises(ValidationError):

            update_organisation_branding(
                user=self.user,
                organisation=self.organisation,
                assets={
                    "logo": asset.id,
                },
            )

        asset.refresh_from_db()

        self.assertEqual(
            asset.visibility,
            FileAsset.Visibility.PRIVATE,
        )

        self.assertFalse(
            OrganisationBranding.objects.filter(
                organisation=self.organisation
            ).exists()
        )

    def test_non_image_category_is_rejected(self):

        asset = self.create_file_asset(
            category=FileAsset.Category.IDENTITY,
        )

        with self.assertRaises(ValidationError):

            update_organisation_branding(
                user=self.user,
                organisation=self.organisation,
                assets={
                    "logo": asset.id,
                },
            )

    def test_quarantined_image_is_rejected(self):

        asset = self.create_file_asset(
            status=FileAsset.Status.QUARANTINED,
        )

        with self.assertRaises(ValidationError):

            update_organisation_branding(
                user=self.user,
                organisation=self.organisation,
                assets={
                    "logo": asset.id,
                },
            )

    def test_deleted_image_is_rejected(self):

        asset = self.create_file_asset(
            status=FileAsset.Status.DELETED,
        )

        with self.assertRaises(ValidationError):

            update_organisation_branding(
                user=self.user,
                organisation=self.organisation,
                assets={
                    "logo": asset.id,
                },
            )

    def test_invalid_hexadecimal_colour_is_rejected(self):

        with self.assertRaises(ValidationError):

            update_organisation_branding(
                user=self.user,
                organisation=self.organisation,
                colours={
                    "primary_colour": "NOT-A-COLOUR",
                },
            )

        self.assertFalse(
            OrganisationBranding.objects.filter(
                organisation=self.organisation
            ).exists()
        )

    def test_valid_colours_are_normalised(self):

        branding = update_organisation_branding(
            user=self.user,
            organisation=self.organisation,
            colours={
                "primary_colour": "#1a73e8",
                "secondary_colour": "#ffffff",
                "accent_colour": "#ff6600",
            },
        )

        self.assertEqual(
            branding.primary_colour,
            "#1A73E8",
        )

        self.assertEqual(
            branding.secondary_colour,
            "#FFFFFF",
        )

        self.assertEqual(
            branding.accent_colour,
            "#FF6600",
        )

    def test_partial_colour_update_preserves_existing_logo(self):

        asset = self.create_file_asset()

        update_organisation_branding(
            user=self.user,
            organisation=self.organisation,
            assets={
                "logo": asset.id,
            },
        )

        branding = update_organisation_branding(
            user=self.user,
            organisation=self.organisation,
            colours={
                "primary_colour": "#123456",
            },
        )

        self.assertEqual(
            branding.logo_id,
            asset.id,
        )

        self.assertEqual(
            branding.primary_colour,
            "#123456",
        )

    def test_reading_nonexistent_branding_does_not_create_record(self):

        branding = get_organisation_branding(
            user=self.user,
            organisation=self.organisation,
        )

        self.assertIsNone(branding)

        self.assertFalse(
            OrganisationBranding.objects.filter(
                organisation=self.organisation
            ).exists()
        )

    def test_clearing_logo_removes_branding_reference(self):

        asset = self.create_file_asset()

        update_organisation_branding(
            user=self.user,
            organisation=self.organisation,
            assets={
                "logo": asset.id,
            },
        )

        branding = update_organisation_branding(
            user=self.user,
            organisation=self.organisation,
            assets={
                "logo": None,
            },
        )

        asset.refresh_from_db()

        self.assertIsNone(branding.logo)

        self.assertEqual(
            asset.status,
            FileAsset.Status.ACTIVE,
        )

    def test_user_without_manage_permission_cannot_update_branding(self):

        viewer = User.objects.create_user(
            email="branding-viewer@example.org",
            password="StrongPass!234",
        )

        self.assign_permissions(
            user=viewer,
            role_code="BRANDING_VIEWER",
            permission_codes=[
                "organisation.branding.view",
            ],
        )

        with self.assertRaises(PermissionDenied):

            update_organisation_branding(
                user=viewer,
                organisation=self.organisation,
                colours={
                    "primary_colour": "#123456",
                },
            )

    def test_unknown_branding_asset_field_is_rejected(self):

        with self.assertRaises(ValidationError):

            update_organisation_branding(
                user=self.user,
                organisation=self.organisation,
                assets={
                    "profile_picture": None,
                },
            )

    def test_unknown_colour_field_is_rejected(self):

        with self.assertRaises(ValidationError):

            update_organisation_branding(
                user=self.user,
                organisation=self.organisation,
                colours={
                    "background_colour": "#FFFFFF",
                },
            )


class OrganisationBrandingAPITests(APITestCase):

    def setUp(self):

        self.user = User.objects.create_user(
            email="branding-api-admin@example.org",
            password="StrongPass!234",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Branding API Association Ltd",
            display_name="Branding API Association",
            slug="branding-api-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.PENDING,
        )

        self.grant_permissions(
            user=self.user,
            role_code="BRANDING_API_MANAGER",
            permission_codes=[
                "organisation.branding.view",
                "organisation.branding.manage",
            ],
        )

        self.authenticate(self.user)

        self.branding_url = reverse(
            "organisation-branding",
            kwargs={
                "organisation_id": self.organisation.id
            },
        )

    def authenticate(self, user):

        refresh = RefreshToken.for_user(user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}"
        )

    def grant_permissions(
        self,
        *,
        user,
        role_code,
        permission_codes,
    ):

        membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        role = Role.objects.create(
            organisation=self.organisation,
            code=role_code,
            name=role_code.replace("_", " ").title(),
            scope=Role.Scope.ORGANISATION,
        )

        for permission_code in permission_codes:

            permission = Permission.objects.get(
                code=permission_code
            )

            RolePermission.objects.create(
                role=role,
                permission=permission,
            )

        assign_organisation_role(
            membership=membership,
            role=role,
            assigned_by=self.user,
        )

        return membership, role

    def create_file_asset(
        self,
        *,
        organisation=None,
        category=FileAsset.Category.IMAGE,
        status=FileAsset.Status.ACTIVE,
        visibility=FileAsset.Visibility.PRIVATE,
    ):

        organisation = organisation or self.organisation

        content = b"test-branding-image-content"

        asset = FileAsset.objects.create(
            organisation=organisation,
            uploaded_by=self.user,
            original_filename="branding.png",
            stored_filename=f"{uuid.uuid4()}.png",
            storage_key=f"test-branding/{uuid.uuid4()}.png",
            storage_backend=FileAsset.StorageBackend.LOCAL,
            category=category,
            mime_type="image/png",
            file_extension="png",
            file_size=len(content),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            visibility=visibility,
            status=status,
            deleted_at=(
                timezone.now()
                if status == FileAsset.Status.DELETED
                else None
            ),
        )

        return asset

    # --------------------------------------------------
    # 1. Authentication
    # --------------------------------------------------

    def test_unauthenticated_user_cannot_view_branding(self):

        self.client.credentials()

        response = self.client.get(self.branding_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    # --------------------------------------------------
    # 2. Retrieve branding
    # --------------------------------------------------

    def test_authorised_user_can_retrieve_empty_branding(self):

        response = self.client.get(self.branding_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["organisation_id"],
            str(self.organisation.id),
        )

        self.assertIsNone(
            response.data["branding"]
        )

        self.assertFalse(
            OrganisationBranding.objects.filter(
                organisation=self.organisation
            ).exists()
        )

    # --------------------------------------------------
    # 3. Update branding
    # --------------------------------------------------

    def test_authorised_user_can_update_branding(self):

        asset = self.create_file_asset()

        response = self.client.patch(
            self.branding_url,
            data={
                "assets": {
                    "logo": str(asset.id),
                },
                "colours": {
                    "primary_colour": "#1a73e8",
                    "secondary_colour": "#ffffff",
                },
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.assertEqual(
            response.data["organisation_id"],
            str(self.organisation.id),
        )

        self.assertEqual(
            response.data["branding"]["assets"]["logo"]["id"],
            str(asset.id),
        )

        self.assertEqual(
            response.data["branding"]["colours"]["primary_colour"],
            "#1A73E8",
        )

        self.assertEqual(
            response.data["branding"]["colours"]["secondary_colour"],
            "#FFFFFF",
        )

        asset.refresh_from_db()

        self.assertEqual(
            asset.visibility,
            FileAsset.Visibility.PUBLIC,
        )

    # --------------------------------------------------
    # 4. Partial updates
    # --------------------------------------------------

    def test_partial_colour_update_preserves_existing_logo(self):

        asset = self.create_file_asset()

        first_response = self.client.patch(
            self.branding_url,
            data={
                "assets": {
                    "logo": str(asset.id),
                },
            },
            format="json",
        )

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK,
        )

        second_response = self.client.patch(
            self.branding_url,
            data={
                "colours": {
                    "primary_colour": "#123456",
                },
            },
            format="json",
        )

        self.assertEqual(
            second_response.status_code,
            status.HTTP_200_OK,
            second_response.data,
        )

        self.assertEqual(
            second_response.data["branding"]["assets"]["logo"]["id"],
            str(asset.id),
        )

        self.assertEqual(
            second_response.data["branding"]["colours"]["primary_colour"],
            "#123456",
        )

    # --------------------------------------------------
    # 5. Clear an asset reference
    # --------------------------------------------------

    def test_user_can_clear_logo_reference(self):

        asset = self.create_file_asset()

        self.client.patch(
            self.branding_url,
            data={
                "assets": {
                    "logo": str(asset.id),
                },
            },
            format="json",
        )

        response = self.client.patch(
            self.branding_url,
            data={
                "assets": {
                    "logo": None,
                },
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.assertIsNone(
            response.data["branding"]["assets"]["logo"]
        )

        asset.refresh_from_db()

        self.assertEqual(
            asset.status,
            FileAsset.Status.ACTIVE,
        )

    # --------------------------------------------------
    # 6. Tenant isolation
    # --------------------------------------------------

    def test_cross_organisation_asset_is_rejected(self):

        other_organisation = Organisation.objects.create(
            legal_name="Another Association Ltd",
            display_name="Another Association",
            slug="another-branding-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        asset = self.create_file_asset(
            organisation=other_organisation,
        )

        response = self.client.patch(
            self.branding_url,
            data={
                "assets": {
                    "logo": str(asset.id),
                },
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        asset.refresh_from_db()

        self.assertEqual(
            asset.visibility,
            FileAsset.Visibility.PRIVATE,
        )

        self.assertFalse(
            OrganisationBranding.objects.filter(
                organisation=self.organisation
            ).exists()
        )

    def test_user_cannot_view_another_organisation_branding(self):

        other_organisation = Organisation.objects.create(
            legal_name="Another Association Ltd",
            display_name="Another Association",
            slug="another-branding-view",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        other_url = reverse(
            "organisation-branding",
            kwargs={
                "organisation_id": other_organisation.id,
            },
        )

        response = self.client.get(other_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------
    # 7. Permission enforcement
    # --------------------------------------------------

    def test_view_only_user_can_view_but_cannot_update_branding(self):

        viewer = User.objects.create_user(
            email="branding-api-viewer@example.org",
            password="StrongPass!234",
        )

        self.grant_permissions(
            user=viewer,
            role_code="BRANDING_API_VIEWER",
            permission_codes=[
                "organisation.branding.view",
            ],
        )

        self.authenticate(viewer)

        get_response = self.client.get(self.branding_url)

        self.assertEqual(
            get_response.status_code,
            status.HTTP_200_OK,
        )

        patch_response = self.client.patch(
            self.branding_url,
            data={
                "colours": {
                    "primary_colour": "#123456",
                },
            },
            format="json",
        )

        self.assertEqual(
            patch_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------
    # 8. Validation
    # --------------------------------------------------

    def test_invalid_colour_returns_400(self):

        response = self.client.patch(
            self.branding_url,
            data={
                "colours": {
                    "primary_colour": "NOT-A-COLOUR",
                },
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            OrganisationBranding.objects.filter(
                organisation=self.organisation
            ).exists()
        )

    def test_non_image_asset_returns_400(self):

        asset = self.create_file_asset(
            category=FileAsset.Category.IDENTITY,
        )

        response = self.client.patch(
            self.branding_url,
            data={
                "assets": {
                    "logo": str(asset.id),
                },
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_invalid_asset_uuid_returns_400(self):

        response = self.client.patch(
            self.branding_url,
            data={
                "assets": {
                    "logo": "not-a-valid-uuid",
                },
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_unknown_top_level_field_returns_400(self):

        response = self.client.patch(
            self.branding_url,
            data={
                "subscription": {
                    "plan": "ENTERPRISE",
                },
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_unknown_nested_asset_field_returns_400(self):

        response = self.client.patch(
            self.branding_url,
            data={
                "assets": {
                    "header_image": None,
                },
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_empty_patch_returns_400(self):

        response = self.client.patch(
            self.branding_url,
            data={},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    # --------------------------------------------------
    # 9. Resource handling
    # --------------------------------------------------

    def test_unknown_organisation_returns_404(self):

        missing_url = reverse(
            "organisation-branding",
            kwargs={
                "organisation_id": "12345678-1234-5678-1234-567812345678",
            },
        )

        response = self.client.get(missing_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_response_does_not_expose_storage_metadata(self):

        asset = self.create_file_asset()

        response = self.client.patch(
            self.branding_url,
            data={
                "assets": {
                    "logo": str(asset.id),
                },
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        logo_data = response.data["branding"]["assets"]["logo"]

        self.assertNotIn("storage_key", logo_data)
        self.assertNotIn("stored_filename", logo_data)
        self.assertNotIn("storage_backend", logo_data)

class OrganisationProvisioningServiceTests(TestCase):

    def setUp(self):

        from organisations.provisioning_services import (
            provision_organisation,
        )

        self.provision_organisation = provision_organisation

        self.user = User.objects.create_user(
            email="platform-creator@example.org",
            password="StrongPass!234",
        )

        self.permission = Permission.objects.get(
            code="organisation.create"
        )

        self.role = Role.objects.create(
            organisation=None,
            code="PLATFORM_ORGANISATION_CREATOR",
            name="Platform Organisation Creator",
            scope=Role.Scope.PLATFORM,
            is_active=True,
        )

        RolePermission.objects.create(
            role=self.role,
            permission=self.permission,
        )

        assign_platform_role(
            user=self.user,
            role=self.role,
        )

    def provision(self, *, user=None, **overrides):

        data = {
            "legal_name": "Provisioned Association Ltd",
            "display_name": "Provisioned Association",
            "slug": "provisioned-association",
            "organisation_type": Organisation.OrganisationType.ASSOCIATION,
            "default_currency": "GBP",
        }

        data.update(overrides)

        return self.provision_organisation(
            user=user or self.user,
            **data,
        )

    # --------------------------------------------------
    # 1. Successful provisioning
    # --------------------------------------------------

    def test_authorised_platform_user_can_provision_organisation(self):

        organisation = self.provision()

        self.assertEqual(
            organisation.status,
            Organisation.Status.PENDING,
        )

        self.assertEqual(
            organisation.slug,
            "provisioned-association",
        )

        domain = OrganisationDomain.objects.get(
            organisation=organisation,
        )

        self.assertEqual(
            domain.hostname,
            "provisioned-association.mcm.test",
        )

        self.assertEqual(
            domain.domain_type,
            OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
        )

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

        self.assertEqual(
            domain.verification_method,
            OrganisationDomain.VerificationMethod.SYSTEM,
        )

        self.assertIsNotNone(domain.verified_at)

        self.assertTrue(domain.is_verified)

        self.assertTrue(domain.is_primary)

        self.assertIsNone(domain.verification_token_hash)

    # --------------------------------------------------
    # 2. Permission enforcement
    # --------------------------------------------------

    def test_user_without_platform_permission_is_denied(self):

        outsider = User.objects.create_user(
            email="platform-outsider@example.org",
            password="StrongPass!234",
        )

        with self.assertRaises(PermissionDenied):

            self.provision(user=outsider)

        self.assertFalse(
            Organisation.objects.filter(
                slug="provisioned-association"
            ).exists()
        )

    def test_inactive_platform_user_is_denied(self):

        self.user.is_active = False

        self.user.save(
            update_fields=["is_active"]
        )

        with self.assertRaises(PermissionDenied):

            self.provision()

        self.assertFalse(
            Organisation.objects.filter(
                slug="provisioned-association"
            ).exists()
        )

    # --------------------------------------------------
    # 3. Duplicate slug protection
    # --------------------------------------------------

    def test_duplicate_organisation_slug_is_rejected(self):

        self.provision()

        with self.assertRaises(ValidationError):

            self.provision(
                legal_name="Another Association Ltd",
                display_name="Another Association",
            )

        self.assertEqual(
            Organisation.objects.filter(
                slug="provisioned-association"
            ).count(),
            1,
        )

    # --------------------------------------------------
    # 4. Reserved subdomains
    # --------------------------------------------------

    def test_reserved_subdomain_is_rejected(self):

        with self.assertRaises(ValidationError):

            self.provision(
                slug="admin",
            )

        self.assertFalse(
            Organisation.objects.filter(
                slug="admin"
            ).exists()
        )

    # --------------------------------------------------
    # 5. Hostname collision
    # --------------------------------------------------

    def test_existing_hostname_collision_is_rejected(self):

        existing_organisation = Organisation.objects.create(
            legal_name="Existing Association Ltd",
            display_name="Existing Association",
            slug="existing-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
        )

        OrganisationDomain.objects.create(
            organisation=existing_organisation,
            hostname="provisioned-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.CUSTOM_DOMAIN,
            status=OrganisationDomain.Status.PENDING_VERIFICATION,
            verification_method=OrganisationDomain.VerificationMethod.DNS_TXT,
        )

        with self.assertRaises(ValidationError):

            self.provision()

        self.assertFalse(
            Organisation.objects.filter(
                slug="provisioned-association"
            ).exists()
        )

    # --------------------------------------------------
    # 6. Platform configuration
    # --------------------------------------------------

    @override_settings(MCM_PLATFORM_BASE_DOMAIN="")
    def test_missing_platform_base_domain_is_rejected(self):

        with self.assertRaises(ValidationError):

            self.provision()

        self.assertFalse(
            Organisation.objects.filter(
                slug="provisioned-association"
            ).exists()
        )

    # --------------------------------------------------
    # 7. Transaction rollback
    # --------------------------------------------------

    def test_domain_creation_failure_rolls_back_organisation(self):

        with patch(
            "organisations.provisioning_services.OrganisationDomain.save",
            side_effect=IntegrityError("Simulated domain creation failure"),
        ):

            with self.assertRaises(IntegrityError):

                self.provision()

        self.assertFalse(
            Organisation.objects.filter(
                slug="provisioned-association"
            ).exists()
        )

        self.assertFalse(
            OrganisationDomain.objects.filter(
                hostname="provisioned-association.mcm.test"
            ).exists()
        )


class OrganisationDomainLifecycleServiceTests(TestCase):

    def setUp(self):

        from organisations.domain_services import (
            set_primary_domain,
            suspend_domain,
            reactivate_domain,
            deactivate_domain,
        )

        self.set_primary_domain = set_primary_domain
        self.suspend_domain = suspend_domain
        self.reactivate_domain = reactivate_domain
        self.deactivate_domain = deactivate_domain

        self.user = User.objects.create_user(
            email="domain-lifecycle@example.org",
            password="StrongPass!234",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Lifecycle Association Ltd",
            display_name="Lifecycle Association",
            slug="lifecycle-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.PENDING,
        )

        membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        role = Role.objects.create(
            organisation=self.organisation,
            code="DOMAIN_LIFECYCLE_MANAGER",
            name="Domain Lifecycle Manager",
            scope=Role.Scope.ORGANISATION,
        )

        for permission_code in [
            "organisation.domain.view",
            "organisation.domain.manage",
        ]:

            permission = Permission.objects.get(
                code=permission_code
            )

            RolePermission.objects.create(
                role=role,
                permission=permission,
            )

        assign_organisation_role(
            membership=membership,
            role=role,
            assigned_by=self.user,
        )

    def create_domain(
        self,
        *,
        hostname,
        domain_type=OrganisationDomain.DomainType.CUSTOM_DOMAIN,
        status=OrganisationDomain.Status.ACTIVE,
        verification_method=OrganisationDomain.VerificationMethod.DNS_TXT,
        is_primary=False,
        verified=True,
    ):

        return OrganisationDomain.objects.create(
            organisation=self.organisation,
            hostname=hostname,
            domain_type=domain_type,
            status=status,
            verification_method=verification_method,
            is_primary=is_primary,
            verified_at=(
                timezone.now()
                if verified
                else None
            ),
        )

    # --------------------------------------------------
    # 1. Primary domain management
    # --------------------------------------------------

    def test_user_can_switch_primary_domain(self):

        original_primary = self.create_domain(
            hostname="lifecycle-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
            verification_method=OrganisationDomain.VerificationMethod.SYSTEM,
            is_primary=True,
        )

        replacement = self.create_domain(
            hostname="www.lifecycle-example.org",
        )

        result = self.set_primary_domain(
            user=self.user,
            organisation=self.organisation,
            domain_id=replacement.id,
        )

        original_primary.refresh_from_db()
        replacement.refresh_from_db()

        self.assertEqual(result.id, replacement.id)
        self.assertFalse(original_primary.is_primary)
        self.assertTrue(replacement.is_primary)

        self.assertEqual(
            OrganisationDomain.objects.filter(
                organisation=self.organisation,
                is_primary=True,
            ).count(),
            1,
        )

    def test_unverified_domain_cannot_become_primary(self):

        domain = self.create_domain(
            hostname="pending.lifecycle-example.org",
            status=OrganisationDomain.Status.PENDING_VERIFICATION,
            verified=False,
        )

        with self.assertRaises(ValidationError):

            self.set_primary_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=domain.id,
            )

    # --------------------------------------------------
    # 2. Suspension
    # --------------------------------------------------

    def test_non_primary_domain_can_be_suspended(self):

        primary = self.create_domain(
            hostname="lifecycle-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
            verification_method=OrganisationDomain.VerificationMethod.SYSTEM,
            is_primary=True,
        )

        secondary = self.create_domain(
            hostname="secondary.lifecycle-example.org",
        )

        result = self.suspend_domain(
            user=self.user,
            organisation=self.organisation,
            domain_id=secondary.id,
        )

        primary.refresh_from_db()
        secondary.refresh_from_db()

        self.assertEqual(
            result.status,
            OrganisationDomain.Status.SUSPENDED,
        )

        self.assertTrue(primary.is_primary)

        self.assertEqual(
            secondary.status,
            OrganisationDomain.Status.SUSPENDED,
        )

    def test_primary_domain_cannot_be_suspended(self):

        domain = self.create_domain(
            hostname="primary.lifecycle-example.org",
            is_primary=True,
        )

        with self.assertRaises(ValidationError):

            self.suspend_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=domain.id,
            )

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

    def test_last_active_domain_cannot_be_suspended(self):

        domain = self.create_domain(
            hostname="only.lifecycle-example.org",
        )

        with self.assertRaises(ValidationError):

            self.suspend_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=domain.id,
            )

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.ACTIVE,
        )
    def test_platform_subdomain_cannot_be_suspended(self):

        platform_domain = self.create_domain(
            hostname="lifecycle-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
            verification_method=OrganisationDomain.VerificationMethod.SYSTEM,
        )

        # Keep another active domain so the last-active-domain
        # protection does not mask the platform-domain protection.
        self.create_domain(
            hostname="secondary-platform-suspend.lifecycle-example.org",
        )

        with self.assertRaises(ValidationError):

            self.suspend_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=platform_domain.id,
            )

        platform_domain.refresh_from_db()

        self.assertEqual(
            platform_domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

        self.assertFalse(platform_domain.is_primary)
    # --------------------------------------------------
    # 3. Reactivation
    # --------------------------------------------------

    def test_verified_suspended_domain_can_be_reactivated(self):

        domain = self.create_domain(
            hostname="suspended.lifecycle-example.org",
            status=OrganisationDomain.Status.SUSPENDED,
        )

        result = self.reactivate_domain(
            user=self.user,
            organisation=self.organisation,
            domain_id=domain.id,
        )

        self.assertEqual(
            result.status,
            OrganisationDomain.Status.ACTIVE,
        )

        self.assertIsNotNone(result.verified_at)

    def test_unverified_suspended_domain_cannot_be_reactivated(self):

        domain = self.create_domain(
            hostname="unverified.lifecycle-example.org",
            status=OrganisationDomain.Status.SUSPENDED,
            verified=False,
        )

        with self.assertRaises(ValidationError):

            self.reactivate_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=domain.id,
            )

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.SUSPENDED,
        )

    # --------------------------------------------------
    # 4. Deactivation
    # --------------------------------------------------

    def test_pending_domain_can_be_deactivated(self):

        domain = OrganisationDomain.objects.create(
            organisation=self.organisation,
            hostname="pending.lifecycle-example.org",
            domain_type=OrganisationDomain.DomainType.CUSTOM_DOMAIN,
            status=OrganisationDomain.Status.PENDING_VERIFICATION,
            verification_method=OrganisationDomain.VerificationMethod.DNS_TXT,
            verification_token_hash="test-hash",
            verification_expires_at=(
                timezone.now() + timedelta(hours=24)
            ),
        )

        result = self.deactivate_domain(
            user=self.user,
            organisation=self.organisation,
            domain_id=domain.id,
        )

        self.assertEqual(
            result.status,
            OrganisationDomain.Status.DEACTIVATED,
        )

        self.assertFalse(result.is_primary)
        self.assertIsNone(result.verification_token_hash)
        self.assertIsNone(result.verification_expires_at)

    def test_active_secondary_domain_can_be_deactivated(self):

        primary = self.create_domain(
            hostname="lifecycle-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
            verification_method=OrganisationDomain.VerificationMethod.SYSTEM,
            is_primary=True,
        )

        secondary = self.create_domain(
            hostname="secondary-deactivate.lifecycle-example.org",
        )

        result = self.deactivate_domain(
            user=self.user,
            organisation=self.organisation,
            domain_id=secondary.id,
        )

        primary.refresh_from_db()

        self.assertEqual(
            result.status,
            OrganisationDomain.Status.DEACTIVATED,
        )

        self.assertTrue(primary.is_primary)

    def test_platform_subdomain_cannot_be_deactivated(self):

        platform_domain = self.create_domain(
            hostname="lifecycle-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
            verification_method=OrganisationDomain.VerificationMethod.SYSTEM,
        )

        # Keep another active domain so the last-active-domain
        # protection does not mask the platform-domain protection.
        self.create_domain(
            hostname="secondary-platform-deactivate.lifecycle-example.org",
        )

        with self.assertRaises(ValidationError):

            self.deactivate_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=platform_domain.id,
            )

        platform_domain.refresh_from_db()

        self.assertEqual(
            platform_domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

        self.assertFalse(platform_domain.is_primary)

    def test_primary_domain_cannot_be_deactivated(self):

        domain = self.create_domain(
            hostname="primary-deactivate.lifecycle-example.org",
            is_primary=True,
        )

        with self.assertRaises(ValidationError):

            self.deactivate_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=domain.id,
            )

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

        self.assertTrue(domain.is_primary)

    # --------------------------------------------------
    # 5. Tenant isolation
    # --------------------------------------------------

    def test_user_cannot_manage_another_organisations_domain(self):

        domain = self.create_domain(
            hostname="private.lifecycle-example.org",
        )

        other_organisation = Organisation.objects.create(
            legal_name="Other Lifecycle Association Ltd",
            display_name="Other Lifecycle Association",
            slug="other-lifecycle-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        with self.assertRaises(PermissionDenied):

            self.suspend_domain(
                user=self.user,
                organisation=other_organisation,
                domain_id=domain.id,
            )

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

class OrganisationDomainListingServiceTests(TestCase):

    def setUp(self):

        from organisations.domain_services import (
            get_organisation_domains,
        )

        self.get_organisation_domains = get_organisation_domains

        self.user = User.objects.create_user(
            email="domain-listing@example.org",
            password="StrongPass!234",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Domain Listing Association Ltd",
            display_name="Domain Listing Association",
            slug="domain-listing-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.PENDING,
        )

        membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        role = Role.objects.create(
            organisation=self.organisation,
            code="DOMAIN_LISTING_VIEWER",
            name="Domain Listing Viewer",
            scope=Role.Scope.ORGANISATION,
        )

        permission = Permission.objects.get(
            code="organisation.domain.view",
        )

        RolePermission.objects.create(
            role=role,
            permission=permission,
        )

        assign_organisation_role(
            membership=membership,
            role=role,
            assigned_by=self.user,
        )

    def create_domain(
        self,
        *,
        organisation=None,
        hostname,
        is_primary=False,
    ):

        organisation = organisation or self.organisation

        return OrganisationDomain.objects.create(
            organisation=organisation,
            hostname=hostname,
            domain_type=OrganisationDomain.DomainType.CUSTOM_DOMAIN,
            status=OrganisationDomain.Status.ACTIVE,
            verification_method=(
                OrganisationDomain.VerificationMethod.DNS_TXT
            ),
            is_primary=is_primary,
            verified_at=timezone.now(),
        )

    # --------------------------------------------------
    # 1. Successful domain listing
    # --------------------------------------------------

    def test_authorised_user_can_list_organisation_domains(self):

        first_domain = self.create_domain(
            hostname="www.domain-listing-example.org",
        )

        second_domain = self.create_domain(
            hostname="portal.domain-listing-example.org",
        )

        result = self.get_organisation_domains(
            user=self.user,
            organisation=self.organisation,
        )

        self.assertEqual(result.count(), 2)

        returned_ids = {
            domain.id
            for domain in result
        }

        self.assertEqual(
            returned_ids,
            {
                first_domain.id,
                second_domain.id,
            },
        )

    # --------------------------------------------------
    # 2. Primary domain ordering
    # --------------------------------------------------

    def test_primary_domain_is_returned_first(self):

        self.create_domain(
            hostname="secondary.domain-listing-example.org",
        )

        primary_domain = self.create_domain(
            hostname="primary.domain-listing-example.org",
            is_primary=True,
        )

        result = list(
            self.get_organisation_domains(
                user=self.user,
                organisation=self.organisation,
            )
        )

        self.assertGreaterEqual(len(result), 2)

        self.assertEqual(
            result[0].id,
            primary_domain.id,
        )

        self.assertTrue(result[0].is_primary)

    # --------------------------------------------------
    # 3. Permission enforcement
    # --------------------------------------------------

    def test_user_without_view_permission_is_denied(self):

        unauthorised_user = User.objects.create_user(
            email="domain-listing-outsider@example.org",
            password="StrongPass!234",
        )

        with self.assertRaises(PermissionDenied):

            self.get_organisation_domains(
                user=unauthorised_user,
                organisation=self.organisation,
            )

    # --------------------------------------------------
    # 4. Tenant isolation
    # --------------------------------------------------

    def test_domains_are_scoped_to_requested_organisation(self):

        own_domain = self.create_domain(
            hostname="own.domain-listing-example.org",
        )

        other_organisation = Organisation.objects.create(
            legal_name="Other Domain Listing Association Ltd",
            display_name="Other Domain Listing Association",
            slug="other-domain-listing-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        other_domain = self.create_domain(
            organisation=other_organisation,
            hostname="other.domain-listing-example.org",
        )

        result = list(
            self.get_organisation_domains(
                user=self.user,
                organisation=self.organisation,
            )
        )

        returned_ids = {
            domain.id
            for domain in result
        }

        self.assertIn(own_domain.id, returned_ids)
        self.assertNotIn(other_domain.id, returned_ids)

        # The user must also be denied access to the other organisation.
        with self.assertRaises(PermissionDenied):

            self.get_organisation_domains(
                user=self.user,
                organisation=other_organisation,
            )


class OrganisationDomainAPITests(APITestCase):

    def setUp(self):

        self.user = User.objects.create_user(
            email="domain-api-admin@example.org",
            password="StrongPass!234",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Domain API Association Ltd",
            display_name="Domain API Association",
            slug="domain-api-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.PENDING,
        )

        self.grant_permissions(
            user=self.user,
            role_code="DOMAIN_API_MANAGER",
            permission_codes=[
                "organisation.domain.view",
                "organisation.domain.manage",
            ],
        )

        self.authenticate(self.user)

        self.domains_url = reverse(
            "organisation-domains",
            kwargs={
                "organisation_id": self.organisation.id,
            },
        )

    def authenticate(self, user):

        refresh = RefreshToken.for_user(user)

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}"
        )

    def grant_permissions(
        self,
        *,
        user,
        role_code,
        permission_codes,
    ):

        membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        role = Role.objects.create(
            organisation=self.organisation,
            code=role_code,
            name=role_code.replace("_", " ").title(),
            scope=Role.Scope.ORGANISATION,
        )

        for permission_code in permission_codes:

            permission = Permission.objects.get(
                code=permission_code,
            )

            RolePermission.objects.create(
                role=role,
                permission=permission,
            )

        assign_organisation_role(
            membership=membership,
            role=role,
            assigned_by=self.user,
        )

        return membership, role

    def create_domain(
        self,
        *,
        hostname,
        domain_type=OrganisationDomain.DomainType.CUSTOM_DOMAIN,
        status=OrganisationDomain.Status.ACTIVE,
        verification_method=(
            OrganisationDomain.VerificationMethod.DNS_TXT
        ),
        is_primary=False,
        verified=True,
        verification_token_hash=None,
        verification_expires_at=None,
    ):

        return OrganisationDomain.objects.create(
            organisation=self.organisation,
            hostname=hostname,
            domain_type=domain_type,
            status=status,
            verification_method=verification_method,
            is_primary=is_primary,
            verified_at=(
                timezone.now()
                if verified
                else None
            ),
            verification_token_hash=verification_token_hash,
            verification_expires_at=verification_expires_at,
        )

    def get_action_url(self, domain, action):

        return reverse(
            f"organisation-domain-{action}",
            kwargs={
                "organisation_id": self.organisation.id,
                "domain_id": domain.id,
            },
        )

    # --------------------------------------------------
    # 1. Authentication
    # --------------------------------------------------

    def test_unauthenticated_user_cannot_list_domains(self):

        self.client.credentials()

        response = self.client.get(self.domains_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    # --------------------------------------------------
    # 2. Domain listing
    # --------------------------------------------------

    def test_authorised_user_can_list_domains(self):

        domain = self.create_domain(
            hostname="www.domain-api-example.org",
        )

        response = self.client.get(self.domains_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.assertEqual(
            response.data["organisation_id"],
            str(self.organisation.id),
        )

        self.assertEqual(
            len(response.data["domains"]),
            1,
        )

        self.assertEqual(
            response.data["domains"][0]["id"],
            str(domain.id),
        )

    def test_domain_listing_does_not_expose_verification_hash(self):

        domain = self.create_domain(
            hostname="pending.domain-api-example.org",
            status=OrganisationDomain.Status.PENDING_VERIFICATION,
            verified=False,
            verification_token_hash="internal-secret-hash",
            verification_expires_at=(
                timezone.now() + timedelta(hours=24)
            ),
        )

        response = self.client.get(self.domains_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        domain_data = response.data["domains"][0]

        self.assertEqual(
            domain_data["id"],
            str(domain.id),
        )

        self.assertNotIn(
            "verification_token_hash",
            domain_data,
        )

        self.assertNotIn(
            "verification_expires_at",
            domain_data,
        )

        self.assertNotIn(
            "record_value",
            domain_data,
        )

    # --------------------------------------------------
    # 3. Permission enforcement
    # --------------------------------------------------

    def test_user_without_view_permission_is_forbidden(self):

        viewer = User.objects.create_user(
            email="domain-api-viewer@example.org",
            password="StrongPass!234",
        )

        self.grant_permissions(
            user=viewer,
            role_code="DOMAIN_API_VIEWER",
            permission_codes=[],
        )

        self.authenticate(viewer)

        response = self.client.get(self.domains_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------
    # 4. Custom-domain registration
    # --------------------------------------------------

    def test_authorised_user_can_register_custom_domain(self):

        response = self.client.post(
            self.domains_url,
            data={
                "hostname": "www.domain-registration-example.org",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
            response.data,
        )

        self.assertEqual(
            response.data["domain"]["status"],
            OrganisationDomain.Status.PENDING_VERIFICATION,
        )

        self.assertEqual(
            response.data["domain"]["domain_type"],
            OrganisationDomain.DomainType.CUSTOM_DOMAIN,
        )

        verification = response.data["verification"]

        self.assertEqual(
            verification["record_type"],
            "TXT",
        )

        self.assertTrue(
            verification["record_name"].startswith(
                "_mcm-verification."
            )
        )

        self.assertTrue(
            verification["record_value"]
        )

        domain = OrganisationDomain.objects.get(
            pk=response.data["domain"]["id"],
        )

        self.assertIsNotNone(
            domain.verification_token_hash
        )

        self.assertNotEqual(
            domain.verification_token_hash,
            verification["record_value"],
        )

        self.assertNotIn(
            "verification_token_hash",
            response.data["domain"],
        )

    def test_registration_rejects_unsupported_fields(self):

        response = self.client.post(
            self.domains_url,
            data={
                "hostname": "www.invalid-registration-example.org",
                "is_primary": True,
                "status": "ACTIVE",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            OrganisationDomain.objects.filter(
                organisation=self.organisation,
                hostname="www.invalid-registration-example.org",
            ).exists()
        )

    # --------------------------------------------------
    # 5. DNS verification
    # --------------------------------------------------

    @patch(
        "organisations.domain_services.resolve_dns_txt_records"
    )
    def test_authorised_user_can_verify_custom_domain(
        self,
        mock_resolver,
    ):

        from organisations.tokens import hash_token

        raw_token = "test-domain-verification-token"

        domain = self.create_domain(
            hostname="verify.domain-api-example.org",
            status=OrganisationDomain.Status.PENDING_VERIFICATION,
            verified=False,
            verification_token_hash=hash_token(raw_token),
            verification_expires_at=(
                timezone.now() + timedelta(hours=24)
            ),
        )

        mock_resolver.return_value = [raw_token]

        response = self.client.post(
            self.get_action_url(domain, "verify"),
            data={},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

        self.assertIsNotNone(domain.verified_at)

        self.assertIsNone(domain.verification_token_hash)

        self.assertIsNone(domain.verification_expires_at)

        mock_resolver.assert_called_once()

        self.assertNotIn(
            "verification",
            response.data,
        )

    # --------------------------------------------------
    # 6. Primary-domain management
    # --------------------------------------------------

    def test_authorised_user_can_set_primary_domain(self):

        original_primary = self.create_domain(
            hostname="domain-api-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
            verification_method=(
                OrganisationDomain.VerificationMethod.SYSTEM
            ),
            is_primary=True,
        )

        replacement = self.create_domain(
            hostname="www.primary-domain-example.org",
        )

        response = self.client.post(
            self.get_action_url(replacement, "primary"),
            data={},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        original_primary.refresh_from_db()
        replacement.refresh_from_db()

        self.assertFalse(original_primary.is_primary)

        self.assertTrue(replacement.is_primary)

        self.assertEqual(
            response.data["domain"]["id"],
            str(replacement.id),
        )

    # --------------------------------------------------
    # 7. Suspension
    # --------------------------------------------------

    def test_authorised_user_can_suspend_secondary_domain(self):

        self.create_domain(
            hostname="domain-api-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
            verification_method=(
                OrganisationDomain.VerificationMethod.SYSTEM
            ),
            is_primary=True,
        )

        secondary = self.create_domain(
            hostname="secondary-suspend.domain-api-example.org",
        )

        response = self.client.post(
            self.get_action_url(secondary, "suspend"),
            data={},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        secondary.refresh_from_db()

        self.assertEqual(
            secondary.status,
            OrganisationDomain.Status.SUSPENDED,
        )

    # --------------------------------------------------
    # 8. Reactivation
    # --------------------------------------------------

    def test_authorised_user_can_reactivate_suspended_domain(self):

        self.create_domain(
            hostname="domain-api-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
            verification_method=(
                OrganisationDomain.VerificationMethod.SYSTEM
            ),
            is_primary=True,
        )

        suspended_domain = self.create_domain(
            hostname="reactivate.domain-api-example.org",
            status=OrganisationDomain.Status.SUSPENDED,
        )

        response = self.client.post(
            self.get_action_url(suspended_domain, "reactivate"),
            data={},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        suspended_domain.refresh_from_db()

        self.assertEqual(
            suspended_domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

    # --------------------------------------------------
    # 9. Deactivation
    # --------------------------------------------------

    def test_authorised_user_can_deactivate_pending_domain(self):

        pending_domain = self.create_domain(
            hostname="deactivate.domain-api-example.org",
            status=OrganisationDomain.Status.PENDING_VERIFICATION,
            verified=False,
            verification_token_hash="pending-token-hash",
            verification_expires_at=(
                timezone.now() + timedelta(hours=24)
            ),
        )

        response = self.client.post(
            self.get_action_url(pending_domain, "deactivate"),
            data={},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        pending_domain.refresh_from_db()

        self.assertEqual(
            pending_domain.status,
            OrganisationDomain.Status.DEACTIVATED,
        )

        self.assertIsNone(
            pending_domain.verification_token_hash
        )

        self.assertIsNone(
            pending_domain.verification_expires_at
        )

    # --------------------------------------------------
    # 10. Tenant isolation
    # --------------------------------------------------

    def test_user_cannot_list_another_organisations_domains(self):

        other_organisation = Organisation.objects.create(
            legal_name="Other Domain API Association Ltd",
            display_name="Other Domain API Association",
            slug="other-domain-api-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        other_url = reverse(
            "organisation-domains",
            kwargs={
                "organisation_id": other_organisation.id,
            },
        )

        response = self.client.get(other_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    # --------------------------------------------------
    # 11. Resource handling
    # --------------------------------------------------

    def test_unknown_organisation_returns_404(self):

        missing_url = reverse(
            "organisation-domains",
            kwargs={
                "organisation_id": (
                    "12345678-1234-5678-1234-567812345678"
                ),
            },
        )

        response = self.client.get(missing_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    # --------------------------------------------------
    # 12. Action payload validation
    # --------------------------------------------------

    def test_lifecycle_action_rejects_request_body(self):

        domain = self.create_domain(
            hostname="body-check.domain-api-example.org",
            status=OrganisationDomain.Status.SUSPENDED,
        )

        response = self.client.post(
            self.get_action_url(domain, "reactivate"),
            data={
                "status": "ACTIVE",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.SUSPENDED,
        )

class OrganisationDomainServiceTests(TestCase):

    def setUp(self):

        from organisations.domain_services import (
            register_custom_domain,
            verify_custom_domain,
        )

        from organisations.tokens import hash_token

        self.register_custom_domain = register_custom_domain
        self.verify_custom_domain = verify_custom_domain
        self.hash_token = hash_token

        self.user = User.objects.create_user(
            email="domain-service-admin@example.org",
            password="StrongPass!234",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Domain Service Association Ltd",
            display_name="Domain Service Association",
            slug="domain-service-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.PENDING,
        )

        membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        role = Role.objects.create(
            organisation=self.organisation,
            code="DOMAIN_SERVICE_MANAGER",
            name="Domain Service Manager",
            scope=Role.Scope.ORGANISATION,
        )

        for permission_code in [
            "organisation.domain.view",
            "organisation.domain.manage",
        ]:

            permission = Permission.objects.get(
                code=permission_code,
            )

            RolePermission.objects.create(
                role=role,
                permission=permission,
            )

        assign_organisation_role(
            membership=membership,
            role=role,
            assigned_by=self.user,
        )

    def create_pending_domain(
        self,
        *,
        hostname,
        raw_token="existing-verification-token",
        expires_at=None,
        organisation=None,
    ):

        return OrganisationDomain.objects.create(
            organisation=organisation or self.organisation,
            hostname=hostname,
            domain_type=OrganisationDomain.DomainType.CUSTOM_DOMAIN,
            status=OrganisationDomain.Status.PENDING_VERIFICATION,
            verification_method=(
                OrganisationDomain.VerificationMethod.DNS_TXT
            ),
            is_primary=False,
            verification_token_hash=self.hash_token(raw_token),
            verification_expires_at=(
                expires_at
                or timezone.now() + timedelta(hours=24)
            ),
        )

    # --------------------------------------------------
    # 1. Custom-domain registration
    # --------------------------------------------------

    def test_custom_domain_registration_creates_verification_challenge(self):

        raw_token = "new-custom-domain-verification-token"

        with patch(
            "organisations.domain_services.generate_raw_token",
            return_value=raw_token,
        ):

            result = self.register_custom_domain(
                user=self.user,
                organisation=self.organisation,
                hostname="WWW.Domain-Service-Example.ORG.",
            )

        domain = result["domain"]
        verification = result["verification"]

        self.assertEqual(
            domain.hostname,
            "www.domain-service-example.org",
        )

        self.assertEqual(
            domain.domain_type,
            OrganisationDomain.DomainType.CUSTOM_DOMAIN,
        )

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.PENDING_VERIFICATION,
        )

        self.assertEqual(
            domain.verification_method,
            OrganisationDomain.VerificationMethod.DNS_TXT,
        )

        self.assertFalse(domain.is_primary)

        self.assertEqual(
            domain.verification_token_hash,
            self.hash_token(raw_token),
        )

        self.assertNotEqual(
            domain.verification_token_hash,
            raw_token,
        )

        self.assertEqual(
            verification["record_type"],
            "TXT",
        )

        self.assertEqual(
            verification["record_name"],
            "_mcm-verification.www.domain-service-example.org",
        )

        self.assertEqual(
            verification["record_value"],
            raw_token,
        )

        self.assertGreater(
            verification["expires_at"],
            timezone.now(),
        )

    # --------------------------------------------------
    # 2. Permission enforcement
    # --------------------------------------------------

    def test_user_without_domain_manage_permission_is_denied(self):

        outsider = User.objects.create_user(
            email="domain-service-outsider@example.org",
            password="StrongPass!234",
        )

        with self.assertRaises(PermissionDenied):

            self.register_custom_domain(
                user=outsider,
                organisation=self.organisation,
                hostname="denied.domain-service-example.org",
            )

        self.assertFalse(
            OrganisationDomain.objects.filter(
                hostname="denied.domain-service-example.org",
            ).exists()
        )

    # --------------------------------------------------
    # 3. Duplicate hostname protection
    # --------------------------------------------------

    def test_duplicate_hostname_registration_is_rejected(self):

        self.create_pending_domain(
            hostname="duplicate.domain-service-example.org",
        )

        with self.assertRaises(ValidationError):

            self.register_custom_domain(
                user=self.user,
                organisation=self.organisation,
                hostname="duplicate.domain-service-example.org",
            )

        self.assertEqual(
            OrganisationDomain.objects.filter(
                hostname="duplicate.domain-service-example.org",
            ).count(),
            1,
        )

    # --------------------------------------------------
    # 4. Platform hostname protection
    # --------------------------------------------------

    @override_settings(MCM_PLATFORM_BASE_DOMAIN="mcm.test")
    def test_custom_domain_under_platform_base_domain_is_rejected(self):

        with self.assertRaises(ValidationError):

            self.register_custom_domain(
                user=self.user,
                organisation=self.organisation,
                hostname="association.mcm.test",
            )

        self.assertFalse(
            OrganisationDomain.objects.filter(
                hostname="association.mcm.test",
            ).exists()
        )

    # --------------------------------------------------
    # 5. Successful DNS verification
    # --------------------------------------------------

    @patch(
        "organisations.domain_services.resolve_dns_txt_records"
    )
    def test_valid_dns_txt_record_activates_custom_domain(
        self,
        mock_resolver,
    ):

        raw_token = "valid-dns-verification-token"

        domain = self.create_pending_domain(
            hostname="verify.domain-service-example.org",
            raw_token=raw_token,
        )

        mock_resolver.return_value = [raw_token]

        result = self.verify_custom_domain(
            user=self.user,
            organisation=self.organisation,
            domain_id=domain.id,
        )

        domain.refresh_from_db()

        self.assertEqual(
            result.id,
            domain.id,
        )

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

        self.assertIsNotNone(domain.verified_at)

        self.assertTrue(domain.is_verified)

        self.assertIsNone(
            domain.verification_token_hash
        )

        self.assertIsNone(
            domain.verification_expires_at
        )

        mock_resolver.assert_called_once_with(
            "_mcm-verification.verify.domain-service-example.org",
        )

    # --------------------------------------------------
    # 6. Invalid DNS TXT verification
    # --------------------------------------------------

    @patch(
        "organisations.domain_services.resolve_dns_txt_records"
    )
    def test_invalid_dns_txt_record_is_rejected(
        self,
        mock_resolver,
    ):

        domain = self.create_pending_domain(
            hostname="invalid-dns.domain-service-example.org",
        )

        original_hash = domain.verification_token_hash

        mock_resolver.return_value = [
            "incorrect-verification-token",
        ]

        with self.assertRaises(ValidationError):

            self.verify_custom_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=domain.id,
            )

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.PENDING_VERIFICATION,
        )

        self.assertEqual(
            domain.verification_token_hash,
            original_hash,
        )

        self.assertIsNone(domain.verified_at)

    # --------------------------------------------------
    # 7. Expired verification challenge
    # --------------------------------------------------

    @patch(
        "organisations.domain_services.resolve_dns_txt_records"
    )
    def test_expired_verification_challenge_is_rejected(
        self,
        mock_resolver,
    ):

        domain = self.create_pending_domain(
            hostname="expired.domain-service-example.org",
            expires_at=timezone.now() - timedelta(minutes=5),
        )

        with self.assertRaises(ValidationError):

            self.verify_custom_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=domain.id,
            )

        mock_resolver.assert_not_called()

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.PENDING_VERIFICATION,
        )

    # --------------------------------------------------
    # 8. Cross-organisation verification protection
    # --------------------------------------------------

    def test_user_cannot_verify_another_organisations_domain(self):

        other_organisation = Organisation.objects.create(
            legal_name="Other Domain Service Association Ltd",
            display_name="Other Domain Service Association",
            slug="other-domain-service-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        other_domain = self.create_pending_domain(
            hostname="private.other-domain-service-example.org",
            organisation=other_organisation,
        )

        with self.assertRaises(PermissionDenied):

            self.verify_custom_domain(
                user=self.user,
                organisation=other_organisation,
                domain_id=other_domain.id,
            )

        other_domain.refresh_from_db()

        self.assertEqual(
            other_domain.status,
            OrganisationDomain.Status.PENDING_VERIFICATION,
        )

    # --------------------------------------------------
    # 9. Repeated verification protection
    # --------------------------------------------------

    @patch(
        "organisations.domain_services.resolve_dns_txt_records"
    )
    def test_already_verified_domain_cannot_be_verified_again(
        self,
        mock_resolver,
    ):

        raw_token = "single-use-verification-token"

        domain = self.create_pending_domain(
            hostname="repeat.domain-service-example.org",
            raw_token=raw_token,
        )

        mock_resolver.return_value = [raw_token]

        self.verify_custom_domain(
            user=self.user,
            organisation=self.organisation,
            domain_id=domain.id,
        )

        with self.assertRaises(ValidationError):

            self.verify_custom_domain(
                user=self.user,
                organisation=self.organisation,
                domain_id=domain.id,
            )

        mock_resolver.assert_called_once()

        domain.refresh_from_db()

        self.assertEqual(
            domain.status,
            OrganisationDomain.Status.ACTIVE,
        )

        self.assertIsNone(
            domain.verification_token_hash,
        )


class OrganisationDomainResolutionServiceTests(TestCase):

    def setUp(self):

        from organisations.domain_services import resolve_public_domain

        self.resolve_public_domain = resolve_public_domain

        self.organisation = Organisation.objects.create(
            legal_name="Resolution Association Ltd",
            display_name="Resolution Association",
            slug="resolution-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

    def create_domain(
        self,
        *,
        hostname,
        organisation=None,
        domain_status=OrganisationDomain.Status.ACTIVE,
        verified=True,
    ):

        return OrganisationDomain.objects.create(
            organisation=organisation or self.organisation,
            hostname=hostname,
            domain_type=OrganisationDomain.DomainType.CUSTOM_DOMAIN,
            status=domain_status,
            verification_method=(
                OrganisationDomain.VerificationMethod.DNS_TXT
            ),
            is_primary=False,
            verified_at=(
                timezone.now()
                if verified
                else None
            ),
        )

    # --------------------------------------------------
    # 1. Successful resolution
    # --------------------------------------------------

    def test_active_verified_domain_of_active_organisation_resolves(self):

        domain = self.create_domain(
            hostname="www.resolution-example.org",
        )

        result = self.resolve_public_domain(
            hostname="WWW.Resolution-Example.ORG.",
        )

        self.assertIsNotNone(result)

        self.assertEqual(result.id, domain.id)

        self.assertEqual(
            result.organisation_id,
            self.organisation.id,
        )

    # --------------------------------------------------
    # 2. Verification and domain status
    # --------------------------------------------------

    def test_pending_unverified_domain_does_not_resolve(self):

        self.create_domain(
            hostname="pending.resolution-example.org",
            domain_status=(
                OrganisationDomain.Status.PENDING_VERIFICATION
            ),
            verified=False,
        )

        result = self.resolve_public_domain(
            hostname="pending.resolution-example.org",
        )

        self.assertIsNone(result)

    # --------------------------------------------------
    # 3. Suspended and deactivated domains
    # --------------------------------------------------

    def test_suspended_and_deactivated_domains_do_not_resolve(self):

        for domain_status, hostname in [
            (
                OrganisationDomain.Status.SUSPENDED,
                "suspended.resolution-example.org",
            ),
            (
                OrganisationDomain.Status.DEACTIVATED,
                "deactivated.resolution-example.org",
            ),
        ]:

            with self.subTest(status=domain_status):

                self.create_domain(
                    hostname=hostname,
                    domain_status=domain_status,
                    verified=True,
                )

                result = self.resolve_public_domain(
                    hostname=hostname,
                )

                self.assertIsNone(result)

    # --------------------------------------------------
    # 4. Organisation status
    # --------------------------------------------------

    def test_non_active_organisation_domains_do_not_resolve(self):

        for organisation_status in [
            Organisation.Status.PENDING,
            Organisation.Status.SUSPENDED,
            Organisation.Status.CLOSED,
        ]:

            with self.subTest(status=organisation_status):

                organisation = Organisation.objects.create(
                    legal_name=f"{organisation_status} Resolution Ltd",
                    display_name=f"{organisation_status} Resolution",
                    slug=f"resolution-{organisation_status.lower()}",
                    organisation_type=(
                        Organisation.OrganisationType.ASSOCIATION
                    ),
                    default_currency="GBP",
                    status=organisation_status,
                )

                self.create_domain(
                    hostname=f"{organisation_status.lower()}.resolution-example.org",
                    organisation=organisation,
                    verified=True,
                )

                result = self.resolve_public_domain(
                    hostname=f"{organisation_status.lower()}.resolution-example.org",
                )

                self.assertIsNone(result)

    # --------------------------------------------------
    # 5. Invalid and unknown hostnames
    # --------------------------------------------------

    def test_invalid_and_unknown_hostnames_do_not_resolve(self):

        invalid_hostnames = [
            "",
            "not-a-valid-hostname",
            "https://resolution-example.org",
            "resolution example.org",
        ]

        for hostname in invalid_hostnames:

            with self.subTest(hostname=hostname):

                result = self.resolve_public_domain(
                    hostname=hostname,
                )

                self.assertIsNone(result)

        unknown_result = self.resolve_public_domain(
            hostname="unknown.resolution-example.org",
        )

        self.assertIsNone(unknown_result)


class OrganisationDomainResolutionAPITests(APITestCase):

    def setUp(self):

        self.organisation = Organisation.objects.create(
            legal_name="Public Resolution Association Ltd",
            display_name="Public Resolution Association",
            slug="public-resolution-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        self.resolution_url = reverse(
            "public-tenant-domain-resolution",
        )

        # Explicitly ensure the request is anonymous.
        self.client.credentials()

    def create_domain(
        self,
        *,
        hostname,
        organisation=None,
        domain_type=OrganisationDomain.DomainType.CUSTOM_DOMAIN,
        domain_status=OrganisationDomain.Status.ACTIVE,
        verified=True,
        verification_token_hash=None,
        verification_expires_at=None,
    ):

        organisation = organisation or self.organisation

        verification_method = (
            OrganisationDomain.VerificationMethod.SYSTEM
            if domain_type == OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN
            else OrganisationDomain.VerificationMethod.DNS_TXT
        )

        return OrganisationDomain.objects.create(
            organisation=organisation,
            hostname=hostname,
            domain_type=domain_type,
            status=domain_status,
            verification_method=verification_method,
            is_primary=False,
            verified_at=(
                timezone.now()
                if verified
                else None
            ),
            verification_token_hash=verification_token_hash,
            verification_expires_at=verification_expires_at,
        )

    def resolve(self, hostname, **extra):

        return self.client.post(
            self.resolution_url,
            data={
                "hostname": hostname,
            },
            format="json",
            **extra,
        )

    # --------------------------------------------------
    # 1. Anonymous public access
    # --------------------------------------------------

    def test_anonymous_visitor_can_resolve_active_platform_subdomain(self):

        domain = self.create_domain(
            hostname="public-resolution-association.mcm.test",
            domain_type=OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
        )

        response = self.resolve(
            "PUBLIC-RESOLUTION-ASSOCIATION.MCM.TEST.",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.assertEqual(
            response.data["organisation"]["id"],
            str(self.organisation.id),
        )

        self.assertEqual(
            response.data["organisation"]["slug"],
            self.organisation.slug,
        )

        self.assertEqual(
            response.data["organisation"]["display_name"],
            self.organisation.display_name,
        )

        self.assertEqual(
            response.data["domain"]["hostname"],
            domain.hostname,
        )

        self.assertEqual(
            response.data["domain"]["domain_type"],
            OrganisationDomain.DomainType.PLATFORM_SUBDOMAIN,
        )

    # --------------------------------------------------
    # 2. Custom-domain resolution
    # --------------------------------------------------

    def test_anonymous_visitor_can_resolve_verified_custom_domain(self):

        domain = self.create_domain(
            hostname="www.public-resolution-example.org",
        )

        response = self.resolve(
            domain.hostname,
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.assertEqual(
            response.data["domain"]["hostname"],
            domain.hostname,
        )

        self.assertEqual(
            response.data["domain"]["domain_type"],
            OrganisationDomain.DomainType.CUSTOM_DOMAIN,
        )

    # --------------------------------------------------
    # 3. Explicit hostname security
    # --------------------------------------------------

    def test_resolution_uses_explicit_hostname_not_forwarded_host(self):

        domain = self.create_domain(
            hostname="trusted.public-resolution-example.org",
        )

        response = self.resolve(
            domain.hostname,
            HTTP_X_FORWARDED_HOST="attacker.example.org",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.assertEqual(
            response.data["domain"]["hostname"],
            domain.hostname,
        )

    # --------------------------------------------------
    # 4. Domain eligibility
    # --------------------------------------------------

    def test_pending_suspended_and_deactivated_domains_do_not_resolve(self):

        test_domains = [
            (
                "pending.public-resolution-example.org",
                OrganisationDomain.Status.PENDING_VERIFICATION,
                False,
            ),
            (
                "suspended.public-resolution-example.org",
                OrganisationDomain.Status.SUSPENDED,
                True,
            ),
            (
                "deactivated.public-resolution-example.org",
                OrganisationDomain.Status.DEACTIVATED,
                True,
            ),
        ]

        for hostname, domain_status, verified in test_domains:

            with self.subTest(status=domain_status):

                self.create_domain(
                    hostname=hostname,
                    domain_status=domain_status,
                    verified=verified,
                )

                response = self.resolve(hostname)

                self.assertEqual(
                    response.status_code,
                    status.HTTP_404_NOT_FOUND,
                    response.data,
                )

                self.assertEqual(
                    str(response.data["detail"]),
                    "Tenant not found.",
                )

    # --------------------------------------------------
    # 5. Organisation eligibility
    # --------------------------------------------------

    def test_non_active_organisations_do_not_resolve(self):

        test_statuses = [
            Organisation.Status.PENDING,
            Organisation.Status.SUSPENDED,
            Organisation.Status.CLOSED,
        ]

        for organisation_status in test_statuses:

            with self.subTest(status=organisation_status):

                organisation = Organisation.objects.create(
                    legal_name=(
                        f"{organisation_status} Public Resolution Ltd"
                    ),
                    display_name=(
                        f"{organisation_status} Public Resolution"
                    ),
                    slug=(
                        f"public-resolution-{organisation_status.lower()}"
                    ),
                    organisation_type=(
                        Organisation.OrganisationType.ASSOCIATION
                    ),
                    default_currency="GBP",
                    status=organisation_status,
                )

                hostname = (
                    f"{organisation_status.lower()}"
                    ".public-resolution-example.org"
                )

                self.create_domain(
                    hostname=hostname,
                    organisation=organisation,
                    verified=True,
                )

                response = self.resolve(hostname)

                self.assertEqual(
                    response.status_code,
                    status.HTTP_404_NOT_FOUND,
                    response.data,
                )

                self.assertEqual(
                    str(response.data["detail"]),
                    "Tenant not found.",
                )

    # --------------------------------------------------
    # 6. Unknown and invalid hostnames
    # --------------------------------------------------

    def test_unknown_and_invalid_hostnames_return_same_not_found_response(self):

        unknown_response = self.resolve(
            "unknown.public-resolution-example.org",
        )

        invalid_response = self.resolve(
            "https://public-resolution-example.org",
        )

        self.assertEqual(
            unknown_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            invalid_response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        self.assertEqual(
            str(unknown_response.data["detail"]),
            str(invalid_response.data["detail"]),
        )

        self.assertEqual(
            str(unknown_response.data["detail"]),
            "Tenant not found.",
        )

    # --------------------------------------------------
    # 7. Request validation
    # --------------------------------------------------

    def test_missing_hostname_returns_bad_request(self):

        response = self.client.post(
            self.resolution_url,
            data={},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_unsupported_request_fields_are_rejected(self):

        response = self.client.post(
            self.resolution_url,
            data={
                "hostname": "public-resolution-association.mcm.test",
                "organisation_id": str(self.organisation.id),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    # --------------------------------------------------
    # 8. Response security
    # --------------------------------------------------

    def test_resolution_response_does_not_expose_internal_fields(self):

        domain = self.create_domain(
            hostname="secure.public-resolution-example.org",
            verification_token_hash="internal-verification-hash",
            verification_expires_at=(
                timezone.now() + timedelta(hours=24)
            ),
        )

        response = self.resolve(domain.hostname)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        domain_data = response.data["domain"]

        self.assertEqual(
            set(domain_data.keys()),
            {
                "hostname",
                "domain_type",
            },
        )

        self.assertNotIn(
            "verification_token_hash",
            domain_data,
        )

        self.assertNotIn(
            "verification_expires_at",
            domain_data,
        )

        self.assertNotIn(
            "verification_method",
            domain_data,
        )

        organisation_data = response.data["organisation"]

        self.assertEqual(
            set(organisation_data.keys()),
            {
                "id",
                "slug",
                "display_name",
            },
        )

        self.assertNotIn(
            "status",
            organisation_data,
        )

class OrganisationDomainAdminTests(TestCase):

    def setUp(self):

        self.user = User.objects.create_user(
            email="domain-platform-admin@example.org",
            password="StrongPass!234",
        )

        self.user.is_staff = True
        self.user.is_superuser = True

        self.user.save(
            update_fields=["is_staff", "is_superuser"]
        )

        self.factory = RequestFactory()

        self.request = self.factory.get(
            "/admin/organisations/organisationdomain/"
        )

        self.request.user = self.user

        self.model_admin = OrganisationDomainAdmin(
            OrganisationDomain,
            AdminSite(),
        )

    # --------------------------------------------------
    # 1. Read access
    # --------------------------------------------------

    def test_authorised_platform_staff_can_view_domains(self):

        self.assertTrue(
            self.model_admin.has_view_permission(
                self.request
            )
        )

    # --------------------------------------------------
    # 2. Direct mutation restrictions
    # --------------------------------------------------

    def test_admin_cannot_add_domains_directly(self):

        self.assertFalse(
            self.model_admin.has_add_permission(
                self.request
            )
        )

    def test_admin_cannot_change_domains_directly(self):

        self.assertFalse(
            self.model_admin.has_change_permission(
                self.request
            )
        )

    def test_admin_cannot_delete_domains(self):

        self.assertFalse(
            self.model_admin.has_delete_permission(
                self.request
            )
        )

    # --------------------------------------------------
    # 3. Read-only fields and secret protection
    # --------------------------------------------------

    def test_all_displayed_domain_fields_are_read_only(self):

        readonly_fields = set(
            self.model_admin.get_readonly_fields(
                self.request
            )
        )

        self.assertEqual(
            readonly_fields,
            set(self.model_admin.fields),
        )

    def test_verification_hash_is_not_exposed(self):

        displayed_fields = set(
            self.model_admin.fields
        )

        self.assertNotIn(
            "verification_token_hash",
            displayed_fields,
        )

        self.assertNotIn(
            "verification_token_hash",
            self.model_admin.readonly_fields,
        )

    # --------------------------------------------------
    # 4. Bulk action restrictions
    # --------------------------------------------------

    def test_bulk_admin_actions_are_disabled(self):

        self.assertIsNone(
            self.model_admin.actions
        )

        self.assertEqual(
            self.model_admin.get_actions(
                self.request
            ),
            {},
        )
class OrganisationInvitationServiceTests(TestCase):

    def setUp(self):
        self.invited_by = User.objects.create_user(
            email="platform-admin@example.org",
            password="StrongPass!234",
        )

        self.invited_user = User.objects.create_user(
            email="organisation-admin@example.org",
            password="StrongPass!234",
        )

        self.member_user = User.objects.create_user(
            email="ordinary-member@example.org",
            password="StrongPass!234",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Invitation Test Association Ltd",
            display_name="Invitation Test Association",
            slug="invitation-test-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        # Provision platform organisation-creation permission.
        platform_permission = Permission.objects.get(
            code="organisation.create"
        )

        platform_role = Role.objects.create(
            organisation=None,
            code="TEST_PLATFORM_ORGANISATION_CREATOR",
            name="Test Platform Organisation Creator",
            scope=Role.Scope.PLATFORM,
            is_active=True,
        )

        RolePermission.objects.create(
            role=platform_role,
            permission=platform_permission,
        )

        assign_platform_role(
            user=self.invited_by,
            role=platform_role,
        )

        # Provision the organisation administrator role.
        self.admin_role = ensure_organisation_admin_role(
            organisation=self.organisation
        )

        # Give the platform administrator an active organisation
        # administrator membership for member-invitation tests.
        self.admin_membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.invited_by,
            status=OrganisationMembership.Status.ACTIVE,
        )

        assign_organisation_role(
            membership=self.admin_membership,
            role=self.admin_role,
            assigned_by=self.invited_by,
        )

        # Create a restricted member role.
        self.member_role = Role.objects.create(
            organisation=self.organisation,
            code="TEST_ORGANISATION_MEMBER",
            name="Test Organisation Member",
            scope=Role.Scope.ORGANISATION,
            is_active=True,
        )

        member_permission = Permission.objects.get(
            code="organisation.members.view"
        )

        RolePermission.objects.create(
            role=self.member_role,
            permission=member_permission,
        )

    def create_invitation(self, email=None):
        return create_initial_admin_invitation(
            organisation=self.organisation,
            email=email or self.invited_user.email,
            invited_by=self.invited_by,
        )

    def create_member_invitation(self, email=None):
        return create_member_invitation(
            organisation=self.organisation,
            email=email or self.member_user.email,
            role=self.member_role,
            invited_by=self.invited_by,
        )

    def test_active_organisation_can_issue_invitation(self):
        result = self.create_invitation()

        invitation = result["invitation"]

        self.assertEqual(
            invitation.status,
            Invitation.Status.PENDING,
        )

        self.assertEqual(
            invitation.email,
            self.invited_user.email,
        )

        self.assertIsNotNone(invitation.expires_at)

        self.assertTrue(result["raw_token"])

    def test_only_token_hash_is_stored(self):
        result = self.create_invitation()

        invitation = result["invitation"]

        self.assertNotEqual(
            invitation.token_hash,
            result["raw_token"],
        )

        self.assertEqual(
            Invitation.objects.filter(
                token_hash=invitation.token_hash
            ).count(),
            1,
        )

    def test_valid_invitation_can_be_validated(self):
        result = self.create_invitation()

        invitation = validate_organisation_invitation(
            raw_token=result["raw_token"],
        )

        self.assertEqual(
            invitation.pk,
            result["invitation"].pk,
        )

    def test_invalid_token_is_rejected(self):
        with self.assertRaises(ValidationError):
            validate_organisation_invitation(
                raw_token="invalid-token",
            )

    def test_expired_invitation_is_marked_expired(self):
        result = self.create_invitation()

        invitation = result["invitation"]

        Invitation.objects.filter(
            pk=invitation.pk
        ).update(
            expires_at=timezone.now() - timedelta(hours=1)
        )

        with self.assertRaises(ValidationError):
            validate_organisation_invitation(
                raw_token=result["raw_token"],
            )

        invitation.refresh_from_db()

        self.assertEqual(
            invitation.status,
            Invitation.Status.EXPIRED,
        )

    def test_different_email_cannot_accept_invitation(self):
        result = self.create_invitation()

        unrelated_user = User.objects.create_user(
            email="unrelated-user@example.org",
            password="StrongPass!234",
        )

        with self.assertRaises(ValidationError):
            accept_organisation_invitation(
                raw_token=result["raw_token"],
                user=unrelated_user,
            )

        self.assertFalse(
            OrganisationMembership.objects.filter(
                organisation=self.organisation,
                user=unrelated_user,
            ).exists()
        )

    def test_invitation_acceptance_activates_membership(self):
        result = self.create_invitation()

        acceptance = accept_organisation_invitation(
            raw_token=result["raw_token"],
            user=self.invited_user,
        )

        membership = acceptance["membership"]

        self.assertEqual(
            membership.status,
            OrganisationMembership.Status.ACTIVE,
        )

        self.assertIsNotNone(membership.joined_at)

        self.assertTrue(
            acceptance["created_membership"]
        )

        invitation = result["invitation"]
        invitation.refresh_from_db()

        self.assertEqual(
            invitation.status,
            Invitation.Status.ACCEPTED,
        )

        self.assertIsNotNone(invitation.accepted_at)

    def test_acceptance_assigns_organisation_admin_role(self):
        result = self.create_invitation()

        acceptance = accept_organisation_invitation(
            raw_token=result["raw_token"],
            user=self.invited_user,
        )

        membership = acceptance["membership"]

        self.assertTrue(
            OrganisationMembershipRole.objects.filter(
                organisation_membership=membership,
                role__code="ORGANISATION_ADMIN",
                role__organisation=self.organisation,
           ).exists()
)

    def test_invitation_cannot_be_accepted_twice(self):
        result = self.create_invitation()

        accept_organisation_invitation(
            raw_token=result["raw_token"],
            user=self.invited_user,
        )

        with self.assertRaises(ValidationError):
            accept_organisation_invitation(
                raw_token=result["raw_token"],
                user=self.invited_user,
            )

    def test_inactive_organisation_cannot_receive_invitation(self):
        self.organisation.status = Organisation.Status.SUSPENDED
        self.organisation.save(update_fields=["status", "updated_at"])

        with self.assertRaises(ValidationError):
            self.create_invitation()
    def test_organisation_admin_can_invite_ordinary_member(self):
        result = self.create_member_invitation()

        invitation = result["invitation"]

        self.assertEqual(
            invitation.status,
            Invitation.Status.PENDING,
        )

        self.assertEqual(
            invitation.role,
            self.member_role,
        )

        self.assertEqual(
            invitation.email,
            self.member_user.email,
        )

    def test_member_invitation_assigns_selected_role_only(self):
        result = self.create_member_invitation()

        acceptance = accept_organisation_invitation(
            raw_token=result["raw_token"],
            user=self.member_user,
        )

        membership = acceptance["membership"]

        self.assertTrue(
            OrganisationMembershipRole.objects.filter(
                organisation_membership=membership,
                role=self.member_role,
            ).exists()
        )

        self.assertFalse(
            OrganisationMembershipRole.objects.filter(
                organisation_membership=membership,
                role__code="ORGANISATION_ADMIN",
            ).exists()
        )

    def test_user_without_members_manage_permission_cannot_invite(self):
        with self.assertRaises(ValidationError):
            create_member_invitation(
                organisation=self.organisation,
                email=self.member_user.email,
                role=self.member_role,
                invited_by=self.member_user,
            )

    def test_non_admin_cannot_invite_another_administrator(self):
        manager = User.objects.create_user(
            email="member-manager@example.org",
            password="StrongPass!234",
        )

        membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=manager,
            status=OrganisationMembership.Status.ACTIVE,
        )

        manager_role = Role.objects.create(
            organisation=self.organisation,
            code="TEST_MEMBER_MANAGER",
            name="Test Member Manager",
            scope=Role.Scope.ORGANISATION,
            is_active=True,
        )

        manage_permission = Permission.objects.get(
            code="organisation.members.manage"
        )

        RolePermission.objects.create(
            role=manager_role,
            permission=manage_permission,
        )

        assign_organisation_role(
            membership=membership,
            role=manager_role,
            assigned_by=self.invited_by,
        )

        with self.assertRaises(ValidationError):
            create_member_invitation(
                organisation=self.organisation,
                email="new-admin@example.org",
                role=self.admin_role,
                invited_by=manager,
            )

    def test_invitation_creation_records_created_event(self):
        result = self.create_invitation()
        invitation = result["invitation"]

        event = InvitationEvent.objects.get(
            invitation=invitation,
            event_type=InvitationEvent.EventType.CREATED,
        )

        self.assertEqual(event.organisation, self.organisation)
        self.assertEqual(event.performed_by, self.invited_by)
        self.assertEqual(event.metadata, {})

    def test_invitation_acceptance_records_accepted_event(self):
        result = self.create_invitation()
        invitation = result["invitation"]

        acceptance = accept_organisation_invitation(
            raw_token=result["raw_token"],
            user=self.invited_user,
        )

        event = InvitationEvent.objects.get(
            invitation=invitation,
            event_type=InvitationEvent.EventType.ACCEPTED,
        )

        self.assertEqual(event.performed_by, self.invited_user)
        self.assertEqual(
            event.metadata["membership_id"],
            str(acceptance["membership"].pk),
        )
        self.assertTrue(event.metadata["created_membership"])

    def test_revocation_records_event_and_invalidates_token(self):
        result = self.create_invitation()
        invitation = result["invitation"]

        revoked_invitation = revoke_organisation_invitation(
            organisation=self.organisation,
            invitation_id=invitation.pk,
            revoked_by=self.invited_by,
        )

        invitation.refresh_from_db()

        self.assertEqual(
            invitation.status,
            Invitation.Status.REVOKED,
        )

        self.assertEqual(revoked_invitation.pk, invitation.pk)

        event = InvitationEvent.objects.get(
            invitation=invitation,
            event_type=InvitationEvent.EventType.REVOKED,
        )

        self.assertEqual(event.performed_by, self.invited_by)

        with self.assertRaises(ValidationError):
            validate_organisation_invitation(
                raw_token=result["raw_token"],
            )

    def test_revoking_expired_invitation_records_expiry_event(self):
        result = self.create_invitation()
        invitation = result["invitation"]

        Invitation.objects.filter(
            pk=invitation.pk
        ).update(
            expires_at=timezone.now() - timedelta(hours=1)
        )

        revoke_organisation_invitation(
            organisation=self.organisation,
            invitation_id=invitation.pk,
            revoked_by=self.invited_by,
        )

        invitation.refresh_from_db()

        self.assertEqual(
            invitation.status,
            Invitation.Status.EXPIRED,
        )

        event = InvitationEvent.objects.get(
            invitation=invitation,
            event_type=InvitationEvent.EventType.EXPIRED,
        )

        self.assertEqual(event.performed_by, self.invited_by)

    def test_resend_creates_new_invitation_and_preserves_history(self):
        original_result = self.create_invitation()
        original_invitation = original_result["invitation"]

        resent_result = resend_organisation_invitation(
            organisation=self.organisation,
            invitation_id=original_invitation.pk,
            resent_by=self.invited_by,
        )

        new_invitation = resent_result["invitation"]

        original_invitation.refresh_from_db()

        # The original invitation must be revoked.
        self.assertEqual(
            original_invitation.status,
            Invitation.Status.REVOKED,
        )

        # Resending must create a separate invitation.
        self.assertNotEqual(
            original_invitation.pk,
            new_invitation.pk,
        )

        self.assertEqual(
            new_invitation.status,
            Invitation.Status.PENDING,
        )

        # The replacement must have a different token.
        self.assertNotEqual(
            original_result["raw_token"],
            resent_result["raw_token"],
        )

        # The old token must no longer be valid.
        with self.assertRaises(ValidationError):
            validate_organisation_invitation(
                raw_token=original_result["raw_token"],
            )

        # The new token must be valid.
        validated_invitation = validate_organisation_invitation(
            raw_token=resent_result["raw_token"],
        )

        self.assertEqual(
            validated_invitation.pk,
            new_invitation.pk,
        )

        # Preserve the original revocation event.
        self.assertTrue(
            InvitationEvent.objects.filter(
                invitation=original_invitation,
                event_type=InvitationEvent.EventType.REVOKED,
            ).exists()
        )

        # Record both creation and resend events.
        self.assertTrue(
            InvitationEvent.objects.filter(
                invitation=new_invitation,
                event_type=InvitationEvent.EventType.CREATED,
            ).exists()
        )

        resend_event = InvitationEvent.objects.get(
            invitation=new_invitation,
            event_type=InvitationEvent.EventType.RESENT,
        )

        self.assertEqual(resend_event.performed_by, self.invited_by)
        self.assertEqual(
            resend_event.metadata["previous_invitation_id"],
            str(original_invitation.pk),
        )

    def test_expiry_service_records_expired_event(self):
        result = self.create_invitation()
        invitation = result["invitation"]

        Invitation.objects.filter(
            pk=invitation.pk
        ).update(
            expires_at=timezone.now() - timedelta(hours=1)
        )

        expired_count = expire_pending_organisation_invitations(
            organisation=self.organisation,
        )

        invitation.refresh_from_db()

        self.assertEqual(expired_count, 1)

        self.assertEqual(
            invitation.status,
            Invitation.Status.EXPIRED,
        )

        self.assertTrue(
            InvitationEvent.objects.filter(
                invitation=invitation,
                event_type=InvitationEvent.EventType.EXPIRED,
                metadata__reason="invitation_expiry",
            ).exists()
        )