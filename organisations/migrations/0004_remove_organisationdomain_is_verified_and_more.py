import django.core.validators

from django.db import migrations, models
from django.utils import timezone


def preserve_legacy_domain_verification(apps, schema_editor):
    """
    Preserve legacy is_verified values before removing the field.

    Verified domains become ACTIVE.
    Unverified domains remain PENDING_VERIFICATION.

    Unverified domains cannot remain primary.
    """

    OrganisationDomain = apps.get_model(
        "organisations",
        "OrganisationDomain",
    )

    database_alias = schema_editor.connection.alias

    migration_time = timezone.now()

    domains = OrganisationDomain.objects.using(
        database_alias
    ).all()

    for domain in domains.iterator():

        if domain.is_verified:

            domain.status = "ACTIVE"

            if domain.verified_at is None:
                domain.verified_at = migration_time

        else:

            domain.status = "PENDING_VERIFICATION"
            domain.verified_at = None

            if domain.is_primary:
                domain.is_primary = False

        domain.save(
            using=database_alias,
            update_fields=[
                "status",
                "verified_at",
                "is_primary",
            ],
        )


def restore_legacy_domain_verification(apps, schema_editor):
    """
    Restore the previous Boolean representation if migration
    0004 is reversed.
    """

    OrganisationDomain = apps.get_model(
        "organisations",
        "OrganisationDomain",
    )

    database_alias = schema_editor.connection.alias

    domains = OrganisationDomain.objects.using(
        database_alias
    ).all()

    for domain in domains.iterator():

        domain.is_verified = domain.verified_at is not None

        domain.save(
            using=database_alias,
            update_fields=["is_verified"],
        )


class Migration(migrations.Migration):

    dependencies = [
        ("organisations", "0003_organisationbranding"),
    ]

    operations = [

        migrations.AddField(
            model_name="organisationdomain",
            name="domain_type",
            field=models.CharField(
                choices=[
                    ("PLATFORM_SUBDOMAIN", "Platform subdomain"),
                    ("CUSTOM_DOMAIN", "Custom domain"),
                ],
                default="CUSTOM_DOMAIN",
                max_length=30,
            ),
        ),

        migrations.AddField(
            model_name="organisationdomain",
            name="status",
            field=models.CharField(
                choices=[
                    ("PENDING_VERIFICATION", "Pending verification"),
                    ("ACTIVE", "Active"),
                    ("SUSPENDED", "Suspended"),
                    ("DEACTIVATED", "Deactivated"),
                ],
                default="PENDING_VERIFICATION",
                max_length=30,
            ),
        ),

        migrations.AddField(
            model_name="organisationdomain",
            name="verification_expires_at",
            field=models.DateTimeField(
                blank=True,
                null=True,
            ),
        ),

        migrations.AddField(
            model_name="organisationdomain",
            name="verification_method",
            field=models.CharField(
                choices=[
                    ("SYSTEM", "System verification"),
                    ("DNS_TXT", "DNS TXT verification"),
                ],
                default="DNS_TXT",
                max_length=20,
            ),
        ),

        migrations.AlterField(
            model_name="organisationdomain",
            name="hostname",
            field=models.CharField(
                max_length=253,
                unique=True,
                validators=[
                    django.core.validators.RegexValidator(
                        message="Enter a valid fully qualified hostname.",
                        regex=(
                            r"^(?=.{1,253}$)"
                            r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
                            r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
                        ),
                    ),
                ],
            ),
        ),

        migrations.RunPython(
            preserve_legacy_domain_verification,
            restore_legacy_domain_verification,
        ),

        migrations.RemoveField(
            model_name="organisationdomain",
            name="is_verified",
        ),

        migrations.AddIndex(
            model_name="organisationdomain",
            index=models.Index(
                fields=["organisation", "status"],
                name="ix_orgdomain_org_status",
            ),
        ),

        migrations.AddConstraint(
            model_name="organisationdomain",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    domain_type__in=[
                        "PLATFORM_SUBDOMAIN",
                        "CUSTOM_DOMAIN",
                    ]
                ),
                name="ck_orgdomain_type_valid",
            ),
        ),

        migrations.AddConstraint(
            model_name="organisationdomain",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    status__in=[
                        "PENDING_VERIFICATION",
                        "ACTIVE",
                        "SUSPENDED",
                        "DEACTIVATED",
                    ]
                ),
                name="ck_orgdomain_status_valid",
            ),
        ),

        migrations.AddConstraint(
            model_name="organisationdomain",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        domain_type="PLATFORM_SUBDOMAIN",
                        verification_method="SYSTEM",
                    )
                    |
                    models.Q(
                        domain_type="CUSTOM_DOMAIN",
                        verification_method="DNS_TXT",
                    )
                ),
                name="ck_orgdomain_verify_method",
            ),
        ),

        migrations.AddConstraint(
            model_name="organisationdomain",
            constraint=models.CheckConstraint(
                condition=(
                    ~models.Q(status="ACTIVE")
                    |
                    models.Q(verified_at__isnull=False)
                ),
                name="ck_orgdomain_active_verified",
            ),
        ),

        migrations.AddConstraint(
            model_name="organisationdomain",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(is_primary=False)
                    |
                    models.Q(status="ACTIVE")
                ),
                name="ck_orgdomain_primary_active",
            ),
        ),

    ]