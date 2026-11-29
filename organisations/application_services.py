from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .models import (
    Organisation,
    OrganisationApplication,
    OrganisationApplicationDraft,
)

from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.utils.text import slugify

from access_control.permissions import has_platform_permission

from .provisioning_services import provision_organisation
from .domain_validators import validate_subdomain_label
from .invitation_services import create_initial_admin_invitation
from .invitation_email_services import deliver_organisation_invitation_email
from django.conf import settings


ACTIVE_APPLICATION_STATUSES = [
    OrganisationApplication.Status.PENDING,
    OrganisationApplication.Status.UNDER_REVIEW,
]


def submit_organisation_application(*, validated_data):
    """
    Submit a public organisation application.

    This service:
    - Normalises submitted data.
    - Prevents duplicate active applications.
    - Prevents applications for already registered organisations.
    - Creates a PENDING application.
    - Generates the application reference through the model save method.

    It does not create or provision an organisation.
    """

    data = dict(validated_data)

    applicant_email = data["applicant_email"].strip().lower()
    legal_name = data["legal_name"].strip()
    registration_number = (
        data.get("registration_number", "").strip()
    )

    # --------------------------------------------------
    # 1. Check for an existing active application
    # --------------------------------------------------

    duplicate_query = OrganisationApplication.objects.filter(
        status__in=ACTIVE_APPLICATION_STATUSES,
    )

    if registration_number:
        duplicate_query = duplicate_query.filter(
            registration_number__iexact=registration_number,
        )
    else:
        duplicate_query = duplicate_query.filter(
            applicant_email=applicant_email,
            legal_name__iexact=legal_name,
        )

    if duplicate_query.exists():
        raise ValidationError({
            "application": (
                "An active application already exists for this "
                "organisation. Please wait for the existing "
                "application to be reviewed."
            )
        })

    # --------------------------------------------------
    # 2. Check whether the organisation already exists
    # --------------------------------------------------

    existing_organisation = Organisation.objects.filter(
        legal_name__iexact=legal_name,
    )

    if registration_number:
        existing_organisation = existing_organisation.filter(
            registration_number__iexact=registration_number,
        )

    if existing_organisation.exists():
        raise ValidationError({
            "legal_name": (
                "This organisation appears to be registered already. "
                "Please contact MCM support."
            )
        })

    # --------------------------------------------------
    # 3. Create application transactionally
    # --------------------------------------------------

    try:
        with transaction.atomic():

            application = OrganisationApplication(
                **data,
                status=OrganisationApplication.Status.PENDING,
            )

            application.full_clean()
            application.save(force_insert=True)

            return application

    except IntegrityError:
        raise ValidationError({
            "application": (
                "The application could not be submitted because "
                "of a conflicting record. Please try again."
            )
        })



  
ORGANISATION_REVIEW_PERMISSION = "organisation.create"

def _require_application_review_permission(user):
    """
    Ensure the user has platform-level application review permission.
    """

    if not has_platform_permission(
        user=user,
        permission_code=ORGANISATION_REVIEW_PERMISSION,
    ):
        raise PermissionDenied(
            "You do not have permission to review organisation applications."
        )


@transaction.atomic
def mark_application_under_review(
    *,
    application_id,
    reviewer,
    review_notes="",
):
    """
    Move a pending application into UNDER_REVIEW status.
    """

    _require_application_review_permission(reviewer)

    application = (
        OrganisationApplication.objects
        .select_for_update()
        .filter(id=application_id)
        .first()
    )

    if application is None:
        raise ValidationError({
            "application": "The requested application does not exist."
        })

    if application.status == OrganisationApplication.Status.UNDER_REVIEW:
        return application

    if application.status != OrganisationApplication.Status.PENDING:
        raise ValidationError({
            "status": "Only pending applications can enter review."
        })

    application.status = OrganisationApplication.Status.UNDER_REVIEW
    application.reviewed_by = reviewer
    application.reviewed_at = timezone.now()
    application.review_notes = review_notes.strip()

    application.save(update_fields=[
        "status",
        "reviewed_by",
        "reviewed_at",
        "review_notes",
        "updated_at",
    ])

    return application


