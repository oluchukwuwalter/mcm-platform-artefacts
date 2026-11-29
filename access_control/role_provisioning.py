from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Permission, Role, RolePermission


ORGANISATION_ADMIN_PERMISSIONS = [
    "organisation.members.view",
    "organisation.members.manage",
    "organisation.settings.view",
    "organisation.settings.manage",
    "organisation.branding.view",
    "organisation.branding.manage",
    "organisation.domain.view",
    "organisation.domain.manage",
    "billing.invoice.view",
    "billing.payment.submit",
    "billing.payment.view",
]


@transaction.atomic
def ensure_organisation_admin_role(*, organisation):
    """
    Create or retrieve the organisation administrator role
    and ensure that all approved permissions are assigned.

    This operation is idempotent.
    """

    from organisations.models import Organisation

    if not isinstance(organisation, Organisation):
        raise ValidationError(
            "A valid organisation instance is required."
        )

    if not organisation.pk:
        raise ValidationError(
            "The organisation must be saved before role provisioning."
        )

    organisation = Organisation.objects.select_for_update().get(
        pk=organisation.pk
    )

    role, _ = Role.objects.get_or_create(
        organisation=organisation,
        code="ORGANISATION_ADMIN",
        defaults={
            "name": "Organisation Administrator",
            "scope": Role.Scope.ORGANISATION,
            "description": (
                "Administrator responsible for managing "
                "the organisation's MCM workspace."
            ),
            "is_system": True,
            "is_active": True,
        },
    )

    if role.scope != Role.Scope.ORGANISATION:
        raise ValidationError(
            "The organisation administrator role has an invalid scope."
        )

    if role.organisation_id != organisation.pk:
        raise ValidationError(
            "The administrator role belongs to another organisation."
        )

    permissions = {
        permission.code: permission
        for permission in Permission.objects.filter(
            code__in=ORGANISATION_ADMIN_PERMISSIONS
        )
    }

    missing_permissions = (
        set(ORGANISATION_ADMIN_PERMISSIONS) - set(permissions)
    )

    if missing_permissions:
        raise ValidationError({
            "permissions": (
                "The following permissions have not been registered: "
                + ", ".join(sorted(missing_permissions))
            )
        })

    RolePermission.objects.bulk_create(
        [
            RolePermission(
                role=role,
                permission=permissions[code],
            )
            for code in ORGANISATION_ADMIN_PERMISSIONS
        ],
        ignore_conflicts=True,
    )

    return role