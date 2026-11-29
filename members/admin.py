from django.contrib import admin
from django.utils import timezone
from .models import Member


@admin.action(
    description="Approve selected members"
)
def approve_members(
    modeladmin,
    request,
    queryset
):

    for member in queryset:
        member.membership_status = (
            "APPROVED"
        )
        member.approved_at = (
            timezone.now()
        )
        member.save()


@admin.action(
    description="Reject selected members"
)
def reject_members(
    modeladmin,
    request,
    queryset
):

    for member in queryset:
        member.membership_status = (
            "REJECTED"
        )
        member.save()


@admin.register(Member)
class MemberAdmin(
    admin.ModelAdmin
):

    list_display = (
        "registration_number",
        "full_name",
        "membership_category",
        "membership_status",
        "payment_status",
        "created_at",
    )

    list_filter = (
        "membership_status",
        "membership_category",
        "payment_status",
    )

    search_fields = (
        "registration_number",
        "full_name",
        "phone_number",
        "email",
    )

    readonly_fields = (
        "registration_number",
        "verification_code",
        "created_at",
        "updated_at",
    )

    actions = [
        approve_members,
        reject_members
    ]