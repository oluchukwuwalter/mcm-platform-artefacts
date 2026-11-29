from django.db import migrations


PERMISSIONS = [
    {
        "code": "organisation.members.view",
        "name": "View organisation members",
        "description": "Allows viewing organisation membership records.",
        "app_label": "organisations",
        "model_name": "organisationmembership",
    },
    {
        "code": "organisation.members.manage",
        "name": "Manage organisation members",
        "description": "Allows inviting, updating and removing organisation members.",
        "app_label": "organisations",
        "model_name": "organisationmembership",
    },
    {
        "code": "organisation.settings.view",
        "name": "View organisation settings",
        "description": "Allows viewing organisation settings.",
        "app_label": "organisations",
        "model_name": "organisationsettings",
    },
    {
        "code": "organisation.settings.manage",
        "name": "Manage organisation settings",
        "description": "Allows managing organisation settings.",
        "app_label": "organisations",
        "model_name": "organisationsettings",
    },
    {
        "code": "organisation.branding.view",
        "name": "View organisation branding",
        "description": "Allows viewing organisation branding.",
        "app_label": "organisations",
        "model_name": "organisationbranding",
    },
    {
        "code": "organisation.branding.manage",
        "name": "Manage organisation branding",
        "description": "Allows managing organisation branding.",
        "app_label": "organisations",
        "model_name": "organisationbranding",
    },
]


def create_permissions(apps, schema_editor):
    Permission = apps.get_model("access_control", "Permission")
    database = schema_editor.connection.alias

    for item in PERMISSIONS:
        Permission.objects.using(database).update_or_create(
            code=item["code"],
            defaults={
                "name": item["name"],
                "description": item["description"],
                "app_label": item["app_label"],
                "model_name": item["model_name"],
            },
        )


def reverse_permissions(apps, schema_editor):
    Permission = apps.get_model("access_control", "Permission")
    RolePermission = apps.get_model("access_control", "RolePermission")
    database = schema_editor.connection.alias

    codes = [item["code"] for item in PERMISSIONS]

    if RolePermission.objects.using(database).filter(
        permission__code__in=codes
    ).exists():
        raise RuntimeError(
            "Cannot remove organisation permissions while they are assigned to roles."
        )

    Permission.objects.using(database).filter(code__in=codes).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("access_control", "0007_correct_platform_payment_permission_models"),
        ("organisations", "0006_organisationapplication_reference"),
    ]

    operations = [
        migrations.RunPython(
            create_permissions,
            reverse_permissions,
        ),
    ]