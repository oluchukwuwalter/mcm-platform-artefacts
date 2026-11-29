from django.db import migrations


def create_organisation_create_permission(apps, schema_editor):
    """
    Register the platform permission for organisation creation.

    Existing permission records are updated rather than duplicated.
    """

    Permission = apps.get_model(
        "access_control",
        "Permission",
    )

    Permission.objects.update_or_create(
        code="organisation.create",
        defaults={
            "name": "Create organisations",
            "description": (
                "Allows an authorised platform administrator "
                "to create organisations and provision their "
                "initial platform subdomains."
            ),
            "app_label": "organisations",
            "model_name": "organisation",
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ("access_control", "0003_organisation_branding_permissions"),
        (
            "organisations",
            "0004_remove_organisationdomain_is_verified_and_more",
        ),
    ]

    operations = [
        migrations.RunPython(
            create_organisation_create_permission,
            reverse_code=migrations.RunPython.noop,
        ),
    ]