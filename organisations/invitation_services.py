from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from access_control.models import (
    OrganisationMembershipRole,
    Role,
)
from access_control.permissions import (
    has_organisation_permission,
    has_platform_permission,
)
from access_control.role_provisioning import (
    ensure_organisation_admin_role,
)
from access_control.services import assign_organisation_role

from .models import (
    Invitation,
    InvitationEvent,
    Organisation,
    OrganisationMembership,
)
from .services import activate_membership
from .tokens import generate_raw_token, hash_token


INVITATION_EXPIRY_HOURS = 72

ORGANISATION_CREATE_PERMISSION = "organisation.create"
ORGANISATION_MEMBERS_MANAGE_PERMISSION = (
    "organisation.members.manage"
)

def _record_invitation_event(
    *,
    invitation,
    event_type,
    performed_by=None,
    metadata=None,
):
    return InvitationEvent.objects.create(
        invitation=invitation,
        organisation=invitation.organisation,
        event_type=event_type,
        performed_by=performed_by,
        metadata=metadata or {},
    )
def _create_invitation(
    *,
    organisation,
    email,
    role,
    invited_by,
):
    """
    Shared invitation creation logic.

    Only the hashed token is persisted.
    """

    if organisation.status != Organisation.Status.ACTIVE:
        raise ValidationError(
            "Invitations can only be created for active organisations."
        )

    if (
        role is None
        or not role.is_active
        or role.scope != Role.Scope.ORGANISATION
        or role.organisation_id != organisation.pk
    ):
        raise ValidationError(
            "The selected invitation role is invalid."
        )

    email = (email or "").strip().lower()

    if not email:
        raise ValidationError({
            "email": "A valid invitation email is required."
        })

    existing_membership = OrganisationMembership.objects.filter(
        organisation=organisation,
        user__email__iexact=email,
        status=OrganisationMembership.Status.ACTIVE,
    ).exists()

    if existing_membership:
        raise ValidationError(
            "This user is already an active member of the organisation."
        )

    now = timezone.now()

    # Expire outstanding invitations that have passed their expiry.
    expired_invitations = list(
        Invitation.objects.select_for_update().filter(
            organisation=organisation,
            email=email,
            status=Invitation.Status.PENDING,
            expires_at__lte=now,
        )
    )

    for previous_invitation in expired_invitations:
        previous_invitation.status = Invitation.Status.EXPIRED
        previous_invitation.save(update_fields=["status"])

        _record_invitation_event(
            invitation=previous_invitation,
            event_type=InvitationEvent.EventType.EXPIRED,
            metadata={
                "reason": "expired_before_replacement",
                "expired_at": now.isoformat(),
            },
        )

    # Revoke any remaining pending invitation.
    pending_invitations = list(
        Invitation.objects.select_for_update().filter(
            organisation=organisation,
            email=email,
            status=Invitation.Status.PENDING,
        )
    )

    for previous_invitation in pending_invitations:
        previous_invitation.status = Invitation.Status.REVOKED
        previous_invitation.save(update_fields=["status"])

        _record_invitation_event(
            invitation=previous_invitation,
            event_type=InvitationEvent.EventType.REVOKED,
            performed_by=invited_by,
            metadata={
                "reason": "replaced_by_new_invitation",
            },
        )

    # Create the new invitation after processing previous invitations.
    raw_token = generate_raw_token()

    invitation = Invitation.objects.create(
        organisation=organisation,
        invited_by=invited_by,
        role=role,
        email=email,
        token_hash=hash_token(raw_token),
        status=Invitation.Status.PENDING,
        expires_at=now + timedelta(
            hours=INVITATION_EXPIRY_HOURS
        ),
    )

    # Record invitation creation.
    _record_invitation_event(
        invitation=invitation,
        event_type=InvitationEvent.EventType.CREATED,
        performed_by=invited_by,
    )

    return {
        "invitation": invitation,
        "raw_token": raw_token,
    }


@transaction.atomic
def create_initial_admin_invitation(
    *,
    organisation,
    email,
    invited_by,
):
    """
    Create the initial organisation administrator invitation.

    Only an authorised MCM platform administrator can
    initiate this workflow.
    """

    if not invited_by or not has_platform_permission(
        user=invited_by,
        permission_code=ORGANISATION_CREATE_PERMISSION,
    ):
        raise ValidationError(
            "You are not authorised to invite an initial "
            "organisation administrator."
        )

    organisation = Organisation.objects.select_for_update().get(
        pk=organisation.pk
    )

    admin_role = ensure_organisation_admin_role(
        organisation=organisation
    )

    return _create_invitation(
        organisation=organisation,
        email=email,
        role=admin_role,
        invited_by=invited_by,
    )


