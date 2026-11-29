from rest_framework import serializers
from .models import Member
#import cloudinary


class MemberRegistrationSerializer(
    serializers.ModelSerializer
):

    class Meta:

        model = Member

        fields = "__all__"

        read_only_fields = [
            "registration_number",
            "membership_status",
            "verification_code",
            "certificate_generated",
            "created_at",
            "updated_at",
            "approved_at",
        ]


class MemberListSerializer(
    serializers.ModelSerializer
):

    has_certificate = (
        serializers.SerializerMethodField()
    )

    certificate_url = (
        serializers.SerializerMethodField()
    )

    passport_photo = serializers.ImageField(
        read_only=True
    )

    class Meta:

        model = Member

        fields = [

            "id",
            "registration_number",
            "full_name",
            "membership_category",
            "phone_number",
            "email",
            "membership_status",
            "payment_status",
            "created_at",
            "state",

            "certificate_generated",

            "has_certificate",

            "certificate_url",
            "passport_photo",
        ]

    def get_has_certificate(
        self,
        obj
    ):

        return bool(
            obj.certificate_file
        )
    def get_certificate_url(self, obj):
        if obj.certificate_file:
            return obj.certificate_file.url
        return None

    # ============================================================
# DETAILED MEMBER REPORT SERIALIZER
# ============================================================

class MemberReportSerializer(
    serializers.ModelSerializer
):

    has_certificate = serializers.SerializerMethodField()

    certificate_url = serializers.SerializerMethodField()

    class Meta:

        model = Member

        fields = [
            "id",
            "registration_number",

            "surname",
            "first_name",
            "other_names",
            "full_name",

            "date_of_birth",

            "phone_number",
            "email",
            "residential_address",

            "state",
            "lga",
            "unit",

            "membership_category",
            "membership_status",

            "business_name",
            "business_address",
            "business_phone",
            "business_email",

            "payment_status",
            "payment_method",
            "payment_reference",
            "amount_paid",

            "certificate_generated",
            "has_certificate",
            "certificate_url",

            "created_at",
            "updated_at",
            "approved_at",
        ]


    def get_has_certificate(self, obj):

        return bool(
            obj.certificate_file
        )


    def get_certificate_url(self, obj):

        if (
            obj.certificate_generated
            and obj.certificate_file
        ):

            try:

                return obj.certificate_file.url

            except Exception:

                return None

        return None