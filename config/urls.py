from django.contrib import admin
from django.urls import include, path


urlpatterns = [
    path(
        "admin/",
        admin.site.urls,
    ),

    path(
        "api/v1/accounts/",
        include("accounts.urls"),
    ),

    path(
        "api/v1/documents/",
        include("documents.urls"),
    ),

    path(
        "api/v1/organisations/",
        include("organisations.urls"),
    ),

    path(
        "api/v1/billing/",
        include("platform_billing.urls"),
    ),
]