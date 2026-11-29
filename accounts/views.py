import logging

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone

from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.models import User, EmailVerificationChallenge

from accounts.serializers import (
    RequestRegistrationOTPSerializer,
    VerifyRegistrationOTPSerializer,
    CompleteRegistrationSerializer,
    ApplicantLoginSerializer,
    ApplicantProfileSerializer,
    ApplicantLogoutSerializer,
    RequestPasswordResetOTPSerializer,
    VerifyPasswordResetOTPSerializer,
    CompletePasswordResetSerializer,
)

from accounts.turnstile_services import (
    verify_turnstile_token,
    TurnstileVerificationError,
)
from accounts.email_services import (
    send_registration_otp,
    send_password_reset_otp,
)

from accounts.verification_services import verify_email_otp

from accounts.authentication_services import (
    complete_applicant_registration,
    issue_authentication_tokens,
)

from platform_billing.models import ApplicantPlanSelection


logger = logging.getLogger(__name__)


# =========================================================
# CAPTCHA VALIDATION
# =========================================================

def verify_registration_captcha(captcha_token):
    if settings.MCM_TEMP_DISABLE_BACKEND_CAPTCHA is True:
        logger.warning(
            "TEMPORARY DIAGNOSTIC: backend Turnstile CAPTCHA verification is bypassed."
        )
        return None

    try:
        verified = verify_turnstile_token(captcha_token)

    except TurnstileVerificationError:
        return Response(
            {
                "detail": (
                    "CAPTCHA verification is temporarily unavailable."
                )
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    if not verified:
        return Response(
            {
                "detail": (
                    "CAPTCHA verification failed. Please try again."
                )
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    return None


# =========================================================
# REGISTRATION: REQUEST EMAIL OTP
# =========================================================

class RequestRegistrationOTPView(APIView):

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "registration_otp_request"

    def post(self, request):

        serializer = RequestRegistrationOTPSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        selection_reference = serializer.validated_data[
            "selection_reference"
        ]

        captcha_error = verify_registration_captcha(
            serializer.validated_data["captcha_token"]
        )

        if captcha_error:
            return captcha_error

        generic_response = {
            "detail": (
                "If the address is eligible, "
                "a verification code will be sent."
            ),
            "email": email,
        }

        # Preserve account-enumeration protection.
        if User.objects.filter(email__iexact=email).exists():
            return Response(
                generic_response,
                status=status.HTTP_200_OK,
            )

        expired_selection = False

        try:
            with transaction.atomic():

                selection = (
                    ApplicantPlanSelection.objects
                    .select_for_update()
                    .filter(reference=selection_reference)
                    .first()
                )

                if selection is None:
                    raise DjangoValidationError(
                        "The selected subscription plan could not be found."
                    )

                if selection.expires_at <= timezone.now():

                    selection.status = (
                        ApplicantPlanSelection.Status.EXPIRED
                    )

                    selection.save(
                        update_fields=["status"]
                    )

                    expired_selection = True

                elif selection.status not in [
                    ApplicantPlanSelection.Status.SELECTED,
                    ApplicantPlanSelection.Status.REGISTRATION_PENDING,
                ]:
                    raise DjangoValidationError(
                        "This subscription plan selection is no longer available."
                    )

                elif (
                    selection.applicant_email
                    and selection.applicant_email.lower() != email.lower()
                ):
                    raise DjangoValidationError(
                        "This subscription plan selection is associated with another email address."
                    )

                else:
                    selection.applicant_email = email
                    selection.status = (
                        ApplicantPlanSelection.Status.REGISTRATION_PENDING
                    )

                    selection.save(
                        update_fields=[
                            "applicant_email",
                            "status",
                        ]
                    )

        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if expired_selection:
            return Response(
                {
                    "detail": (
                        "The selected subscription plan has expired. "
                        "Please select a plan again."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            send_registration_otp(email)

        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        except Exception:
            return Response(
                {
                    "detail": (
                        "Unable to send the verification code at this time."
                    )
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        generic_response["selection_reference"] = str(
            selection.reference
        )

        return Response(
            generic_response,
            status=status.HTTP_200_OK,
        )


# =========================================================
# REGISTRATION: VERIFY EMAIL OTP
# =========================================================

class VerifyRegistrationOTPView(APIView):

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "registration_otp_verify"

    def post(self, request):

        serializer = VerifyRegistrationOTPSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        selection_reference = serializer.validated_data[
            "selection_reference"
        ]
        otp = serializer.validated_data["otp"]

        captcha_error = verify_registration_captcha(
            serializer.validated_data["captcha_token"]
        )

        if captcha_error:
            return captcha_error

        expired_selection = False

        try:
            with transaction.atomic():

                selection = (
                    ApplicantPlanSelection.objects
                    .select_for_update()
                    .filter(
                        reference=selection_reference,
                        applicant_email__iexact=email,
                        status=(
                            ApplicantPlanSelection.Status.REGISTRATION_PENDING
                        ),
                    )
                    .first()
                )

                if selection is None:
                    raise DjangoValidationError(
                        "The subscription plan selection is invalid or is not associated with this email address."
                    )

                if selection.expires_at <= timezone.now():

                    selection.status = (
                        ApplicantPlanSelection.Status.EXPIRED
                    )

                    selection.save(
                        update_fields=["status"]
                    )

                    expired_selection = True

        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if expired_selection:
            return Response(
                {
                    "detail": (
                        "The selected subscription plan has expired. "
                        "Please select a plan again."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Deliberately outside the selection transaction.
        # Failed OTP attempts must be committed by the verification service.
        try:
            verify_email_otp(
                email=email,
                otp=otp,
            )

        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "detail": "Email address verified successfully.",
                "selection_reference": str(selection.reference),
            },
            status=status.HTTP_200_OK,
        )


# =========================================================
# REGISTRATION: COMPLETE APPLICANT ACCOUNT
# =========================================================

class CompleteRegistrationView(APIView):

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "registration_complete"

    def post(self, request):

        serializer = CompleteRegistrationSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        captcha_error = verify_registration_captcha(
            serializer.validated_data["captcha_token"]
        )

        if captcha_error:
            return captcha_error

        try:
            result = complete_applicant_registration(
                email=serializer.validated_data["email"],
                first_name=serializer.validated_data["first_name"],
                last_name=serializer.validated_data["last_name"],
                password=serializer.validated_data["password"],
                selection_reference=serializer.validated_data[
                    "selection_reference"
                ],
            )

        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "detail": "Applicant account created successfully.",
                "user": {
                    "id": str(result["user"].id),
                    "email": result["user"].email,
                    "first_name": result["user"].first_name,
                    "last_name": result["user"].last_name,
                },
                "selection": {
                    "reference": str(result["selection"].reference),
                    "status": result["selection"].status,
                },
                "tokens": {
                    "access": result["access"],
                    "refresh": result["refresh"],
                },
            },
            status=status.HTTP_201_CREATED,
        )


# =========================================================
# APPLICANT LOGIN
# =========================================================

class ApplicantLoginView(APIView):

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "applicant_login"

    def post(self, request):

        serializer = ApplicantLoginSerializer(
            data=request.data,
            context={"request": request},
        )

        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]

        try:
            tokens = issue_authentication_tokens(user)

        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "detail": "Login successful.",
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                },
                "tokens": tokens,
            },
            status=status.HTTP_200_OK,
        )


# =========================================================
# AUTHENTICATED APPLICANT PROFILE
# =========================================================

class ApplicantProfileView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        serializer = ApplicantProfileSerializer(request.user)

        return Response(
            {
                "detail": (
                    "Applicant profile retrieved successfully."
                ),
                "user": serializer.data,
            },
            status=status.HTTP_200_OK,
        )


# =========================================================
# AUTHENTICATED APPLICANT LOGOUT
# =========================================================

class ApplicantLogoutView(APIView):

    permission_classes = [IsAuthenticated]

    def post(self, request):

        serializer = ApplicantLogoutSerializer(
            data=request.data,
            context={"request": request},
        )

        serializer.is_valid(raise_exception=True)

        result = serializer.save()

        return Response(
            result,
            status=status.HTTP_200_OK,
        )

# =========================================================
# PASSWORD RESET: REQUEST OTP
# =========================================================

class RequestPasswordResetOTPView(APIView):

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset_request"

    def post(self, request):

        serializer = RequestPasswordResetOTPSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]

        generic_response = {
            "detail": (
                "If the account is eligible, "
                "a password-reset code will be sent."
            )
        }

        user_exists = User.objects.filter(
            email__iexact=email,
            is_active=True,
            email_verified=True,
        ).exists()

        if user_exists:
            try:
                send_password_reset_otp(email)
            except Exception:
                # Do not expose account existence or email delivery errors.
                pass

        return Response(
            generic_response,
            status=status.HTTP_200_OK,
        )


# =========================================================
# PASSWORD RESET: VERIFY OTP
# =========================================================

class VerifyPasswordResetOTPView(APIView):

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset_verify"

    def post(self, request):

        serializer = VerifyPasswordResetOTPSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        otp = serializer.validated_data["otp"]

        eligible_user = User.objects.filter(
            email__iexact=email,
            is_active=True,
            email_verified=True,
        ).exists()

        if not eligible_user:
            return Response(
                {"detail": "Invalid or expired verification code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            verify_email_otp(
                email=email,
                otp=otp,
                purpose=EmailVerificationChallenge.Purpose.PASSWORD_RESET,
            )

        except DjangoValidationError:
            return Response(
                {"detail": "Invalid or expired verification code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {"detail": "Password-reset code verified successfully."},
            status=status.HTTP_200_OK,
        )


# =========================================================
# PASSWORD RESET: COMPLETE
# =========================================================

class CompletePasswordResetView(APIView):

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset_complete"

    def post(self, request):

        serializer = CompletePasswordResetSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        password = serializer.validated_data["password"]

        now = timezone.now()

        try:
            with transaction.atomic():

                user = (
                    User.objects
                    .select_for_update()
                    .filter(
                        email__iexact=email,
                        is_active=True,
                        email_verified=True,
                    )
                    .first()
                )

                if user is None:
                    raise DjangoValidationError(
                        "The password-reset request is invalid or expired."
                    )

                challenge = (
                    EmailVerificationChallenge.objects
                    .select_for_update()
                    .filter(
                        email=email,
                        purpose=(
                            EmailVerificationChallenge.Purpose.PASSWORD_RESET
                        ),
                        verified_at__isnull=False,
                        consumed_at__isnull=True,
                        expires_at__gt=now,
                    )
                    .order_by("-verified_at")
                    .first()
                )

                if challenge is None:
                    raise DjangoValidationError(
                        "The password-reset request is invalid or expired."
                    )

                user.set_password(password)
                user.save(update_fields=["password", "updated_at"])

                challenge.consumed_at = now
                challenge.save(update_fields=["consumed_at"])

        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "detail": (
                    "Your password has been changed successfully. "
                    "Please log in with your new password."
                )
            },
            status=status.HTTP_200_OK,
        )