@transaction.atomic
def create_member_invitation(
    *,
    organisation,
    email,
    role,
    invited_by,
):
    """
    Create an ordinary organisation member invitation.

    The inviter must have organisation.members.manage
    permission.

    The inviter cannot assign permissions exceeding
    their own authority.
    """

    if not invited_by:
        raise ValidationError(
            "An authorised organisation administrator is required."
        )

    organisation = Organisation.objects.select_for_update().get(
        pk=organisation.pk
    )

    if not has_organisation_permission(
        user=invited_by,
        organisation=organisation,
        permission_code=ORGANISATION_MEMBERS_MANAGE_PERMISSION,
    ):
        raise ValidationError(
            "You do not have permission to invite organisation members."
        )

    if (
        role is None
        or not role.is_active
        or role.scope != Role.Scope.ORGANISATION
        or role.organisation_id != organisation.pk
    ):
        raise ValidationError(
            "The selected role does not belong to this organisation."
        )

    # Identify the inviter's active membership.
    inviter_membership = OrganisationMembership.objects.get(
        organisation=organisation,
        user=invited_by,
        status=OrganisationMembership.Status.ACTIVE,
    )

    # Prevent non-administrators from assigning the administrator role.
    if role.code == "ORGANISATION_ADMIN":
        is_admin = OrganisationMembershipRole.objects.filter(
            organisation_membership=inviter_membership,
            role__organisation=organisation,
            role__scope=Role.Scope.ORGANISATION,
            role__code="ORGANISATION_ADMIN",
            role__is_active=True,
        ).exists()

        if not is_admin:
            raise ValidationError(
                "Only an organisation administrator can invite "
                "another organisation administrator."
            )

    # Determine all permissions available to the inviter.
    inviter_permission_codes = set(
        OrganisationMembershipRole.objects.filter(
            organisation_membership=inviter_membership,
            role__organisation=organisation,
            role__scope=Role.Scope.ORGANISATION,
            role__is_active=True,
        ).values_list(
            "role__role_permissions__permission__code",
            flat=True,
        ).distinct()
    )

    # Determine the permissions attached to the requested role.
    requested_permission_codes = set(
        role.role_permissions.values_list(
            "permission__code",
            flat=True,
        )
    )

    # Prevent privilege escalation.
    if not requested_permission_codes.issubset(
        inviter_permission_codes
    ):
        raise ValidationError(
            "You cannot assign a role with permissions exceeding "
            "your own authority."
        )

    return _create_invitation(
        organisation=organisation,
        email=email,
        role=role,
        invited_by=invited_by,
    )

@transaction.atomic
def revoke_organisation_invitation(
    *,
    organisation,
    invitation_id,
    revoked_by,
):
    """
    Revoke a pending organisation invitation.

    Only an organisation user with members.manage permission
    can revoke invitations belonging to that organisation.
    """

    if not revoked_by:
        raise ValidationError(
            "An authorised organisation administrator is required."
        )

    organisation = Organisation.objects.select_for_update().get(
        pk=organisation.pk
    )

    if not has_organisation_permission(
        user=revoked_by,
        organisation=organisation,
        permission_code=ORGANISATION_MEMBERS_MANAGE_PERMISSION,
    ):
        raise ValidationError(
            "You do not have permission to revoke organisation invitations."
        )

    invitation = (
        Invitation.objects
        .select_for_update()
        .filter(
            pk=invitation_id,
            organisation=organisation,
        )
        .first()
    )

    if invitation is None:
        raise ValidationError(
            "The invitation does not exist in this organisation."
        )

    if invitation.status != Invitation.Status.PENDING:
        raise ValidationError(
            "Only pending invitations can be revoked."
        )

        # Check whether the invitation has expired before revocation.
    if invitation.is_expired:
        invitation.status = Invitation.Status.EXPIRED
        invitation.save(update_fields=["status"])

        _record_invitation_event(
            invitation=invitation,
            event_type=InvitationEvent.EventType.EXPIRED,
            performed_by=revoked_by,
            metadata={
                "reason": "expired_before_revocation",
                "expired_at": timezone.now().isoformat(),
            },
        )

        return invitation

    # Revoke the invitation.
    invitation.status = Invitation.Status.REVOKED
    invitation.save(update_fields=["status"])

    _record_invitation_event(
        invitation=invitation,
        event_type=InvitationEvent.EventType.REVOKED,
        performed_by=revoked_by,
    )

    return invitation


