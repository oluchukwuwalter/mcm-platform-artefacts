from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from organisations.models import OrganisationApplicationDraft
from organisations.application_services import (
    get_or_create_application_draft,
    update_application_draft,
    validate_application_draft,
)


User = get_user_model()


class OrganisationApplicationDraftServiceTests(TestCase):

    def setUp(self):
        self.applicant = User.objects.create_user(
            email="applicant@example.com",
            password="StrongPass!234",
        )

        self.valid_application_data = {
            "applicant_name": "John Applicant",
            "applicant_email": "applicant@example.com",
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
        }

    def test_create_application_draft(self):
        draft, created = get_or_create_application_draft(
            applicant=self.applicant
        )

        self.assertTrue(created)
        self.assertEqual(draft.applicant, self.applicant)
        self.assertEqual(draft.status, "DRAFT")
        self.assertEqual(draft.data, {})

    def test_get_existing_application_draft(self):
        first_draft, created = get_or_create_application_draft(
            applicant=self.applicant
        )

        second_draft, second_created = get_or_create_application_draft(
            applicant=self.applicant
        )

        self.assertTrue(created)
        self.assertFalse(second_created)
        self.assertEqual(first_draft.id, second_draft.id)

        self.assertEqual(
            OrganisationApplicationDraft.objects.filter(
                applicant=self.applicant,
                status="DRAFT",
            ).count(),
            1,
        )

    def test_update_application_draft(self):
        draft, _ = get_or_create_application_draft(
            applicant=self.applicant
        )

        updated_draft = update_application_draft(
            applicant=self.applicant,
            validated_data={
                "legal_name": "Example Association Ltd",
                "display_name": "Example Association",
            },
        )

        self.assertEqual(updated_draft.id, draft.id)
        self.assertEqual(
            updated_draft.data["legal_name"],
            "Example Association Ltd",
        )

    def test_partial_update_preserves_existing_data(self):
        get_or_create_application_draft(
            applicant=self.applicant
        )

        update_application_draft(
            applicant=self.applicant,
            validated_data={
                "legal_name": "Example Association Ltd",
                "display_name": "Example Association",
            },
        )

        updated_draft = update_application_draft(
            applicant=self.applicant,
            validated_data={
                "contact_email": "contact@example.com",
            },
        )

        self.assertEqual(
            updated_draft.data["legal_name"],
            "Example Association Ltd",
        )

        self.assertEqual(
            updated_draft.data["display_name"],
            "Example Association",
        )

        self.assertEqual(
            updated_draft.data["contact_email"],
            "contact@example.com",
        )

    def test_validate_incomplete_application_draft(self):
        get_or_create_application_draft(
            applicant=self.applicant
        )

        result = validate_application_draft(
            applicant=self.applicant
        )

        self.assertFalse(result["is_complete"])
        self.assertTrue(result["errors"])
        self.assertEqual(
            result["draft_id"],
            str(
                OrganisationApplicationDraft.objects.get(
                    applicant=self.applicant,
                    status="DRAFT",
                ).id
            ),
        )

    def test_validate_complete_application_draft(self):
        get_or_create_application_draft(
            applicant=self.applicant
        )

        update_application_draft(
            applicant=self.applicant,
            validated_data=self.valid_application_data,
        )

        result = validate_application_draft(
            applicant=self.applicant
        )

        self.assertTrue(result["is_complete"])
        self.assertEqual(result["errors"], {})
        self.assertTrue(result["validated_data"])

    def test_update_without_existing_draft_fails(self):
        with self.assertRaises(ValidationError):
            update_application_draft(
                applicant=self.applicant,
                validated_data={
                    "legal_name": "Example Association Ltd",
                },
            )

    def test_validate_without_existing_draft_fails(self):
        with self.assertRaises(ValidationError):
            validate_application_draft(
                applicant=self.applicant
            )