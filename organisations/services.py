from django.db import transaction
from django.utils import timezone
from .models import OrganisationMembership

@transaction.atomic
def activate_membership(*, membership: OrganisationMembership):
    membership = OrganisationMembership.objects.select_for_update().get(pk=membership.pk)
    if membership.status == OrganisationMembership.Status.REMOVED:
        # Reinvitation reuses the durable organisation-membership row.
        membership.status = OrganisationMembership.Status.ACTIVE
        membership.removed_at = None
    else:
        membership.status = OrganisationMembership.Status.ACTIVE
    membership.joined_at = membership.joined_at or timezone.now()
    membership.save(update_fields=["status", "removed_at", "joined_at", "updated_at"])
    return membership

@transaction.atomic
def remove_membership(*, membership: OrganisationMembership):
    membership = OrganisationMembership.objects.select_for_update().get(pk=membership.pk)
    membership.status = OrganisationMembership.Status.REMOVED
    membership.removed_at = timezone.now()
    membership.save(update_fields=["status", "removed_at", "updated_at"])
    return membership
