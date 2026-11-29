from django.contrib import admin
from .models import Role, Permission, RolePermission, OrganisationMembershipRole, PlatformUserRole

class RolePermissionInline(admin.TabularInline):
    model = RolePermission
    extra = 0

@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "scope", "organisation", "is_system", "is_active")
    list_filter = ("scope", "is_system", "is_active")
    search_fields = ("code", "name", "organisation__display_name")
    inlines = [RolePermissionInline]

admin.site.register(Permission)
admin.site.register(OrganisationMembershipRole)
admin.site.register(PlatformUserRole)
