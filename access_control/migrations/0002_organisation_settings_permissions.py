from django.db import migrations


def create_organisation_settings_permissions(apps, schema_editor):
    """
    Register the organisation settings permissions.

    Existing permission records are updated to the
    canonical definitions rather than duplicated.
    """

    Permission = apps.get_model(
        "access_control",
        "Permission"
    )

    permissions = [
        {
            "code": "organisation.settings.view",
            "name": "View organisation settings",
            "description": (
                "Allows a user to view their organisation's "
                "configuration settings."
            ),
        },
        {
            "code": "organisation.settings.manage",
            "name": "Manage organisation settings",
            "description": (
                "Allows a user to create, update and reset "
                "their organisation's configuration settings."
            ),
        },
    ]

    for permission_data in permissions:
        Permission.objects.update_or_create(
            code=permission_data["code"],
            defaults={
                "name": permission_data["name"],
                "description": permission_data["description"],
                "app_label": "organisations",
                "model_name": "organisationsettings",
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("access_control", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            create_organisation_settings_permissions,
            reverse_code=migrations.RunPython.noop,
        ),
    ]