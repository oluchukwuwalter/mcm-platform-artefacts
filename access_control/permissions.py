from access_control.models import (
    OrganisationMembershipRole,
    PlatformUserRole,
    Role,
)

from organisations.models import (
    Organisation,
    OrganisationMembership,
)


def has_organisation_permission(
    *,
    user,
    organisation,
    permission_code,
    allow_pending=False,
):
    """
    Check whether a user has a specific permission
    within an organisation.

    By default, permissions are available only when
    the organisation is ACTIVE.

    When allow_pending=True, PENDING organisations
    are also eligible.

    SUSPENDED and CLOSED organisations are always denied.
    """

    if not user or not user.is_authenticated or not user.is_active:
        return False

    if not isinstance(organisation, Organisation):
        return False

    allowed_statuses = [
        Organisation.Status.ACTIVE,
    ]

    if allow_pending:
        allowed_statuses.append(
            Organisation.Status.PENDING
        )

    if organisation.status not in allowed_statuses:
        return False

    membership = OrganisationMembership.objects.filter(
        user=user,
        organisation=organisation,
        status=OrganisationMembership.Status.ACTIVE,
    ).first()

    if membership is None:
        return False

    return OrganisationMembershipRole.objects.filter(
        organisation_membership=membership,
        role__scope=Role.Scope.ORGANISATION,
        role__organisation=organisation,
        role__is_active=True,
        role__role_permissions__permission__code=permission_code,
    ).exists()


def has_platform_permission(
    *,
    user,
    permission_code,
):
    """
    Check whether a user has a specific platform-level permission.
    """

    if not user or not user.is_authenticated or not user.is_active:
        return False

    return PlatformUserRole.objects.filter(
        user=user,
        role__scope=Role.Scope.PLATFORM,
        role__organisation__isnull=True,
        role__is_active=True,
        role__role_permissions__permission__code=permission_code,
    ).exists()