@transaction.atomic
def reject_organisation_application(
    *,
    application_id,
    reviewer,
    rejection_reason,
    review_notes="",
):
    """
    Reject an application and record the decision.
    """

    _require_application_review_permission(reviewer)

    rejection_reason = rejection_reason.strip()

    if not rejection_reason:
        raise ValidationError({
            "rejection_reason": "A rejection reason is required."
        })

    application = (
        OrganisationApplication.objects
        .select_for_update()
        .filter(id=application_id)
        .first()
    )

    if application is None:
        raise ValidationError({
            "application": "The requested application does not exist."
        })

    if application.status not in [
        OrganisationApplication.Status.PENDING,
        OrganisationApplication.Status.UNDER_REVIEW,
    ]:
        raise ValidationError({
            "status": "This application cannot be rejected in its current state."
        })

    application.status = OrganisationApplication.Status.REJECTED
    application.reviewed_by = reviewer
    application.reviewed_at = timezone.now()
    application.rejection_reason = rejection_reason

    if review_notes.strip():
        application.review_notes = review_notes.strip()

    application.save(update_fields=[
        "status",
        "reviewed_by",
        "reviewed_at",
        "rejection_reason",
        "review_notes",
        "updated_at",
    ])

    return application


@transaction.atomic
def approve_organisation_application(
    *,
    application_id,
    reviewer,
    review_notes="",
):
    """
    Approve an organisation application and provision its tenant.

    Organisation creation, domain creation and application approval
    occur within one transaction.
    """

    _require_application_review_permission(reviewer)

    application = (
        OrganisationApplication.objects
        .select_for_update()
        .filter(id=application_id)
        .first()
    )

    if application is None:
        raise ValidationError({
            "application": "The requested application does not exist."
        })

    # Idempotency: return the existing tenant if already approved.
    if application.status == OrganisationApplication.Status.APPROVED:
        if application.provisioned_organisation_id:
            return application

        raise ValidationError({
            "application": (
                "This application is approved but has no linked organisation. "
                "Administrative investigation is required."
            )
        })

    if application.status != OrganisationApplication.Status.UNDER_REVIEW:
        raise ValidationError({
            "status": (
                "Only applications under review can be approved."
            )
        })

    # Use the requested slug or derive one from the legal name.
    candidate_slug = (
        application.requested_slug
        or slugify(application.legal_name)
    )

    if not candidate_slug:
        raise ValidationError({
            "requested_slug": (
                "A valid organisation slug must be provided."
            )
        })

    candidate_slug = candidate_slug[:63]

    validated_slug = validate_subdomain_label(candidate_slug)

    # Provision the organisation and its primary platform domain.
    organisation = provision_organisation(
        user=reviewer,
        legal_name=application.legal_name,
        display_name=application.display_name,
        slug=validated_slug,
        organisation_type=application.organisation_type,
        default_currency=application.default_currency,
        registration_number=application.registration_number or None,
        description=application.description,
        short_description=application.short_description,
        contact_email=application.contact_email,
        contact_phone=application.contact_phone,
        website_url=application.website_url or None,
        timezone_name=application.timezone,
    )

    # Activate the newly provisioned organisation.
    organisation.status = Organisation.Status.ACTIVE
    organisation.activated_at = timezone.now()

    organisation.save(update_fields=[
        "status",
        "activated_at",
        "updated_at",
    ])
    # Create the initial organisation administrator invitation.
    invitation_result = create_initial_admin_invitation(
        organisation=organisation,
        email=application.applicant_email,
        invited_by=reviewer,
    )

    invitation = invitation_result["invitation"]
    raw_token = invitation_result["raw_token"]

    # The frontend reads the token from the URL fragment and submits
    # it to the backend in the invitation acceptance POST request.
    invitation_url = (
        f"{settings.MCM_FRONTEND_BASE_URL}"
        f"/accept-invitation#token={raw_token}"
    )

    # Send the email only after the approval transaction commits.
    transaction.on_commit(
        lambda: deliver_organisation_invitation_email(
           invitation=invitation,
           invitation_url=invitation_url,
       ),
        robust=True,
    )
    # Record the approval against the application.
    application.status = OrganisationApplication.Status.APPROVED
    application.provisioned_organisation = organisation
    application.reviewed_by = reviewer
    application.reviewed_at = timezone.now()
    application.rejection_reason = ""

    if review_notes.strip():
        application.review_notes = review_notes.strip()

    application.save(update_fields=[
        "status",
        "provisioned_organisation",
        "reviewed_by",
        "reviewed_at",
        "rejection_reason",
        "review_notes",
        "updated_at",
    ])

    return application


