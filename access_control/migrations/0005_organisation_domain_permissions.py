from django.db import migrations


def create_organisation_domain_permissions(apps, schema_editor):
    """
    Register organisation domain-management permissions.
    """

    Permission = apps.get_model(
        "access_control",
        "Permission",
    )

    permissions = [
        {
            "code": "organisation.domain.view",
            "name": "View organisation domains",
            "description": (
                "Allows a user to view registered organisation "
                "domains and their verification status."
            ),
        },
        {
            "code": "organisation.domain.manage",
            "name": "Manage organisation domains",
            "description": (
                "Allows a user to register, verify, promote, "
                "suspend and deactivate organisation domains."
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
                "model_name": "organisationdomain",
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        (
            "access_control",
            "0004_organisation_create_permission",
        ),
        (
            "organisations",
            "0004_remove_organisationdomain_is_verified_and_more",
        ),
    ]

    operations = [
        migrations.RunPython(
            create_organisation_domain_permissions,
            reverse_code=migrations.RunPython.noop,
        ),
    ]