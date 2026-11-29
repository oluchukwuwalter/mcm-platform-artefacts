from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from django.db import transaction
from django.utils import timezone


class RequestRegistrationOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()
    selection_reference = serializers.UUIDField()

    captcha_token = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
        max_length=2048,
    )
    

    def validate_email(self, value):
        return value.strip().lower()


class VerifyRegistrationOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()
    selection_reference = serializers.UUIDField()

    captcha_token = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
        max_length=2048,
    )

    otp = serializers.RegexField(
        regex=r"^\d{6}$",
        error_messages={
            "invalid": "Enter a valid six-digit verification code."
        },
    )
    

    def validate_email(self, value):
        return value.strip().lower()


class CompleteRegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField()
    selection_reference = serializers.UUIDField()

    captcha_token = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
        max_length=2048,
    )

    first_name = serializers.CharField(
        max_length=150,
        trim_whitespace=True,
    )

    last_name = serializers.CharField(
        max_length=150,
        trim_whitespace=True,
    )

    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    password_confirm = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    

    def validate_email(self, value):
        return value.strip().lower()

    def validate(self, attrs):

        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({
                "password_confirm": "The passwords do not match."
            })

        try:
            validate_password(attrs["password"])

        except DjangoValidationError as exc:
            raise serializers.ValidationError({
                "password": list(exc.messages)
            })

        return attrs


# ==================================================
# APPLICANT LOGIN SERIALIZER
# ==================================================

class ApplicantLoginSerializer(serializers.Serializer):

    email = serializers.EmailField()

    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate_email(self, value):
        return value.strip().lower()

    def validate(self, attrs):

        email = attrs["email"]
        password = attrs["password"]

        user = authenticate(
            request=self.context.get("request"),
            email=email,
            password=password,
        )

        if user is None:
            raise serializers.ValidationError({
                "detail": "Invalid email address or password."
            })

        if not user.is_active:
            raise serializers.ValidationError({
                "detail": "Invalid email address or password."
            })

        if not user.email_verified:
            raise serializers.ValidationError({
                "detail": "Invalid email address or password."
            })

        attrs["user"] = user

        return attrs



# ==================================================
# PASSWORD RESET SERIALIZERS
# ==================================================

class RequestPasswordResetOTPSerializer(serializers.Serializer):

    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class VerifyPasswordResetOTPSerializer(serializers.Serializer):

    email = serializers.EmailField()

    otp = serializers.RegexField(
        regex=r"^\d{6}$",
        error_messages={
            "invalid": "Enter a valid six-digit verification code."
        },
    )

    def validate_email(self, value):
        return value.strip().lower()


class CompletePasswordResetSerializer(serializers.Serializer):

    email = serializers.EmailField()

    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    password_confirm = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate_email(self, value):
        return value.strip().lower()

    def validate(self, attrs):

        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({
                "password_confirm": "The passwords do not match."
            })

        try:
            validate_password(attrs["password"])

        except DjangoValidationError as exc:
            raise serializers.ValidationError({
                "password": list(exc.messages)
            })

        return attrs

    
# ==================================================
# APPLICANT PROFILE SERIALIZER
# ==================================================

class ApplicantProfileSerializer(serializers.Serializer):

    id = serializers.UUIDField(read_only=True)

    email = serializers.EmailField(read_only=True)

    first_name = serializers.CharField(read_only=True)

    last_name = serializers.CharField(read_only=True)

    email_verified = serializers.BooleanField(read_only=True)

    date_joined = serializers.DateTimeField(read_only=True)

    created_at = serializers.DateTimeField(read_only=True)
# ==================================================
# APPLICANT LOGOUT SERIALIZER
# ==================================================

class ApplicantLogoutSerializer(serializers.Serializer):

    refresh = serializers.CharField(
        write_only=True,
        trim_whitespace=True,
    )

    def validate(self, attrs):

        raw_refresh = attrs["refresh"]

        try:
            refresh_token = RefreshToken(raw_refresh)

        except TokenError:
            raise serializers.ValidationError({
                "refresh": "Invalid or expired refresh token."
            })

        request = self.context.get("request")

        if request is None or not request.user.is_authenticated:
            raise serializers.ValidationError({
                "detail": "Authentication is required."
            })

        token_user_id = str(refresh_token.get("user_id"))

        authenticated_user_id = str(request.user.pk)

        if token_user_id != authenticated_user_id:
            raise serializers.ValidationError({
                "refresh": "The refresh token does not belong to this account."
            })

        attrs["refresh_token"] = refresh_token

        return attrs

    def save(self, **kwargs):

        refresh_token = self.validated_data["refresh_token"]

        try:
            refresh_token.blacklist()

        except TokenError:
            raise serializers.ValidationError({
                "refresh": "Unable to invalidate this refresh token."
            })

        return {
            "detail": "Logout successful."
        }