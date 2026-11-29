from django.db import migrations


PERMISSIONS = [
    {
        "code": "billing.invoice.view",
        "name": "View platform invoices",
        "description": (
            "Allows authorised organisation users to view "
            "their organisation's platform subscription invoices."
        ),
        "model_name": "platforminvoice",
    },
    {
        "code": "billing.invoice.manage",
        "name": "Manage platform invoices",
        "description": (
            "Allows authorised users to create and manage "
            "platform subscription invoices."
        ),
        "model_name": "platforminvoice",
    },
    {
        "code": "billing.payment.submit",
        "name": "Submit payment evidence",
        "description": (
            "Allows authorised organisation users to submit "
            "payment evidence against platform subscription invoices."
        ),
        "model_name": "paymentsubmission",
    },
    {
        "code": "billing.payment.view",
        "name": "View payment records",
        "description": (
            "Allows authorised users to view payment submissions, "
            "verification records and payment history."
        ),
        "model_name": "paymentsubmission",
    },
    {
        "code": "billing.payment.verify",
        "name": "Verify submitted payments",
        "description": (
            "Allows authorised financial reviewers to approve "
            "or reject submitted payment evidence."
        ),
        "model_name": "paymentsubmission",
    },
    {
        "code": "billing.payment.allocate",
        "name": "Allocate verified payments",
        "description": (
            "Allows authorised financial users to allocate "
            "verified payments against outstanding invoices."
        ),
        "model_name": "paymentallocation",
    },
    {
        "code": "billing.payment.reverse",
        "name": "Reverse payment allocations",
        "description": (
            "Allows authorised financial administrators to reverse "
            "payment allocations with an auditable reason."
        ),
        "model_name": "paymentallocation",
    },
]


def create_billing_permissions(apps, schema_editor):
    Permission = apps.get_model(
        "access_control",
        "Permission",
    )

    database = schema_editor.connection.alias

    for permission_data in PERMISSIONS:
        Permission.objects.using(database).update_or_create(
            code=permission_data["code"],
            defaults={
                "name": permission_data["name"],
                "description": permission_data["description"],
                "app_label": "platform_billing",
                "model_name": permission_data["model_name"],
            },
        )


def remove_billing_permissions(apps, schema_editor):
    Permission = apps.get_model(
        "access_control",
        "Permission",
    )

    RolePermission = apps.get_model(
        "access_control",
        "RolePermission",
    )

    database = schema_editor.connection.alias

    permission_codes = [
        item["code"] for item in PERMISSIONS
    ]

    assigned_permissions = RolePermission.objects.using(
        database
    ).filter(
        permission__code__in=permission_codes
    )

    if assigned_permissions.exists():
        raise RuntimeError(
            "Billing permissions cannot be removed while they "
            "are assigned to roles. Remove the role assignments "
            "before reversing this migration."
        )

    Permission.objects.using(database).filter(
        code__in=permission_codes
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        (
            "access_control",
            "0005_organisation_domain_permissions",
        ),
    ]

    operations = [
        migrations.RunPython(
            create_billing_permissions,
            reverse_code=remove_billing_permissions,
        ),
    ]