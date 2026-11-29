from django.contrib import admin

from .models import (
    Organisation,
    OrganisationMembership,
    OrganisationSettings,
    Invitation,
    OrganisationDomain,
)


class OrganisationMembershipInline(admin.TabularInline):
    model = OrganisationMembership
    extra = 0
    readonly_fields = ("created_at", "updated_at")


@admin.register(Organisation)
class OrganisationAdmin(admin.ModelAdmin):

    list_display = (
        "display_name",
        "slug",
        "organisation_type",
        "status",
        "default_currency",
        "created_at",
    )

    list_filter = (
        "status",
        "organisation_type",
        "default_currency",
    )

    search_fields = (
        "legal_name",
        "display_name",
        "slug",
        "registration_number",
    )

    prepopulated_fields = {
        "slug": ("display_name",),
    }

    inlines = [OrganisationMembershipInline]


@admin.register(OrganisationMembership)
class OrganisationMembershipAdmin(admin.ModelAdmin):

    list_display = (
        "organisation",
        "user",
        "status",
        "invited_at",
        "joined_at",
    )

    list_filter = (
        "status",
        "organisation",
    )

    search_fields = (
        "organisation__display_name",
        "user__email",
    )


@admin.register(OrganisationSettings)
class OrganisationSettingsAdmin(admin.ModelAdmin):

    list_display = (
        "organisation",
        "updated_at",
    )

    search_fields = (
        "organisation__legal_name",
        "organisation__display_name",
        "organisation__slug",
    )

    list_select_related = (
        "organisation",
    )

    fields = (
        "organisation",
        "settings",
        "created_at",
        "updated_at",
    )

    readonly_fields = (
        "organisation",
        "settings",
        "created_at",
        "updated_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(Invitation)
@admin.register(OrganisationDomain)
class OrganisationDomainAdmin(admin.ModelAdmin):
    """
    Read-only administration of organisation domains.

    Domain lifecycle changes must use domain services
    through the organisation domain management API.

    Direct administrative mutation is prohibited.
    """

    list_display = (
        "hostname",
        "organisation",
        "domain_type",
        "status",
        "is_primary",
        "verified_at",
        "updated_at",
    )

    list_filter = (
        "domain_type",
        "status",
        "verification_method",
        "is_primary",
    )

    search_fields = (
        "hostname",
        "organisation__display_name",
        "organisation__legal_name",
        "organisation__slug",
    )

    list_select_related = (
        "organisation",
    )

    ordering = (
        "organisation__display_name",
        "-is_primary",
        "hostname",
    )

    # The verification hash is deliberately excluded.
    # Only approved operational metadata is visible.
    fields = (
        "id",
        "organisation",
        "hostname",
        "domain_type",
        "status",
        "verification_method",
        "is_primary",
        "verified_at",
        "verification_expires_at",
        "created_at",
        "updated_at",
    )

    readonly_fields = fields

    # Disable bulk actions, including delete_selected.
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False