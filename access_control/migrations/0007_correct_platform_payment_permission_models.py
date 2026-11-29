from django.db import migrations


MODEL_NAME_CHANGES = {
    "billing.payment.submit": (
        "paymentsubmission",
        "platformpayment",
    ),
    "billing.payment.view": (
        "paymentsubmission",
        "platformpayment",
    ),
    "billing.payment.verify": (
        "paymentsubmission",
        "platformpayment",
    ),
    "billing.payment.allocate": (
        "paymentallocation",
        "platformpaymentallocation",
    ),
    "billing.payment.reverse": (
        "paymentallocation",
        "platformpaymentallocation",
    ),
}


def update_permission_models(apps, schema_editor, reverse=False):
    Permission = apps.get_model(
        "access_control",
        "Permission",
    )

    database = schema_editor.connection.alias

    for code, (old_name, new_name) in MODEL_NAME_CHANGES.items():

        expected_name = new_name if reverse else old_name
        target_name = old_name if reverse else new_name

        permission = Permission.objects.using(database).filter(
            code=code
        ).first()

        if permission is None:
            raise RuntimeError(
                f"Required permission does not exist: {code}"
            )

        if permission.model_name != expected_name:
            raise RuntimeError(
                f"Unexpected model name for {code}: "
                f"expected {expected_name}, "
                f"found {permission.model_name}"
            )

        Permission.objects.using(database).filter(
            pk=permission.pk
        ).update(
            model_name=target_name
        )


def correct_permission_models(apps, schema_editor):
    update_permission_models(
        apps,
        schema_editor,
        reverse=False,
    )


def reverse_permission_models(apps, schema_editor):
    update_permission_models(
        apps,
        schema_editor,
        reverse=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        (
            "access_control",
            "0006_platform_billing_permissions",
        ),
    ]

    operations = [
        migrations.RunPython(
            correct_permission_models,
            reverse_code=reverse_permission_models,
        ),
    ]