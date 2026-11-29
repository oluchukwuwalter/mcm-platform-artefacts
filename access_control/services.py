from django.core.exceptions import ValidationError
from django.db import transaction
from .models import OrganisationMembershipRole, PlatformUserRole, Role

@transaction.atomic
def assign_organisation_role(*, membership, role, assigned_by=None):
    membership = type(membership).objects.select_for_update().get(pk=membership.pk)
    role = Role.objects.select_for_update().get(pk=role.pk)
    if role.scope != Role.Scope.ORGANISATION:
        raise ValidationError("The selected role is not an organisation role.")
    if role.organisation_id != membership.organisation_id:
        raise ValidationError("The role does not belong to the membership's organisation.")
    assignment, _ = OrganisationMembershipRole.objects.get_or_create(
        organisation_membership=membership, role=role,
        defaults={"assigned_by": assigned_by},
    )
    return assignment

@transaction.atomic
def assign_platform_role(*, user, role, assigned_by=None):
    role = Role.objects.select_for_update().get(pk=role.pk)
    if role.scope != Role.Scope.PLATFORM:
        raise ValidationError("The selected role is not a platform role.")
    assignment, _ = PlatformUserRole.objects.get_or_create(
        user=user, role=role, defaults={"assigned_by": assigned_by},
    )
    return assignment
