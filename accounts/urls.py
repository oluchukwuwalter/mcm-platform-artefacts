from django.urls import path

from rest_framework_simplejwt.views import TokenRefreshView

from accounts.views import (
    RequestRegistrationOTPView,
    VerifyRegistrationOTPView,
    CompleteRegistrationView,
    ApplicantLoginView,
    ApplicantProfileView,
    ApplicantLogoutView,
    RequestPasswordResetOTPView,
    VerifyPasswordResetOTPView,
    CompletePasswordResetView,
)

urlpatterns = [
    # Applicant registration
    path(
        "register/request-otp/",
        RequestRegistrationOTPView.as_view(),
        name="registration-request-otp",
    ),

    path(
        "register/verify-otp/",
        VerifyRegistrationOTPView.as_view(),
        name="registration-verify-otp",
    ),

    path(
        "register/complete/",
        CompleteRegistrationView.as_view(),
        name="registration-complete",
    ),

    # Applicant authentication
    path(
        "login/",
        ApplicantLoginView.as_view(),
        name="applicant-login",
    ),

    # JWT token refresh
    path(
        "token/refresh/",
        TokenRefreshView.as_view(),
        name="token-refresh",
    ),
    path(
        "me/",
        ApplicantProfileView.as_view(),
        name="applicant-profile",
    ),
        # Applicant logout
    path(
        "logout/",
        ApplicantLogoutView.as_view(),
        name="applicant-logout",
    ),

    # Password reset
path(
    "password-reset/request-otp/",
    RequestPasswordResetOTPView.as_view(),
    name="password-reset-request-otp",
),

path(
    "password-reset/verify-otp/",
    VerifyPasswordResetOTPView.as_view(),
    name="password-reset-verify-otp",
),

path(
    "password-reset/complete/",
    CompletePasswordResetView.as_view(),
    name="password-reset-complete",
),
]