from django.db import models
from datetime import datetime
import uuid


class Member(models.Model):

    # =====================
    # CHOICES
    # =====================

    CATEGORY_CHOICES = [
        ("DISTRIBUTOR", "Distributor"),
        ("RETAILER", "Retailer"),
    ]

    MEMBERSHIP_STATUS = [
        ("PENDING", "Pending"),
        ("UNDER_REVIEW", "Under Review"),
        ("APPROVED", "Approved"),
        ("REJECTED", "Rejected"),
        (
            "CERTIFICATE_GENERATED",
            "Certificate Generated"
        ),
    ]

    PAYMENT_METHOD_CHOICES = [
        ("BANK_TRANSFER", "Bank Transfer"),
        ("PAYSTACK", "Paystack"),
    ]

    PAYMENT_STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("PAID", "Paid"),
        ("FAILED", "Failed"),
    ]

    # =====================
    # MEMBERSHIP INFO
    # =====================

    registration_number = models.CharField(
        max_length=20,
        unique=True,
        blank=True,
        db_index=True
    )

    membership_category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES
    )

    membership_status = models.CharField(
        max_length=50,
        choices=MEMBERSHIP_STATUS,
        default="PENDING"
    )

    certificate_generated = (
        models.BooleanField(
            default=False
        )
    )

    verification_code = (
        models.UUIDField(
            default=uuid.uuid4,
            editable=False,
            unique=True
        )
    )

    # =====================
    # PERSONAL INFORMATION
    # =====================

   
    surname = models.CharField(
    max_length=100,
    blank=True,
    null=True,
    db_index=True
)

    first_name = models.CharField(
    max_length=100,
    blank=True,
    null=True
)

    other_names = models.CharField(
    max_length=150,
    blank=True,
    null=True
)

    full_name = models.CharField(
    max_length=255,
    db_index=True
)

    date_of_birth = models.DateField(
        null=True,
       blank=True
    )

    passport_photo = (
        models.ImageField(
            upload_to=
            "passport_photos/",
            blank=True,
            null=True
        )
    )

    # =====================
    # CONTACT INFORMATION
    # =====================

    phone_number = models.CharField(
        max_length=20,
        db_index=True
    )

    email = models.EmailField(
        blank=True,
        null=True
    )

    residential_address = (
        models.TextField()
    )

    unit = models.CharField(
        max_length=100
    )

    lga = models.CharField(
        max_length=100
    )

    state = models.CharField(
        max_length=100
    )

    # =====================
    # PROFESSIONAL INFO
    # =====================

    occupation = models.CharField(
        max_length=255
    )

    qualification = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    business_name = models.CharField(
        max_length=255,
        blank=True,
        null=True
    )

    business_address = (
        models.TextField(
            blank=True,
            null=True
        )
    )

    business_unit = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    business_lga = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    business_state = models.CharField(
        max_length=100,
        blank=True,
        null=True
    )

    business_phone = models.CharField(
        max_length=20,
        blank=True,
        null=True
    )

    business_email = (
        models.EmailField(
            blank=True,
            null=True
        )
    )

    # =====================
    # REFEREES
    # =====================

    referee1_name = models.CharField(
        max_length=255
    )

    referee1_phone = models.CharField(
        max_length=20,
        blank=True,
        null=True
    )

    referee1_email = (
        models.EmailField(
            blank=True,
            null=True
        )
    )

    referee1_address = (
        models.TextField(
            blank=True,
            null=True
        )
    )

    referee2_name = models.CharField(
        max_length=255
    )

    referee2_phone = models.CharField(
        max_length=20,
        blank=True,
        null=True
    )

    referee2_email = (
        models.EmailField(
            blank=True,
            null=True
        )
    )

    referee2_address = (
        models.TextField(
            blank=True,
            null=True
        )
    )

    # =====================
    # PAYMENT
    # =====================

    payment_method = (
        models.CharField(
            max_length=30,
            choices=
            PAYMENT_METHOD_CHOICES,
            default=
            "BANK_TRANSFER"
        )
    )

    teller_number = (
        models.CharField(
            max_length=100,
            blank=True,
            null=True
        )
    )

    amount_paid = (
        models.DecimalField(
            max_digits=12,
            decimal_places=2,
            default=0
        )
    )

    payment_receipt = (
        models.FileField(
            upload_to=
            "payment_receipts/",
            blank=True,
            null=True
        )
    )

    payment_reference = (
        models.CharField(
            max_length=255,
            blank=True,
            null=True
        )
    )

    payment_status = (
        models.CharField(
            max_length=20,
            choices=
            PAYMENT_STATUS_CHOICES,
            default="PENDING"
        )
    )

    # =====================
    # SYSTEM FIELDS
    # =====================

    created_at = (
        models.DateTimeField(
            auto_now_add=True
        )
    )

    updated_at = (
        models.DateTimeField(
            auto_now=True
        )
    )

    approved_at = (
        models.DateTimeField(
            blank=True,
            null=True
        )
    )

    # =====================
    # AUTO REG NUMBER
    # =====================

    def save(self, *args, **kwargs):

        if not self.registration_number:

            year = datetime.now().strftime("%y")

            latest_member = (
                Member.objects.filter(
                    registration_number__startswith=year
                )
                .order_by(
                    "-registration_number"
                )
                .first()
            )

            if latest_member:

                latest_number = (
                    int(
                        latest_member
                        .registration_number
                        .split("-")[1]
                    ) + 1
                )

            else:
                latest_number = 1

            self.registration_number = (
                f"{year}-"
                f"{latest_number:06d}"
            )

        super().save(
            *args,
            **kwargs
        )

    def __str__(self):
        return (
            f"{self.registration_number}"
            f" - "
            f"{self.full_name}"
        )
    certificate_file = models.FileField(
    upload_to=
    "certificates/",
    blank=True,
    null=True
)

approved_at = models.DateTimeField(
    blank=True,
    null=True
)
legacy_member = models.BooleanField(
    default=False
)

certificate_source = models.CharField(
    max_length=20,
    choices=[
        ("GENERATED", "Generated"),
        ("HARDCOPY", "Hardcopy")
    ],
    default="GENERATED"
)