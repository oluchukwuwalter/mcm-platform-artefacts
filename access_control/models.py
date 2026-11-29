import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from organisations.models import Organisation, OrganisationMembership

class Role(models.Model):
    class Scope(models.TextChoices):
        PLATFORM = "PLATFORM", "Platform"
        ORGANISATION = "ORGANISATION", "Organisation"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organisation = models.ForeignKey(Organisation, on_delete=models.PROTECT, null=True, blank=True, related_name="roles")
    code = models.CharField(max_length=80)
    name = models.CharField(max_length=120)
    scope = models.CharField(max_length=20, choices=Scope.choices)
    description = models.TextField(blank=True, null=True)
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "access_control_role"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(scope="PLATFORM", organisation__isnull=True) |
                    Q(scope="ORGANISATION", organisation__isnull=False)
                ),
                name="ck_role_scope_org",
            ),
            models.UniqueConstraint(
                fields=["code"], condition=Q(scope="PLATFORM"),
                name="uq_platform_role_code",
            ),
            models.UniqueConstraint(
                fields=["organisation", "code"], condition=Q(scope="ORGANISATION"),
                name="uq_org_role_code",
            ),
        ]

    def __str__(self):
        return f"{self.scope}:{self.code}"

class Permission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=120, unique=True)
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, null=True)
    app_label = models.CharField(max_length=100, blank=True, null=True)
    model_name = models.CharField(max_length=100, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "access_control_permission"

    def __str__(self):
        return self.code

class RolePermission(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="role_permissions")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="permission_roles")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "access_control_rolepermission"
        constraints = [
            models.UniqueConstraint(fields=["role", "permission"], name="uq_role_permission"),
        ]

class OrganisationMembershipRole(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organisation_membership = models.ForeignKey(
        OrganisationMembership, on_delete=models.CASCADE, related_name="role_assignments"
    )
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="organisation_assignments")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="assigned_organisation_roles",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "access_control_organisationmembershiprole"
        constraints = [
            models.UniqueConstraint(
                fields=["organisation_membership", "role"], name="uq_orgmembership_role"
            ),
        ]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.role_id and self.organisation_membership_id:
            if self.role.scope != Role.Scope.ORGANISATION:
                raise ValidationError({"role": "An organisation membership can only receive an organisation-scoped role."})
            if self.role.organisation_id != self.organisation_membership.organisation_id:
                raise ValidationError({"role": "The role must belong to the same organisation as the membership."})

class PlatformUserRole(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="platform_role_assignments")
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="platform_assignments")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="assigned_platform_roles",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "access_control_platformuserrole"
        constraints = [
            models.UniqueConstraint(fields=["user", "role"], name="uq_platform_user_role"),
        ]

    def clean(self):
        from django.core.exceptions import ValidationError
        if self.role_id and self.role.scope != Role.Scope.PLATFORM:
            raise ValidationError({"role": "Only platform-scoped roles can be assigned to platform users."})
