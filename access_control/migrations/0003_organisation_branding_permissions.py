from django.db import migrations


def create_organisation_branding_permissions(apps, schema_editor):
    """
    Register organisation branding permissions.

    Existing records are updated rather than duplicated.
    """

    Permission = apps.get_model(
        "access_control",
        "Permission"
    )

    permissions = [
        {
            "code": "organisation.branding.view",
            "name": "View organisation branding",
            "description": (
                "Allows a user to view their organisation's "
                "branding configuration."
            ),
        },
        {
            "code": "organisation.branding.manage",
            "name": "Manage organisation branding",
            "description": (
                "Allows a user to create, update and manage "
                "their organisation's branding assets and colours."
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
                "model_name": "organisationbranding",
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("access_control", "0002_organisation_settings_permissions"),
        ("organisations", "0003_organisationbranding"),
    ]

    operations = [
        migrations.RunPython(
            create_organisation_branding_permissions,
            reverse_code=migrations.RunPython.noop,
        ),
    ]