from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from django.core import mail
from unittest.mock import patch

from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken


from access_control.models import (
    Permission,
    Role,
    RolePermission,
    OrganisationMembershipRole,
)
from access_control.services import assign_organisation_role

from organisations.models import (
    Organisation,
    OrganisationMembership,
    Invitation,
    InvitationEvent,
)
from organisations.invitation_services import (
    create_member_invitation,
)
from access_control.role_provisioning import (
    ensure_organisation_admin_role,
)


User = get_user_model()


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    MCM_FRONTEND_BASE_URL="http://localhost:3000",
)
class OrganisationInvitationAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.admin_user = User.objects.create_user(
            email="api-admin@example.org",
            password="StrongPass!234",
        )

        self.invited_user = User.objects.create_user(
            email="api-member@example.org",
            password="StrongPass!234",
        )

        self.organisation = Organisation.objects.create(
            legal_name="Invitation API Test Ltd",
            display_name="Invitation API Test",
            slug="invitation-api-test",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            default_currency="GBP",
            status=Organisation.Status.ACTIVE,
        )

        self.admin_role = ensure_organisation_admin_role(
            organisation=self.organisation
        )

        self.admin_membership = OrganisationMembership.objects.create(
            organisation=self.organisation,
            user=self.admin_user,
            status=OrganisationMembership.Status.ACTIVE,
        )

        assign_organisation_role(
            membership=self.admin_membership,
            role=self.admin_role,
            assigned_by=self.admin_user,
        )

        self.member_role = Role.objects.create(
            organisation=self.organisation,
            code="API_TEST_MEMBER",
            name="API Test Member",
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

        self.organisation_id = str(self.organisation.id)

    def authenticate(self, user):
        access_token = RefreshToken.for_user(user).access_token

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {access_token}"
        )

    def create_test_invitation(self):
        return create_member_invitation(
            organisation=self.organisation,
            email=self.invited_user.email,
            role=self.member_role,
            invited_by=self.admin_user,
        )

    def test_authenticated_admin_can_create_invitation(self):
        self.authenticate(self.admin_user)

        response = self.client.post(
            f"/api/v1/organisations/{self.organisation_id}/invitations/",
            {
                "email": "new-member@example.org",
                "role_id": str(self.member_role.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        self.assertEqual(
            response.data["invitation"]["email"],
            "new-member@example.org",
        )

        self.assertTrue(
            Invitation.objects.filter(
                organisation=self.organisation,
                email="new-member@example.org",
                status=Invitation.Status.PENDING,
            ).exists()
        )

        self.assertNotIn("token", response.data)

    def test_unauthenticated_user_cannot_create_invitation(self):
        response = self.client.post(
            f"/api/v1/organisations/{self.organisation_id}/invitations/",
            {
                "email": "new-member@example.org",
                "role_id": str(self.member_role.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_public_endpoint_validates_invitation(self):
        invitation_result = self.create_test_invitation()

        response = self.client.post(
            "/api/v1/organisations/public/invitations/validate/",
            {
                "token": invitation_result["raw_token"],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["valid"])

        self.assertEqual(
            response.data["invitation"]["email"],
            self.invited_user.email,
        )

        self.assertNotIn("token_hash", response.data)

    def test_authenticated_user_can_accept_invitation(self):
        invitation_result = self.create_test_invitation()

        self.authenticate(self.invited_user)

        response = self.client.post(
            "/api/v1/organisations/invitations/accept/",
            {
                "token": invitation_result["raw_token"],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.data["membership"]["status"],
            OrganisationMembership.Status.ACTIVE,
        )

        membership = OrganisationMembership.objects.get(
            organisation=self.organisation,
            user=self.invited_user,
        )

        self.assertTrue(
            OrganisationMembershipRole.objects.filter(
            organisation_membership=membership,
            role=self.member_role,
        ).exists()
    )

        invitation_result["invitation"].refresh_from_db()

        self.assertEqual(
            invitation_result["invitation"].status,
            Invitation.Status.ACCEPTED,
        )

    def test_wrong_email_cannot_accept_invitation(self):
        invitation_result = self.create_test_invitation()

        another_user = User.objects.create_user(
            email="different-user@example.org",
            password="StrongPass!234",
        )

        self.authenticate(another_user)

        response = self.client.post(
            "/api/v1/organisations/invitations/accept/",
            {
                "token": invitation_result["raw_token"],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            OrganisationMembership.objects.filter(
                organisation=self.organisation,
                user=another_user,
            ).exists()
        )

    def test_invalid_token_is_rejected(self):
        response = self.client.post(
            "/api/v1/organisations/public/invitations/validate/",
            {
                "token": "invalid-token-value",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_authenticated_admin_can_list_invitations(self):
        self.create_test_invitation()
        self.authenticate(self.admin_user)

        response = self.client.get(
            f"/api/v1/organisations/{self.organisation_id}/invitations/",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

        invitation_data = response.data["results"][0]

        self.assertEqual(
            invitation_data["email"],
            self.invited_user.email,
        )

        self.assertEqual(
            invitation_data["status"],
            Invitation.Status.PENDING,
        )

        self.assertIn("role", invitation_data)
        self.assertIn("invited_by", invitation_data)
        self.assertNotIn("token_hash", invitation_data)

    def test_invitation_list_supports_status_filter(self):
        first = self.create_test_invitation()

        second = create_member_invitation(
            organisation=self.organisation,
            email="another-member@example.org",
            role=self.member_role,
            invited_by=self.admin_user,
        )

        Invitation.objects.filter(
            pk=second["invitation"].pk
        ).update(
            status=Invitation.Status.REVOKED
        )

        self.authenticate(self.admin_user)

        response = self.client.get(
            f"/api/v1/organisations/{self.organisation_id}/invitations/",
            {"status": "PENDING"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

        self.assertEqual(
            response.data["results"][0]["id"],
            str(first["invitation"].pk),
        )

    def test_invitation_list_supports_email_filter(self):
        self.create_test_invitation()

        create_member_invitation(
            organisation=self.organisation,
            email="different-member@example.org",
            role=self.member_role,
            invited_by=self.admin_user,
        )

        self.authenticate(self.admin_user)

        response = self.client.get(
            f"/api/v1/organisations/{self.organisation_id}/invitations/",
            {"email": "api-member@example.org"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

        self.assertEqual(
            response.data["results"][0]["email"],
            self.invited_user.email,
        )

    def test_unauthenticated_user_cannot_list_invitations(self):
        response = self.client.get(
            f"/api/v1/organisations/{self.organisation_id}/invitations/",
        )

        self.assertEqual(response.status_code, 401)


    def test_invitation_list_supports_pagination(self):
        for index in range(3):
            create_member_invitation(
                organisation=self.organisation,
                email=f"pagination-member-{index}@example.org",
                role=self.member_role,
                invited_by=self.admin_user,
            )

        self.authenticate(self.admin_user)

        response = self.client.get(
            f"/api/v1/organisations/{self.organisation_id}/invitations/",
            {
                "page": 1,
                "page_size": 2,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 3)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertIsNotNone(response.data["next"])

    def test_authenticated_admin_can_revoke_invitation(self):
        result = self.create_test_invitation()
        invitation = result["invitation"]

        self.authenticate(self.admin_user)

        response = self.client.post(
            f"/api/v1/organisations/{self.organisation_id}/"
            f"invitations/{invitation.pk}/revoke/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        invitation.refresh_from_db()

        self.assertEqual(
            invitation.status,
            Invitation.Status.REVOKED,
        )

        self.assertEqual(
            response.data["invitation"]["status"],
            Invitation.Status.REVOKED,
        )
    def test_user_without_permission_cannot_revoke_invitation(self):
        result = self.create_test_invitation()
        invitation = result["invitation"]

        self.authenticate(self.invited_user)

        response = self.client.post(
            f"/api/v1/organisations/{self.organisation_id}/"
            f"invitations/{invitation.pk}/revoke/",
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        invitation.refresh_from_db()

        self.assertEqual(
            invitation.status,
            Invitation.Status.PENDING,
        )

    def test_authenticated_admin_can_resend_invitation(self):
        original_result = self.create_test_invitation()
        original_invitation = original_result["invitation"]
        original_token = original_result["raw_token"]

        self.authenticate(self.admin_user)

        resend_url = (
            f"/api/v1/organisations/{self.organisation_id}/"
            f"invitations/{original_invitation.pk}/resend/"
        )

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                resend_url,
                {},
                format="json",
            )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(len(mail.outbox), 1)

        self.assertEqual(
            mail.outbox[0].to,
            [self.invited_user.email],
        )

        self.assertIn(
            "accept-invitation#token=",
            mail.outbox[0].body,
        )

        new_invitation_id = response.data["invitation"]["id"]

        new_invitation = Invitation.objects.get(
        pk=new_invitation_id
        )

        self.assertTrue(
            InvitationEvent.objects.filter(
                invitation=new_invitation,
                event_type=InvitationEvent.EventType.SENT,
                metadata__backend_accepted=True,
            ).exists()
           )

        self.assertNotEqual(
            new_invitation_id,
            str(original_invitation.pk),
        )

        self.assertNotIn("token", response.data)

        original_invitation.refresh_from_db()

        self.assertEqual(
            original_invitation.status,
            Invitation.Status.REVOKED,
        )

        # Extract the new raw token from the delivered email.
        new_token = (
            mail.outbox[0].body
            .split("#token=", 1)[1]
            .split()[0]
        )

        # Confirm the new token validates against the replacement.
        validation_response = self.client.post(
            "/api/v1/organisations/public/invitations/validate/",
            {"token": new_token},
            format="json",
        )

        self.assertEqual(validation_response.status_code, 200)

        # The previous token must no longer be valid.
        old_token_response = self.client.post(
            "/api/v1/organisations/public/invitations/validate/",
            {"token": original_token},
            format="json",
        )

        self.assertEqual(old_token_response.status_code, 400)

    def test_resend_records_failed_email_delivery(self):
        original_result = self.create_test_invitation()
        original_invitation = original_result["invitation"]

        self.authenticate(self.admin_user)

        resend_url = (
            f"/api/v1/organisations/{self.organisation_id}/"
            f"invitations/{original_invitation.pk}/resend/"
        )

        with patch(
            "organisations.invitation_email_services."
            "send_organisation_invitation_email",
            side_effect=RuntimeError("SMTP unavailable"),
        ):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(
                    resend_url,
                    {},
                    format="json",
                )

        self.assertEqual(response.status_code, 200)

        new_invitation = Invitation.objects.get(
            pk=response.data["invitation"]["id"]
        )

        self.assertTrue(
            InvitationEvent.objects.filter(
                invitation=new_invitation,
                event_type=InvitationEvent.EventType.DELIVERY_FAILED,
                metadata__error_type="RuntimeError",
            ).exists()
        )

        self.assertFalse(
            InvitationEvent.objects.filter(
                invitation=new_invitation,
                event_type=InvitationEvent.EventType.SENT,
            ).exists()
        )