# ============================================================
# ORGANISATION APPLICATION DRAFT SERVICES
# ============================================================

from django.contrib.auth import get_user_model

from .models import OrganisationApplicationDraft


def get_or_create_application_draft(*, applicant):
    """
    Retrieve the applicant's active draft or create one.

    Each applicant can have only one active draft.
    Submitted drafts are preserved as historical records.
    """

    if not applicant or not applicant.is_authenticated:
        raise ValidationError({
            "applicant": "An authenticated applicant is required."
        })

    draft, created = OrganisationApplicationDraft.objects.get_or_create(
        applicant=applicant,
        status=OrganisationApplicationDraft.Status.DRAFT,
        defaults={
            "data": {},
        },
    )

    return draft, created


def update_application_draft(*, applicant, validated_data):
    """
    Partially update an applicant's active application draft.

    Existing values are preserved unless explicitly updated.

    Applicants cannot:
    - Modify another applicant's draft.
    - Modify submitted drafts.
    - Change draft ownership.
    - Change application submission status.
    """

    if not applicant or not applicant.is_authenticated:
        raise ValidationError({
            "applicant": "An authenticated applicant is required."
        })

    if not isinstance(validated_data, dict):
        raise ValidationError({
            "data": "Application data must be a JSON object."
        })

    with transaction.atomic():

        try:
            draft = (
                OrganisationApplicationDraft.objects
                .select_for_update()
                .get(
                    applicant=applicant,
                    status=OrganisationApplicationDraft.Status.DRAFT,
                )
            )

        except OrganisationApplicationDraft.DoesNotExist:
            raise ValidationError({
                "draft": "No active application draft was found."
            })

        updated_data = dict(draft.data or {})
        updated_data.update(validated_data)

        draft.data = updated_data
        draft.save(update_fields=["data", "updated_at"])

        return draft


def validate_application_draft(*, applicant):
    """
    Validate whether the applicant's draft contains all information
    required by the existing formal application serializer.

    This function does not:
    - Submit the application.
    - Create a formal application record.
    - Initiate payment.
    - Activate a subscription.
    - Provision an organisation.
    """

    if not applicant or not applicant.is_authenticated:
        raise ValidationError({
            "applicant": "An authenticated applicant is required."
        })

    try:
        draft = OrganisationApplicationDraft.objects.get(
            applicant=applicant,
            status=OrganisationApplicationDraft.Status.DRAFT,
        )

    except OrganisationApplicationDraft.DoesNotExist:
        raise ValidationError({
            "draft": "No active application draft was found."
        })

    # Import locally to avoid unnecessary module-level dependencies.
    from .serializers import OrganisationApplicationCreateSerializer

    validation_data = dict(draft.data or {})

    # Derive applicant email from the authenticated account.
    # Never accept this value from applicant-supplied draft data.
    validation_data["applicant_email"] = (
        applicant.email.strip().lower()
    )

    serializer = OrganisationApplicationCreateSerializer(
        data=validation_data
    )

    is_valid = serializer.is_valid()

    return {
        "draft_id": str(draft.id),
        "is_complete": is_valid,
        "errors": serializer.errors if not is_valid else {},
        "validated_data": (
            serializer.validated_data if is_valid else {}
        ),
    }