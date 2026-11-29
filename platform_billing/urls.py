from django.urls import path

from platform_billing.views import (
    ApplicantPlanSelectionView,
    PublicSubscriptionCatalogueView,
)


app_name = "platform_billing"

urlpatterns = [
    path(
        "catalogue/",
        PublicSubscriptionCatalogueView.as_view(),
        name="public-catalogue",
    ),
    path(
        "plan-selections/",
        ApplicantPlanSelectionView.as_view(),
        name="applicant-plan-selection",
    ),
]