import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower
from .managers import UserManager

class User(AbstractUser):
    username = None
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254, unique=True)
    phone_number = models.CharField(max_length=30, blank=True, null=True)
    email_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        db_table = "accounts_user"
        constraints = [
            models.UniqueConstraint(Lower("email"), name="uq_accounts_user_email_lower"),
        ]
        indexes = [
            models.Index(fields=["is_active"], name="ix_accounts_user_active"),
            models.Index(fields=["date_joined"], name="ix_accounts_user_joined"),
        ]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.email


class EmailVerificationChallenge(models.Model):

    class Purpose(models.TextChoices):
        REGISTRATION = "REGISTRATION", "Registration"
        PASSWORD_RESET = "PASSWORD_RESET", "Password Reset"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    email = models.EmailField(
        max_length=254,
        db_index=True,
    )

    purpose = models.CharField(
        max_length=20,
        choices=Purpose.choices,
        default=Purpose.REGISTRATION,
    )

    code_hash = models.CharField(
        max_length=128,
    )

    expires_at = models.DateTimeField()

    verified_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    consumed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    attempts = models.PositiveSmallIntegerField(
        default=0,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        db_table = "accounts_email_verification_challenge"

        indexes = [
            models.Index(
                fields=["email", "purpose", "created_at"],
                name="ix_accounts_otp_email_purpose",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} - {self.purpose}"

class EmailOTPRequestLimit(models.Model):
    """
    Tracks OTP requests independently for each email
    address and verification purpose.

    Provides persistent, database-backed rate limiting.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    email = models.EmailField(max_length=254)

    purpose = models.CharField(
        max_length=20,
        choices=EmailVerificationChallenge.Purpose.choices,
        default=EmailVerificationChallenge.Purpose.REGISTRATION,
    )

    window_started_at = models.DateTimeField()

    request_count = models.PositiveSmallIntegerField(default=0)

    last_requested_at = models.DateTimeField()

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "accounts_email_otp_request_limit"

        constraints = [
            models.UniqueConstraint(
                fields=["email", "purpose"],
                name="uq_accounts_otp_email_purpose",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} - {self.purpose}"