@transaction.atomic
def resend_organisation_invitation(
    *,
    organisation,
    invitation_id,
    resent_by,
):
    """
    Reissue an organisation invitation with a fresh token.

    The previous invitation is retained for audit purposes.
    """

    if not resent_by:
        raise ValidationError(
            "An authorised user is required to resend invitations."
        )

    # Lock the organisation.
    organisation = Organisation.objects.select_for_update().get(
        pk=organisation.pk
    )

    # Retrieve and lock the previous invitation.
    previous_invitation = (
        Invitation.objects
        .select_for_update(of=("self",))
        .select_related("role")
        .filter(
            pk=invitation_id,
            organisation=organisation,
        )
        .first()
    )

    if previous_invitation is None:
        raise ValidationError(
            "The invitation does not exist in this organisation."
        )

    # Accepted invitations cannot be resent.
    if previous_invitation.status == Invitation.Status.ACCEPTED:
        raise ValidationError(
            "An accepted invitation cannot be resent."
        )

    if previous_invitation.status not in [
        Invitation.Status.PENDING,
        Invitation.Status.EXPIRED,
        Invitation.Status.REVOKED,
    ]:
        raise ValidationError(
            "This invitation cannot be resent."
        )

    if previous_invitation.role is None:
        raise ValidationError(
            "The original invitation has no assigned role."
        )

    # Process the previous invitation.
    if previous_invitation.status == Invitation.Status.PENDING:

        if previous_invitation.is_expired:
            previous_invitation.status = Invitation.Status.EXPIRED
            previous_invitation.save(update_fields=["status"])

            _record_invitation_event(
                invitation=previous_invitation,
                event_type=InvitationEvent.EventType.EXPIRED,
                metadata={
                    "reason": "expired_before_resend",
                    "expired_at": timezone.now().isoformat(),
                },
            )

        else:
            previous_invitation.status = Invitation.Status.REVOKED
            previous_invitation.save(update_fields=["status"])

            _record_invitation_event(
                invitation=previous_invitation,
                event_type=InvitationEvent.EventType.REVOKED,
                performed_by=resent_by,
                metadata={
                    "reason": "reissued",
                },
            )

    # Create a replacement invitation using the appropriate
    # authorisation pathway.
    if (
        previous_invitation.role.code == "ORGANISATION_ADMIN"
        and has_platform_permission(
            user=resent_by,
            permission_code=ORGANISATION_CREATE_PERMISSION,
        )
    ):
        result = create_initial_admin_invitation(
            organisation=organisation,
            email=previous_invitation.email,
            invited_by=resent_by,
        )

    else:
        result = create_member_invitation(
            organisation=organisation,
            email=previous_invitation.email,
            role=previous_invitation.role,
            invited_by=resent_by,
        )

    new_invitation = result["invitation"]

    # Record the resend event against the replacement invitation.
    _record_invitation_event(
        invitation=new_invitation,
        event_type=InvitationEvent.EventType.RESENT,
        performed_by=resent_by,
        metadata={
            "previous_invitation_id": str(previous_invitation.pk),
        },
    )

    return result


@transaction.atomic
def expire_pending_organisation_invitations(
    *,
    organisation=None,
    batch_size=500,
):
    """
    Expire pending invitations whose expiry time has passed.

    When organisation is supplied, only that organisation's
    invitations are processed.

    Returns the number of invitations expired.
    """

    if not isinstance(batch_size, int) or batch_size < 1:
        raise ValidationError(
            "Batch size must be a positive integer."
        )

    now = timezone.now()

    queryset = (
        Invitation.objects
        .select_for_update()
        .filter(
            status=Invitation.Status.PENDING,
            expires_at__lte=now,
        )
    )

    if organisation is not None:
        queryset = queryset.filter(
            organisation=organisation
        )

    invitations = list(
        queryset.order_by("expires_at", "pk")[:batch_size]
    )

    for invitation in invitations:
        invitation.status = Invitation.Status.EXPIRED
        invitation.save(update_fields=["status"])

        _record_invitation_event(
            invitation=invitation,
            event_type=InvitationEvent.EventType.EXPIRED,
            metadata={
                "reason": "invitation_expiry",
                "expired_at": now.isoformat(),
            },
        )

    return len(invitations)

def list_organisation_invitations(
    *,
    organisation,
    requested_by,
    status=None,
    email=None,
):
    """
    Return invitations belonging to an organisation.

    Requires organisation.members.manage permission.

    Supports filtering by invitation status and email.
    """

    if not requested_by:
        raise ValidationError(
            "An authorised organisation administrator is required."
        )

    # Verify that the requesting user can manage invitations.
    if not has_organisation_permission(
        user=requested_by,
        organisation=organisation,
        permission_code=ORGANISATION_MEMBERS_MANAGE_PERMISSION,
    ):
        raise ValidationError(
            "You do not have permission to view organisation invitations."
        )

    # Validate the requested status filter.
    if status:
        valid_statuses = {
            choice[0] for choice in Invitation.Status.choices
        }

        if status not in valid_statuses:
            raise ValidationError({
                "status": "The supplied invitation status is invalid."
            })

    # Synchronise expired invitations before returning the list.
    expire_pending_organisation_invitations(
        organisation=organisation,
    )

    queryset = (
        Invitation.objects
        .filter(organisation=organisation)
        .select_related(
            "role",
            "invited_by",
        )
        .order_by("-created_at", "-pk")
    )

    if status:
        queryset = queryset.filter(status=status)

    if email:
        queryset = queryset.filter(
            email__icontains=email.strip().lower()
        )

    return queryset

