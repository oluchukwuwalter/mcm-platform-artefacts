from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from platform_billing.models import (
    EntitlementDefinition,
    PlanEntitlement,
    SubscriptionPlan,
    SubscriptionPlanVersion,
    SubscriptionPrice,
)


EFFECTIVE_FROM = date(2026, 11, 23)
CURRENCY = "NGN"


ENTITLEMENTS = [
    {
        "key": "ORGANISATION_WEBSITE",
        "name": "CMS-Powered Organisation Website",
        "value_type": "BOOLEAN",
        "description": (
            "Public-facing organisational website with an integrated "
            "content management system and custom-domain support."
        ),
    },
    {
        "key": "MEMBERSHIP_MANAGEMENT",
        "name": "Membership Management",
        "value_type": "BOOLEAN",
        "description": "Management of organisation members.",
    },
    {
        "key": "CERTIFICATE_MANAGEMENT",
        "name": "Certificate Management",
        "value_type": "BOOLEAN",
        "description": (
            "Management, generation and verification of "
            "membership certificates."
        ),
    },
    {
        "key": "CERTIFICATE_TEMPLATE_LIMIT",
        "name": "Certificate Template Limit",
        "value_type": "INTEGER",
        "description": (
            "Maximum number of certificate templates "
            "available to the organisation."
        ),
    },
    {
        "key": "CUSTOM_ORGANISATIONAL_EMAIL",
        "name": "Custom Organisational Email",
        "value_type": "BOOLEAN",
        "description": "Custom organisational email capability.",
    },
]


PLANS = [
    {
        "code": "STARTER",
        "name": "Starter",
        "description": (
            "Annual subscription package for smaller organisations "
            "with membership management, certificate management "
            "and a CMS-powered website with custom-domain support."
        ),
        "display_order": 1,
        "minimum_members": 1,
        "maximum_members": 100,
        "price_per_member": Decimal("5000.00"),
        "minimum_annual_commitment": Decimal("500000.00"),
        "entitlements": {
            "ORGANISATION_WEBSITE": True,
            "MEMBERSHIP_MANAGEMENT": True,
            "CERTIFICATE_MANAGEMENT": True,
            "CERTIFICATE_TEMPLATE_LIMIT": 1,
            "CUSTOM_ORGANISATIONAL_EMAIL": False,
        },
    },
    {
        "code": "PROFESSIONAL",
        "name": "Professional",
        "description": (
            "Annual subscription package for growing organisations "
            "with membership management, a CMS-powered website, "
            "custom-domain support and custom organisational email."
        ),
        "display_order": 2,
        "minimum_members": 1,
        "maximum_members": 2000,
        "price_per_member": Decimal("1000.00"),
        "minimum_annual_commitment": Decimal("1000000.00"),
        "entitlements": {
            "ORGANISATION_WEBSITE": True,
            "MEMBERSHIP_MANAGEMENT": True,
            "CERTIFICATE_MANAGEMENT": True,
            "CERTIFICATE_TEMPLATE_LIMIT": 1,
            "CUSTOM_ORGANISATIONAL_EMAIL": True,
        },
    },
    {
        "code": "ENTERPRISE",
        "name": "Enterprise",
        "description": (
            "Enterprise subscription package with unlimited "
            "membership capacity, five certificate templates, "
            "a CMS-powered website, custom-domain support "
            "and custom organisational email."
        ),
        "display_order": 3,
        "minimum_members": 1,
        "maximum_members": None,
        "price_per_member": Decimal("1000.00"),
        "minimum_annual_commitment": Decimal("2000000.00"),
        "entitlements": {
            "ORGANISATION_WEBSITE": True,
            "MEMBERSHIP_MANAGEMENT": True,
            "CERTIFICATE_MANAGEMENT": True,
            "CERTIFICATE_TEMPLATE_LIMIT": 5,
            "CUSTOM_ORGANISATIONAL_EMAIL": True,
        },
    },
]


