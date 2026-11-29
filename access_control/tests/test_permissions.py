from django.contrib.auth import get_user_model
from django.test import TestCase

from access_control.models import (
    OrganisationMembershipRole,
    PlatformUserRole,
    Permission,
    Role,
    RolePermission,
)

from access_control.permissions import (
    has_organisation_permission,
    has_platform_permission,
)

from organisations.models import (
    Organisation,
    OrganisationMembership,
)


User = get_user_model()


class PermissionServiceTests(TestCase):

    def setUp(self):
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

        self.other_organisation = Organisation.objects.create(
            legal_name="Association Two Ltd",
            display_name="Association Two",
            slug="association-two",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            status=Organisation.Status.ACTIVE,
            default_currency="GBP",
        )

        self.membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        self.permission = Permission.objects.create(
            code="documents.upload",
            name="Upload documents",
        )

        self.organisation_role = Role.objects.create(
            organisation=self.organisation,
            code="DOCUMENT_ADMIN",
            name="Document Administrator",
            scope=Role.Scope.ORGANISATION,
            is_active=True,
        )

        RolePermission.objects.create(
            role=self.organisation_role,
            permission=self.permission,
        )

        OrganisationMembershipRole.objects.create(
            organisation_membership=self.membership,
            role=self.organisation_role,
        )

    def test_authorised_organisation_user(self):
        self.assertTrue(
            has_organisation_permission(
                user=self.user,
                organisation=self.organisation,
                permission_code="documents.upload",
            )
        )

    def test_user_without_membership_is_denied(self):
        outsider = User.objects.create_user(
            email="outsider@example.com",
            password="TestPassword123!",
        )

        self.assertFalse(
            has_organisation_permission(
                user=outsider,
                organisation=self.organisation,
                permission_code="documents.upload",
            )
        )

    def test_suspended_membership_is_denied(self):
        self.membership.status = OrganisationMembership.Status.SUSPENDED
        self.membership.save()

        self.assertFalse(
            has_organisation_permission(
                user=self.user,
                organisation=self.organisation,
                permission_code="documents.upload",
            )
        )

    def test_role_from_another_organisation_is_denied(self):
        other_role = Role.objects.create(
            organisation=self.other_organisation,
            code="OTHER_DOCUMENT_ADMIN",
            name="Other Document Administrator",
            scope=Role.Scope.ORGANISATION,
            is_active=True,
        )

        RolePermission.objects.create(
            role=other_role,
            permission=self.permission,
        )

        OrganisationMembershipRole.objects.create(
            organisation_membership=self.membership,
            role=other_role,
        )

        self.assertFalse(
            has_organisation_permission(
                user=self.user,
                organisation=self.other_organisation,
                permission_code="documents.upload",
            )
        )

    def test_inactive_organisation_is_denied(self):
        self.organisation.status = Organisation.Status.SUSPENDED
        self.organisation.save()

        self.assertFalse(
            has_organisation_permission(
                user=self.user,
                organisation=self.organisation,
                permission_code="documents.upload",
            )
        )

    def test_inactive_role_is_denied(self):
        self.organisation_role.is_active = False
        self.organisation_role.save()

        self.assertFalse(
            has_organisation_permission(
                user=self.user,
                organisation=self.organisation,
                permission_code="documents.upload",
            )
        )

    def test_wrong_permission_is_denied(self):
        self.assertFalse(
            has_organisation_permission(
                user=self.user,
                organisation=self.organisation,
                permission_code="documents.delete",
            )
        )

    def test_organisation_role_cannot_grant_platform_permission(self):
        self.assertFalse(
            has_platform_permission(
                user=self.user,
                permission_code="documents.upload",
            )
        )

    def test_platform_permission_is_granted(self):
        platform_role = Role.objects.create(
            organisation=None,
            code="PLATFORM_DOCUMENT_ADMIN",
            name="Platform Document Administrator",
            scope=Role.Scope.PLATFORM,
            is_active=True,
        )

        RolePermission.objects.create(
            role=platform_role,
            permission=self.permission,
        )

        PlatformUserRole.objects.create(
            user=self.user,
            role=platform_role,
        )

        self.assertTrue(
            has_platform_permission(
                user=self.user,
                permission_code="documents.upload",
            )
        )