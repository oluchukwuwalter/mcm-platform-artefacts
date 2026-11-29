from django.contrib.auth import get_user_model
from django.test import TestCase

from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from organisations.models import OrganisationApplicationDraft


User = get_user_model()

DRAFT_URL = "/api/v1/organisations/applications/draft/"
VALIDATE_URL = "/api/v1/organisations/applications/draft/validate/"


class OrganisationApplicationDraftAPITests(TestCase):

    def setUp(self):
        self.client = APIClient()

        self.applicant = User.objects.create_user(
            email="draft-applicant@example.com",
            password="StrongPass!234",
        )

        self.other_applicant = User.objects.create_user(
            email="other-applicant@example.com",
            password="StrongPass!234",
        )

    def authenticate(self, user):
        access_token = RefreshToken.for_user(user).access_token

        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {access_token}"
        )

    def test_anonymous_user_cannot_create_or_retrieve_draft(self):
        response = self.client.get(DRAFT_URL)

        self.assertEqual(response.status_code, 401)

        response = self.client.patch(
            DRAFT_URL,
            {"legal_name": "Example Association"},
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_authenticated_applicant_can_create_draft(self):
        self.authenticate(self.applicant)

        response = self.client.get(DRAFT_URL)

        self.assertEqual(response.status_code, 201)
        self.assertIn("draft", response.data)

        self.assertEqual(
            response.data["draft"]["status"],
            OrganisationApplicationDraft.Status.DRAFT,
        )

        self.assertTrue(
            OrganisationApplicationDraft.objects.filter(
                applicant=self.applicant,
                status=OrganisationApplicationDraft.Status.DRAFT,
            ).exists()
        )

    def test_applicant_can_retrieve_existing_draft(self):
        self.authenticate(self.applicant)

        first_response = self.client.get(DRAFT_URL)

        self.assertEqual(first_response.status_code, 201)

        second_response = self.client.get(DRAFT_URL)

        self.assertEqual(second_response.status_code, 200)

        self.assertEqual(
            first_response.data["draft"]["id"],
            second_response.data["draft"]["id"],
        )

    def test_applicant_can_update_draft(self):
        self.authenticate(self.applicant)

        self.client.get(DRAFT_URL)

        response = self.client.patch(
            DRAFT_URL,
            {
                "legal_name": "Example Association Ltd",
                "display_name": "Example Association",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.data["draft"]["data"]["legal_name"],
            "Example Association Ltd",
        )

        self.assertEqual(
            response.data["draft"]["data"]["display_name"],
            "Example Association",
        )

    def test_applicant_can_partially_update_existing_draft(self):
        self.authenticate(self.applicant)

        self.client.get(DRAFT_URL)

        self.client.patch(
            DRAFT_URL,
            {
                "legal_name": "Example Association Ltd",
                "display_name": "Example Association",
            },
            format="json",
        )

        response = self.client.patch(
            DRAFT_URL,
            {
                "contact_email": "contact@example.com",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        data = response.data["draft"]["data"]

        self.assertEqual(
            data["legal_name"],
            "Example Association Ltd",
        )

        self.assertEqual(
            data["display_name"],
            "Example Association",
        )

        self.assertEqual(
            data["contact_email"],
            "contact@example.com",
        )

    def test_applicant_cannot_change_registered_email(self):
        self.authenticate(self.applicant)

        self.client.get(DRAFT_URL)

        response = self.client.patch(
            DRAFT_URL,
            {
                "applicant_email": "another@example.com",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_applicant_cannot_change_draft_ownership(self):
        self.authenticate(self.applicant)

        self.client.get(DRAFT_URL)

        response = self.client.patch(
            DRAFT_URL,
            {
                "applicant": str(self.other_applicant.id),
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_applicant_cannot_modify_another_applicants_draft(self):
        self.authenticate(self.applicant)
        self.client.get(DRAFT_URL)

        self.authenticate(self.other_applicant)

        response = self.client.patch(
            DRAFT_URL,
            {
                "legal_name": "Unauthorised Organisation",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)

        self.assertFalse(
            OrganisationApplicationDraft.objects.filter(
                applicant=self.applicant,
                data__legal_name="Unauthorised Organisation",
            ).exists()
        )

    def test_applicant_can_validate_incomplete_draft(self):
        self.authenticate(self.applicant)

        self.client.get(DRAFT_URL)

        response = self.client.post(
            VALIDATE_URL,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["validation"]["is_complete"])
        self.assertTrue(response.data["validation"]["errors"])

    def test_applicant_can_validate_complete_draft(self):
        self.authenticate(self.applicant)

        self.client.get(DRAFT_URL)

        response = self.client.patch(
            DRAFT_URL,
            {
                "applicant_name": "John Applicant",
                "applicant_phone": "+447700900000",
                "legal_name": "Example Association Ltd",
                "display_name": "Example Association",
                "organisation_type": "ASSOCIATION",
                "registration_number": "REG-2026-001",
                "description": "An example membership organisation.",
                "short_description": "Example association.",
                "contact_email": "contact@example.com",
                "contact_phone": "+447700900001",
                "website_url": "https://example.com",
                "timezone": "Europe/London",
                "default_currency": "GBP",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            VALIDATE_URL,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["validation"]["is_complete"])
        self.assertEqual(response.data["validation"]["errors"], {})

    def test_anonymous_user_cannot_validate_draft(self):
        response = self.client.post(
            VALIDATE_URL,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, 401)