class Command(BaseCommand):
    help = (
        "Initialise and update the MCM subscription catalogue "
        "using draft annual subscription plans."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        self.stdout.write("Initialising MCM subscription catalogue...")

        definitions = {}

        # --------------------------------------------------
        # 1. Create or update entitlement definitions
        # --------------------------------------------------

        for item in ENTITLEMENTS:
            definition, created = EntitlementDefinition.objects.get_or_create(
                key=item["key"],
                defaults={
                    "name": item["name"],
                    "value_type": item["value_type"],
                    "description": item["description"],
                    "is_active": True,
                },
            )

            if definition.value_type != item["value_type"]:
                raise CommandError(
                    f"Entitlement {item['key']} has an incompatible "
                    f"value type: {definition.value_type}."
                )

            if (
                definition.name != item["name"]
                or definition.description != item["description"]
                or not definition.is_active
            ):
                definition.name = item["name"]
                definition.description = item["description"]
                definition.is_active = True
                definition.save()

            definitions[item["key"]] = definition

            self.stdout.write(
                f"{'Created' if created else 'Verified/updated'} "
                f"entitlement: {item['key']}"
            )

        # --------------------------------------------------
        # 2. Create or update plans, versions and pricing
        # --------------------------------------------------

        for item in PLANS:

            plan, plan_created = SubscriptionPlan.objects.get_or_create(
                code=item["code"],
                defaults={
                    "name": item["name"],
                    "description": item["description"],
                    "display_order": item["display_order"],
                    "is_active": True,
                },
            )

            if (
                plan.name != item["name"]
                or plan.description != item["description"]
                or plan.display_order != item["display_order"]
                or not plan.is_active
            ):
                plan.name = item["name"]
                plan.description = item["description"]
                plan.display_order = item["display_order"]
                plan.is_active = True
                plan.save()

            version, version_created = (
                SubscriptionPlanVersion.objects.get_or_create(
                    plan=plan,
                    version_number=1,
                    defaults={
                        "status": SubscriptionPlanVersion.Status.DRAFT,
                        "minimum_members": item["minimum_members"],
                        "maximum_members": item["maximum_members"],
                        "billing_interval": (
                            SubscriptionPlanVersion.BillingInterval.ANNUAL
                        ),
                        "effective_from": EFFECTIVE_FROM,
                    },
                )
            )

            # Published and retired versions must never be modified.
            if version.status != SubscriptionPlanVersion.Status.DRAFT:
                raise CommandError(
                    f"{plan.code} version 1 is not DRAFT. "
                    "The catalogue update has been cancelled."
                )

            version.minimum_members = item["minimum_members"]
            version.maximum_members = item["maximum_members"]
            version.billing_interval = (
                SubscriptionPlanVersion.BillingInterval.ANNUAL
            )
            version.effective_from = EFFECTIVE_FROM
            version.save()

            # --------------------------------------------------
            # 3. Create or update NGN pricing
            # --------------------------------------------------

            prices = SubscriptionPrice.objects.filter(
                plan_version=version,
                currency=CURRENCY,
            )

            if prices.count() > 1:
                raise CommandError(
                    f"{plan.code} has multiple NGN pricing records. "
                    "Manual review is required."
                )

            price = prices.first()

            if price is None:
                SubscriptionPrice.objects.create(
                    plan_version=version,
                    currency=CURRENCY,
                    price_per_member=item["price_per_member"],
                    minimum_annual_commitment=(
                        item["minimum_annual_commitment"]
                    ),
                    effective_from=EFFECTIVE_FROM,
                )
                price_action = "created"

            else:
                price.price_per_member = item["price_per_member"]
                price.minimum_annual_commitment = (
                    item["minimum_annual_commitment"]
                )
                price.effective_from = EFFECTIVE_FROM
                price.effective_to = None
                price.save()

                price_action = "updated"

            # --------------------------------------------------
            # 4. Create or update plan entitlements
            # --------------------------------------------------

            for key, value in item["entitlements"].items():

                assignment, assignment_created = (
                    PlanEntitlement.objects.get_or_create(
                        plan_version=version,
                        entitlement_definition=definitions[key],
                        defaults={"value": value},
                    )
                )

                if assignment.value != value:
                    assignment.value = value
                    assignment.save()

            self.stdout.write(
                f"\n{plan.name}: "
                f"{'Created' if plan_created else 'Updated/verified'}"
            )

            self.stdout.write(
                f"  Version: 1 ({version.status}) "
                f"{'[created]' if version_created else '[existing]'}"
            )

            self.stdout.write(
                f"  NGN pricing: {price_action}"
            )

            self.stdout.write(
                "  Entitlements: 5 configured"
            )

        self.stdout.write(
            self.style.SUCCESS(
                "\nSubscription catalogue update completed successfully."
            )
        )

        self.stdout.write(
            self.style.WARNING(
                "All plan versions remain DRAFT. "
                "No plans have been published."
            )
        )