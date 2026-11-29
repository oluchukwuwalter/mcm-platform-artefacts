from django.db.models import Count
from django.db.models.functions import TruncMonth
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .models import Member


class DashboardAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):

        # ==========================================
        # BASE QUERYSET
        # ==========================================

        members = Member.objects.all()

        # ==========================================
        # OVERVIEW KPIs
        # ==========================================

        total_members = members.count()

        approved = members.filter(
            membership_status="APPROVED"
        ).count()

        pending = members.filter(
            membership_status="PENDING"
        ).count()

        under_review = members.filter(
            membership_status="UNDER_REVIEW"
        ).count()

        rejected = members.filter(
            membership_status="REJECTED"
        ).count()

        certificates = members.filter(
            certificate_file__isnull=False
        ).exclude(
            certificate_file=""
        ).count()

        paid = members.filter(
            payment_status="PAID"
        ).count()

      

        # ==========================================
        # MEMBERS BY STATE
        # ==========================================

        states = list(
            members
            .values("state")
            .annotate(total=Count("id"))
            .order_by("-total")
        )

        states = [
            {
                "name": item["state"] or "Unknown",
                "total": item["total"],
            }
            for item in states
        ]

        # ==========================================
        # MEMBERS BY LGA
        # ==========================================

        lgas = list(
            members
            .values("state", "lga")
            .annotate(total=Count("id"))
            .order_by("-total")
        )

        lgas = [
            {
                "state": item["state"] or "Unknown",
                "name": item["lga"] or "Unknown",
                "total": item["total"],
            }
            for item in lgas
        ]

        # ==========================================
        # MEMBERS BY UNIT
        # ==========================================

        units = list(
            members
            .values("unit")
            .annotate(total=Count("id"))
            .order_by("-total")
        )

        units = [
            {
                "name": item["unit"] or "Unknown",
                "total": item["total"],
            }
            for item in units
        ]

        # ==========================================
        # MEMBERS BY CATEGORY
        # ==========================================

        categories = list(
            members
            .values("membership_category")
            .annotate(total=Count("id"))
            .order_by("-total")
        )

        categories = [
            {
                "name": item["membership_category"] or "Unknown",
                "total": item["total"],
            }
            for item in categories
        ]

        # ==========================================
        # MEMBERS BY STATUS
        # ==========================================

        statuses = list(
            members
            .values("membership_status")
            .annotate(total=Count("id"))
            .order_by("-total")
        )

        statuses = [
            {
                "name": item["membership_status"] or "Unknown",
                "total": item["total"],
            }
            for item in statuses
        ]

        # ==========================================
        # PAYMENT STATUS
        # ==========================================

        payments = list(
            members
            .values("payment_status")
            .annotate(total=Count("id"))
            .order_by("-total")
        )

        payments = [
            {
                "name": item["payment_status"] or "Unknown",
                "total": item["total"],
            }
            for item in payments
        ]

        # ==========================================
        # CERTIFICATE STATUS
        # ==========================================

        certificate_generated = certificates

        certificate_not_generated = (
            total_members - certificate_generated
        )

        certificate_data = [
            {
                "name": "Generated",
                "total": certificate_generated,
            },
            {
                "name": "Not Generated",
                "total": certificate_not_generated,
            },
        ]

        

        # ==========================================
        # REGISTRATION TREND
        # ==========================================

        registration_trend = list(
            members
            .annotate(month=TruncMonth("created_at"))
            .values("month")
            .annotate(total=Count("id"))
            .order_by("month")
        )

        registration_trend = [
            {
                "month": item["month"].strftime("%Y-%m"),
                "total": item["total"],
            }
            for item in registration_trend
            if item["month"]
        ]

        # ==========================================
        # RESPONSE
        # ==========================================

        return Response({

            "overview": {
                "total_members": total_members,
                "approved": approved,
                "pending": pending,
                "under_review": under_review,
                "rejected": rejected,
                "certificates": certificates,
                "paid": paid,
                
            },

            "states": states,

            "lgas": lgas,

            "units": units,

            "categories": categories,

            "statuses": statuses,

            "payments": payments,

            "certificates": certificate_data,

            "registration_trend": registration_trend,
        })