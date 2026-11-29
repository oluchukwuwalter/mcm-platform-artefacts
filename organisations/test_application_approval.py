from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from django.core import mail

from access_control.models import Permission, Role, RolePermission
from access_control.services import assign_platform_role

from .models import (
    Organisation,
    OrganisationApplication,
    Invitation,
    InvitationEvent,
)
from .application_services import approve_organisation_application

import hashlib


User = get_user_model()


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    MCM_FRONTEND_BASE_URL="http://localhost:3000",
)
class OrganisationApplicationApprovalTests(TestCase):

    def setUp(self):
        self.reviewer = User.objects.create_user(
            email="approval-reviewer@example.org",
            password="StrongPass!234",
        )

        permission = Permission.objects.get(
            code="organisation.create"
        )

        platform_role = Role.objects.create(
            organisation=None,
            code="TEST_APPROVAL_REVIEWER",
            name="Test Approval Reviewer",
            scope=Role.Scope.PLATFORM,
            is_active=True,
        )

        RolePermission.objects.create(
            role=platform_role,
            permission=permission,
        )

        assign_platform_role(
            user=self.reviewer,
            role=platform_role,
        )

        self.application = OrganisationApplication.objects.create(
            applicant_name="Test Applicant",
            applicant_email="applicant@example.org",
            applicant_phone="07000000000",
            legal_name="Approval Test Association Ltd",
            display_name="Approval Test Association",
            requested_slug="approval-test-association",
            organisation_type=Organisation.OrganisationType.ASSOCIATION,
            registration_number="TEST-APP-001",
            description="Application approval integration test.",
            short_description="Approval test",
            contact_email="contact@example.org",
            contact_phone="07000000001",
            status=OrganisationApplication.Status.UNDER_REVIEW,
        )

    def test_approval_creates_initial_admin_invitation(self):
        approved_application = approve_organisation_application(
            application_id=self.application.id,
            reviewer=self.reviewer,
        )

        organisation = approved_application.provisioned_organisation

        self.assertEqual(
            approved_application.status,
            OrganisationApplication.Status.APPROVED,
        )

        self.assertEqual(
            organisation.status,
            Organisation.Status.ACTIVE,
        )

        invitation = Invitation.objects.get(
            organisation=organisation,
            email="applicant@example.org",
        )

        # Verify that invitation creation was audited.
        self.assertTrue(
            InvitationEvent.objects.filter(
                invitation=invitation,
                event_type=InvitationEvent.EventType.CREATED,
                performed_by=self.reviewer,
            ).exists()
        )

        self.assertEqual(
            invitation.status,
            Invitation.Status.PENDING,
        )

        self.assertIsNotNone(invitation.role)

        self.assertTrue(invitation.token_hash)
        self.assertNotEqual(invitation.token_hash, "")

        self.assertEqual(
            invitation.role.code,
            "ORGANISATION_ADMIN",
        )

        self.assertEqual(
            invitation.invited_by,
            self.reviewer,
        )

    def test_approval_sends_invitation_email_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            approve_organisation_application(
                application_id=self.application.id,
                reviewer=self.reviewer,
            )

            # Email must not be sent before transaction commit.
            self.assertEqual(len(mail.outbox), 0)

        # Verify successful email submission.
        self.assertEqual(len(mail.outbox), 1)

        sent_email = mail.outbox[0]

        self.assertEqual(
            sent_email.to,
            ["applicant@example.org"],
        )

        self.assertIn(
            "Approval Test Association",
            sent_email.subject,
        )

        self.assertIn(
            "http://localhost:3000/accept-invitation#token=",
            sent_email.body,
        )

        # Retrieve the invitation.
        invitation = Invitation.objects.get(
            email="applicant@example.org",
        )

        # Verify successful email delivery was audited.
        self.assertTrue(
            InvitationEvent.objects.filter(
                invitation=invitation,
                event_type=InvitationEvent.EventType.SENT,
                metadata__backend_accepted=True,
            ).exists()
        )

        # Verify that the CREATED event also exists.
        self.assertTrue(
            InvitationEvent.objects.filter(
                invitation=invitation,
                event_type=InvitationEvent.EventType.CREATED,
            ).exists()
        )

        # Extract the raw token from the invitation email.
        raw_token = sent_email.body.split(
            "#token=", 1
        )[1].split()[0]

        # Verify that the database stores the SHA-256 hash.
        self.assertEqual(
            invitation.token_hash,
            hashlib.sha256(
                raw_token.encode("utf-8")
            ).hexdigest(),
        )

        # Verify that the raw token is not stored.
        self.assertNotEqual(
            invitation.token_hash,
            raw_token,
        )

    def test_repeated_approval_does_not_create_duplicate_invitation(self):
        first_result = approve_organisation_application(
            application_id=self.application.id,
            reviewer=self.reviewer,
        )

        second_result = approve_organisation_application(
            application_id=self.application.id,
            reviewer=self.reviewer,
        )

        self.assertEqual(
            first_result.id,
            second_result.id,
        )

        self.assertEqual(
            Invitation.objects.filter(
                organisation=first_result.provisioned_organisation,
                email="applicant@example.org",
            ).count(),
            1,
        )