def validate_organisation_invitation(*, raw_token):
    """
    Validate an invitation without accepting it.
    """

    if not raw_token:
        raise ValidationError(
            "A valid invitation token is required."
        )

    invitation = (
        Invitation.objects
        .select_related("organisation", "role")
        .filter(
            token_hash=hash_token(raw_token)
        )
        .first()
    )

    if invitation is None:
        raise ValidationError(
            "This invitation is invalid or unavailable."
        )

    if invitation.status != Invitation.Status.PENDING:
        raise ValidationError(
            "This invitation is no longer available."
        )

    # Expire and record the event only when the invitation
    # has actually passed its expiry time.
    if invitation.is_expired:
        invitation.status = Invitation.Status.EXPIRED
        invitation.save(update_fields=["status"])

        _record_invitation_event(
            invitation=invitation,
            event_type=InvitationEvent.EventType.EXPIRED,
            metadata={
                "reason": "expired_during_validation",
                "expired_at": timezone.now().isoformat(),
            },
        )

        raise ValidationError(
            "This invitation has expired."
        )

    # Verify the organisation remains active.
    if invitation.organisation.status != Organisation.Status.ACTIVE:
        raise ValidationError(
            "This organisation is currently unavailable."
        )

    # Verify that the assigned role remains valid.
    if (
        invitation.role is None
        or not invitation.role.is_active
        or invitation.role.scope != Role.Scope.ORGANISATION
        or invitation.role.organisation_id != invitation.organisation_id
    ):
        raise ValidationError(
            "The role assigned to this invitation is invalid or unavailable."
        )

    return invitation


@transaction.atomic
def accept_organisation_invitation(
    *,
    raw_token,
    user,
):
    """
    Accept an invitation and activate organisation membership.

    The authenticated user's email must match the invited email.
    """

    if not user or not user.is_authenticated or not user.is_active:
        raise ValidationError(
            "An active authenticated account is required."
        )

    if not raw_token:
        raise ValidationError(
            "A valid invitation token is required."
        )

    invitation = (
        Invitation.objects
        .select_for_update(of=("self",))
        .select_related("organisation", "role")
        .filter(
            token_hash=hash_token(raw_token)
        )
        .first()
    )

    if invitation is None:
        raise ValidationError(
            "This invitation is invalid or unavailable."
        )

    if invitation.status != Invitation.Status.PENDING:
        raise ValidationError(
            "This invitation has already been used or revoked."
        )

    if invitation.is_expired:
        raise ValidationError(
            "This invitation has expired."
        )

    organisation = invitation.organisation
    role = invitation.role

    if organisation.status != Organisation.Status.ACTIVE:
        raise ValidationError(
            "This organisation is currently unavailable."
        )

    if (
        role is None
        or not role.is_active
        or role.scope != Role.Scope.ORGANISATION
        or role.organisation_id != organisation.pk
    ):
        raise ValidationError(
            "The role assigned to this invitation is invalid or unavailable."
        )

    if user.email.strip().lower() != invitation.email:
        raise ValidationError(
            "Your account email does not match the invited email address."
        )

    membership, created = OrganisationMembership.objects.get_or_create(
        organisation=organisation,
        user=user,
        defaults={
            "status": OrganisationMembership.Status.INVITED,
            "invited_at": invitation.created_at,
        },
    )

    if membership.status == OrganisationMembership.Status.SUSPENDED:
        raise ValidationError(
            "This membership is suspended. Contact the organisation administrator."
        )

    if membership.status == OrganisationMembership.Status.ACTIVE:
        raise ValidationError(
            "You are already an active member of this organisation."
        )

    membership = activate_membership(
        membership=membership
    )

    assign_organisation_role(
        membership=membership,
        role=role,
        assigned_by=invitation.invited_by,
    )

    invitation.status = Invitation.Status.ACCEPTED
    invitation.accepted_at = timezone.now()

    invitation.save(
        update_fields=[
            "status",
            "accepted_at",
        ]
    )
    _record_invitation_event(
        invitation=invitation,
        event_type=InvitationEvent.EventType.ACCEPTED,
        performed_by=user,
        metadata={
        "membership_id": str(membership.pk),
        "created_membership": created,
    },
)
    return {
        "invitation": invitation,
        "membership": membership,
        "created_membership": created,
    }