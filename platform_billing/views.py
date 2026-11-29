"""
Platform Billing API Views.
"""

from datetime import date

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.dateparse import parse_date
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from platform_billing.services.catalogue_service import (
    get_public_subscription_catalogue,
)
from platform_billing.services.plan_selection import (
    create_applicant_plan_selection,
)


class PublicSubscriptionCatalogueView(APIView):
    """
    Public read-only subscription plan catalogue.

    GET /api/v1/billing/catalogue/?currency=NGN

    Optional:
        effective_date=YYYY-MM-DD
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    http_method_names = ["get", "head", "options"]

    def get(self, request):

        currency = request.query_params.get("currency")

        if not currency:
            return Response(
                {
                    "detail": "The currency query parameter is required."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        effective_date_value = request.query_params.get(
            "effective_date"
        )

        effective_date = None

        if effective_date_value is not None:
            effective_date = parse_date(effective_date_value)

            if effective_date is None:
                return Response(
                    {
                        "detail": (
                            "effective_date must use YYYY-MM-DD format."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        try:
            catalogue = get_public_subscription_catalogue(
                currency=currency,
                effective_date=effective_date,
            )

        except DjangoValidationError as exc:
            return Response(
                {
                    "detail": exc.messages,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "currency": currency.strip().upper(),
                "effective_date": (effective_date or timezone.localdate()).isoformat(),
                "billing_interval": "ANNUAL",
                "count": len(catalogue),
                "results": catalogue,
            },
            status=status.HTTP_200_OK,
        )


class ApplicantPlanSelectionView(APIView):
    """
    Public applicant subscription plan selection.

    POST /api/v1/billing/plan-selections/
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    renderer_classes = [JSONRenderer]

    http_method_names = ["post", "options"]

    def post(self, request):

        plan_version_id = request.data.get("plan_version_id")
        currency = request.data.get("currency")

        if not plan_version_id:
            return Response(
                {"detail": "plan_version_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not currency:
            return Response(
                {"detail": "currency is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            selection = create_applicant_plan_selection(
                plan_version_id=plan_version_id,
                currency=currency,
            )

        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "reference": str(selection.reference),
                "status": selection.status,
                "plan": {
                    "code": selection.plan_version.plan.code,
                    "name": selection.plan_version.plan.name,
                    "version": selection.plan_version.version_number,
                },
                "billing": {
                    "interval": selection.plan_version.billing_interval,
                    "currency": selection.currency,
                    "price_per_member": (
                        selection.subscription_price.price_per_member
                    ),
                    "minimum_annual_commitment": (
                        selection.subscription_price.minimum_annual_commitment
                    ),
                },
                "expires_at": selection.expires_at.isoformat(),
            },
            status=status.HTTP_201_CREATED,
        )