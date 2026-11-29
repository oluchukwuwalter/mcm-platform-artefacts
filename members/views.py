from rest_framework.views import APIView
from rest_framework.response import Response
from django.db.models import Q
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework import status
from django.shortcuts import get_object_or_404
import pandas as pd
import traceback
import os

from .models import Member
from .serializers import (
    MemberRegistrationSerializer,
    MemberListSerializer,
    MemberReportSerializer
)
from .certificate_generator import generate_member_certificate
from rest_framework.pagination import PageNumberPagination
from io import BytesIO
from django.http import HttpResponse
from openpyxl import Workbook


# ============================================
# REGISTER MEMBER VIEW
# ============================================
class RegisterMemberView(APIView):
    permission_classes = [AllowAny]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        print("REQUEST FILES:", request.FILES)
        print("REQUEST DATA:", request.data)

        if 'passport_photo' in request.FILES:
            passport = request.FILES['passport_photo']
            print(f"PASSPORT: {passport.name}, Size: {passport.size} bytes")

        serializer = MemberRegistrationSerializer(data=request.data)

        if serializer.is_valid():
            member = serializer.save()
            
            if member.passport_photo:
                print(f"Passport URL: {member.passport_photo.url}")
                print(f"Passport URL: {member.passport_photo.url}")

            return Response({
                "message": "Registration successful",
                "registration_number": member.registration_number,
                "membership_status": member.membership_status,
                "passport_uploaded": bool(member.passport_photo)
            }, status=status.HTTP_201_CREATED)

        print("Serializer errors:", serializer.errors)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ============================================
# MEMBER LIST VIEW
# ============================================
class MemberListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        members = Member.objects.all().order_by("-created_at")

        # SEARCH
        search = request.GET.get("search")
        if search:
            members = members.filter(
                Q(registration_number__icontains=search) |
                Q(full_name__icontains=search) |
                Q(surname__icontains=search) |
                Q(first_name__icontains=search) |
                Q(phone_number__icontains=search) |
                Q(email__icontains=search) |
                Q(business_name__icontains=search)
            )

        # FILTER STATUS
        status_filter = request.GET.get("status")
        if status_filter:
            if status_filter == "GENERATED_CERTIFICATE":
                members = members.exclude(
                    certificate_file=""
                ).exclude(
                    certificate_file__isnull=True
                )
            else:
                members = members.filter(membership_status=status_filter)

        # FILTER STATE
        state = request.GET.get("state")
        if state:
            members = members.filter(state__iexact=state)

        # FILTER UNIT
        unit = request.GET.get("unit")
        if unit:
            members = members.filter(unit__iexact=unit)

        # DEFAULT LAST 100
        limit = request.GET.get("limit", 100)
        members = members[:int(limit)]

        serializer = MemberListSerializer(members, many=True)
        return Response(serializer.data)


# ============================================
# MEMBER DETAIL VIEW
# ============================================
class MemberDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, member_id):
        try:
            member = Member.objects.get(id=member_id)
            serializer = MemberRegistrationSerializer(member)
            return Response(serializer.data)
        except Member.DoesNotExist:
            return Response({"detail": "Member not found"}, status=404)


# ============================================
# UPDATE MEMBER VIEW
# ============================================
class UpdateMemberView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def patch(self, request, member_id):
        try:
            member = Member.objects.get(id=member_id)
        except Member.DoesNotExist:
            return Response({"detail": "Member not found"}, status=404)

        # TEXT FIELDS
        editable_fields = [
            "full_name", "phone_number", "email", "date_of_birth",
            "state", "lga", "unit", "membership_category",
            "business_name","business_address", "business_phone"
        ]

        for field in editable_fields:
            if field in request.data:
                setattr(member, field, request.data.get(field))

        # PASSPORT UPLOAD
        passport_updated = False
        if "passport_photo" in request.FILES:
            passport = request.FILES["passport_photo"]
            print(f"Updating passport: {passport.name}, Size: {passport.size}")
            
            if member.passport_photo:
                member.passport_photo.delete(save=False)
            
            member.passport_photo = passport
            passport_updated = True

        # REMOVE OLD CERTIFICATE IF PASSPORT CHANGED
        if passport_updated and member.certificate_file:
            member.certificate_generated = False
            member.certificate_file.delete(save=False)
            member.certificate_file = None

        member.save()

        # AUTO REGENERATE CERTIFICATE
        if passport_updated and member.membership_status == "APPROVED":
            try:
                generate_member_certificate(member)
                member.refresh_from_db()
            except Exception as e:
                print("Certificate regeneration failed:", str(e))

        return Response({
            "message": "Member updated successfully",
            "passport_updated": passport_updated
        })


# ============================================
# UPDATE MEMBER STATUS VIEW
# ============================================
class UpdateMemberStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, member_id):
        member = get_object_or_404(Member, id=member_id)
        new_status = request.data.get("membership_status")
        allowed_statuses = ["PENDING", "UNDER_REVIEW", "APPROVED", "REJECTED"]

        if new_status not in allowed_statuses:
            return Response({"error": "Invalid status"}, status=status.HTTP_400_BAD_REQUEST)

        member.membership_status = new_status
        member.save()

        return Response({
            "message": "Status updated",
            "membership_status": member.membership_status
        })


# ============================================
# GENERATE CERTIFICATE VIEW
# ============================================
class GenerateCertificateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, member_id):
        member = get_object_or_404(Member, id=member_id)

        if member.membership_status != "APPROVED":
            return Response({"error": "Member not approved"}, status=status.HTTP_400_BAD_REQUEST)

        certificate_url = generate_member_certificate(member)

        return Response({
            "message": "Certificate generated",
            "certificate_url": certificate_url
        })


# ============================================
# VERIFY MEMBER VIEW (QR/UUID)
# ============================================
class VerifyMemberView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, verification_code):
        try:
            member = Member.objects.get(verification_code=verification_code)
            return Response({
                "valid": True,
                "full_name": member.full_name,
                "registration_number": member.registration_number,
                "membership_category": member.membership_category,
                "membership_status": member.membership_status,
                "passport_photo": request.build_absolute_uri(member.passport_photo.url) if member.passport_photo else None
            })
        except Member.DoesNotExist:
            return Response({"valid": False, "message": "Invalid certificate"}, status=status.HTTP_404_NOT_FOUND)


# ============================================
# PUBLIC VERIFICATION VIEW
# ============================================
class PublicVerificationView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        query = request.GET.get("query", "").strip()
        
        if not query:
            return Response({"status": "INVALID_MEMBER", "valid": False, "message": "Search query required"}, status=400)

        member = Member.objects.filter(registration_number__iexact=query).first()

        if not member:
            return Response({"status": "INVALID_MEMBER", "valid": False, "message": "Invalid Member"}, status=404)

        if member.membership_status == "PENDING":
            return Response({
                "status": "PENDING",
                "valid": False,
                "full_name": member.full_name,
                "registration_number": member.registration_number,
                "message": "Pending. Contact Administrator for registration confirmation and approval."
            })

        if member.membership_status == "APPROVED" and not member.certificate_file:
            return Response({
                "status": "APPROVED_NO_CERTIFICATE",
                "valid": False,
                "full_name": member.full_name,
                "registration_number": member.registration_number,
                "message": "Approved, No Certificate Generated yet. Contact your administrator."
            })

        if member.membership_status == "APPROVED" and member.certificate_file:
            return Response({
                "status": "VALID",
                "valid": True,
                "full_name": member.full_name,
                "registration_number": member.registration_number,
                "membership_category": member.membership_category,
                "membership_status": member.membership_status,
                "certificate_url": request.build_absolute_uri(member.certificate_file.url),
                "passport_photo": request.build_absolute_uri(member.passport_photo.url) if member.passport_photo else None
            })

        return Response({"status": "INVALID_MEMBER", "valid": False, "message": "Invalid Member"})


# ============================================
# BULK IMPORT VIEW
# ============================================
class BulkImportMembersView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        file = request.FILES.get("file")
        if not file:
            return Response({"message": "No file uploaded"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            df = pd.read_excel(file)
            # ============================================
            # CLEAN EXCEL HEADERS
            # ============================================

            df.columns = (
                df.columns
                .str.strip()
                .str.upper()
            )

            print("EXCEL COLUMNS:")
            print(df.columns.tolist())

            imported = 0
            skipped = 0
            failed = 0
            sample_errors = []

            for index, row in df.iterrows():
                try:
                    reg_no = str(row.get("REG_NO", "")).strip()
                    if not reg_no:
                        skipped += 1
                        continue

                    if Member.objects.filter(registration_number=reg_no).exists():
                        skipped += 1
                        continue

                    surname = str(row.get("SURNAME", "")).strip()
                    first_name = str(row.get("FIRST_NAME", "")).strip()
                    other_names = str(row.get("OTHER_NAMES", "")).strip()
                    if other_names.lower() == "nan":
                        other_names = ""

                    full_name = " ".join(filter(None, [surname, first_name, other_names]))

                    dob = row.get("DATE_OF_BIRTH")
                    try:
                        dob = pd.to_datetime(dob, errors="coerce")
                        dob = dob.date() if not pd.isna(dob) else None
                    except Exception:
                        dob = None
                                        # ======================================================
                                        # ======================================================
                    # BUSINESS DATA EXTRACTION FROM EXCEL
                    # ======================================================
                    # Mapping to your exact Excel columns
                    bus_name = (
                         ""
                        if pd.isna(row.get("BUSINESS"))
                        else str(
                            row.get("BUSINESS")
                        ).strip()
                    )

                    bus_address = (
                        ""
                        if pd.isna(row.get("BUSINESS_AD"))
                        else str(
                             row.get("BUSINESS_AD")
                        ).strip()
                    )
                    
                    business_unit = ""
                    business_lga = ""
                    business_state = ""
                    business_phone = ""
                    business_email = ""
                    # ======================================================
                    # ======================================================
                    print(
                        f"Business Name: {bus_name}"
                    )

                    print(
                        f"Business Address: {bus_address}"
                    )


                    Member.objects.create(
                        registration_number=reg_no,
                        surname=surname,
                        first_name=first_name,
                        other_names=other_names,
                        full_name=full_name,
                        membership_category="RETAILER",
                        date_of_birth=dob,
                        phone_number=str(row.get("PHONE_NO", "")).strip(),
                        email=str(row.get("EMAIL", "")).strip(),
                        residential_address=str(row.get("ADDRESS", "")).strip(),
                        unit="LEGACY",
                        lga=str(row.get("LGA", "")).strip(),
                        state=str(row.get("STATE", "")).strip(),
                        occupation="Medicine Vendor",
                        referee1_name="Legacy Import",
                        referee2_name="Legacy Import",
                        membership_status="APPROVED",
                        payment_status="PAID",
                        # ======================================================
                        # BUSINESS DATA SAVED HERE
                        # ======================================================
                        business_name=bus_name,
                        business_address=bus_address,
                        business_unit=business_unit,
                        business_lga=business_lga,
                        business_state=business_state,
                        business_phone=business_phone,
                        business_email=business_email
                    )
                    print(f"✅ Imported REG_NO: {reg_no} | Business: '{bus_name}' | Address: '{bus_address}'")
                    imported += 1

                except Exception as e:
                    failed += 1
                    sample_errors.append(f"Row {index + 2}: {type(e).__name__}: {str(e)}")

            return Response({
                "message": "Import completed",
                "imported": imported,
                "skipped": skipped,
                "failed": failed,
                "sample_errors": sample_errors[:10]
            })

        except Exception as e:
            traceback.print_exc()
            return Response({"message": str(e), "type": type(e).__name__}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ============================================
# MEMBER SEARCH VIEW
# ============================================
class MemberSearchView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        search = request.GET.get("search", "").strip()
        if not search:
            return Response({"detail": "Search value required"}, status=400)

        member = Member.objects.filter(
            Q(registration_number=search) |
            Q(phone_number=search) |
            Q(surname__icontains=search) |
            Q(full_name__icontains=search)
        ).first()

        if not member:
            return Response({"detail": "Member not found"}, status=404)

        serializer = MemberRegistrationSerializer(member)
        data = serializer.data
        data["has_certificate"] = bool(member.certificate_file)
        data["certificate_url"] = member.certificate_file.url if member.certificate_file else None
        data["passport_uploaded"] = bool(member.passport_photo)

        return Response(data)


# ============================================
# FILE CHECK VIEW (DEBUG)
# ============================================
class FileCheckView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.conf import settings
        
        media_root = settings.MEDIA_ROOT
        cert_dir = os.path.join(media_root, 'certificates')
        passport_dir = os.path.join(media_root, 'passport_photos')

        data = {
            "media_root": str(media_root),
            "media_root_exists": os.path.exists(media_root),
            "certificates_dir": str(cert_dir),
            "certificates_exists": os.path.exists(cert_dir),
            "certificates_files": os.listdir(cert_dir) if os.path.exists(cert_dir) else [],
            "passport_dir": str(passport_dir),
            "passport_exists": os.path.exists(passport_dir),
            "passport_files": os.listdir(passport_dir) if os.path.exists(passport_dir) else [],
            "sample_member": None
        }

        member = Member.objects.filter(certificate_file__isnull=False).first() or Member.objects.first()
        if member:
            data["sample_member"] = {
                "id": member.id,
                "name": member.full_name,
                "has_passport": bool(member.passport_photo),
                "passport_path": member.passport_photo.path if member.passport_photo else None,
                "passport_url": member.passport_photo.url if member.passport_photo else None,
                "passport_exists": os.path.exists(member.passport_photo.path) if member.passport_photo else False,
                "has_certificate": bool(member.certificate_file),
                "certificate_path": member.certificate_file.path if member.certificate_file else None,
                "certificate_url": member.certificate_file.url if member.certificate_file else None,
                "certificate_exists": os.path.exists(member.certificate_file.path) if member.certificate_file else False,
            }

        return Response(data)


    # ============================================================
# DETAILED MEMBER REPORT VIEW
# ============================================================

class MemberReportView(APIView):

    permission_classes = [IsAuthenticated]


    def get(self, request):

        queryset = (
            Member.objects
            .all()
            .order_by("-created_at")
        )


        # ====================================================
        # SEARCH
        # ====================================================

        search = (
            request.GET
            .get("search", "")
            .strip()
        )


        if search:

            queryset = queryset.filter(

                Q(
                    registration_number__icontains=
                    search
                )

                |

                Q(
                    full_name__icontains=
                    search
                )

                |

                Q(
                    surname__icontains=
                    search
                )

                |

                Q(
                    first_name__icontains=
                    search
                )

                |

                Q(
                    other_names__icontains=
                    search
                )

                |

                Q(
                    phone_number__icontains=
                    search
                )

                |

                Q(
                    email__icontains=
                    search
                )

                |

                Q(
                    business_name__icontains=
                    search
                )

            )


        # ====================================================
        # STATE
        # ====================================================

        state = (
            request.GET
            .get("state", "")
            .strip()
        )


        if state:

            queryset = queryset.filter(
                state__iexact=state
            )


        # ====================================================
        # LGA
        # ====================================================

        lga = (
            request.GET
            .get("lga", "")
            .strip()
        )


        if lga:

            queryset = queryset.filter(
                lga__iexact=lga
            )


        # ====================================================
        # UNIT
        # ====================================================

        unit = (
            request.GET
            .get("unit", "")
            .strip()
        )


        if unit:

            queryset = queryset.filter(
                unit__iexact=unit
            )


        # ====================================================
        # MEMBERSHIP CATEGORY
        # ====================================================

        category = (
            request.GET
            .get("category", "")
            .strip()
        )


        if category:

            queryset = queryset.filter(
                membership_category__iexact=
                category
            )


        # ====================================================
        # MEMBERSHIP STATUS
        # ====================================================

        membership_status = (
            request.GET
            .get("membership_status", "")
            .strip()
        )


        if membership_status:

            queryset = queryset.filter(
                membership_status__iexact=
                membership_status
            )


        # ====================================================
        # PAYMENT STATUS
        # ====================================================

        payment_status = (
            request.GET
            .get("payment_status", "")
            .strip()
        )


        if payment_status:

            queryset = queryset.filter(
                payment_status__iexact=
                payment_status
            )


        # ====================================================
        # CERTIFICATE STATUS
        # ====================================================

        certificate_status = (
            request.GET
            .get("certificate_status", "")
            .strip()
            .upper()
        )


        if certificate_status == "GENERATED":

            queryset = queryset.exclude(
                certificate_file=""
            ).exclude(
                certificate_file__isnull=True
            )


        elif certificate_status == "NOT_GENERATED":

            queryset = queryset.filter(
                Q(
                    certificate_file=""
                )

                |

                Q(
                    certificate_file__isnull=True
                )
            )


        # ====================================================
        # DATE FROM
        # ====================================================

        date_from = (
            request.GET
            .get("date_from", "")
            .strip()
        )


        if date_from:

            queryset = queryset.filter(
                created_at__date__gte=
                date_from
            )


        # ====================================================
        # DATE TO
        # ====================================================

        date_to = (
            request.GET
            .get("date_to", "")
            .strip()
        )


        if date_to:

            queryset = queryset.filter(
                created_at__date__lte=
                date_to
            )


        # ====================================================
        # TOTAL BEFORE PAGINATION
        # ====================================================

        total_count = queryset.count()


        # ====================================================
        # PAGINATION
        # ====================================================

        try:

            page = int(
                request.GET.get(
                    "page",
                    1
                )
            )

        except ValueError:

            page = 1


        try:

            page_size = int(
                request.GET.get(
                    "page_size",
                    50
                )
            )

        except ValueError:

            page_size = 50


        # Protect the API from excessively large requests

        page_size = max(
            1,
            min(
                page_size,
                200
            )
        )


        if page < 1:

            page = 1


        start = (
            page - 1
        ) * page_size


        end = (
            start +
            page_size
        )


        members = queryset[
            start:end
        ]


        serializer = MemberReportSerializer(
            members,
            many=True
        )


        total_pages = (
            (
                total_count +
                page_size -
                1
            )
            //
            page_size
        )


        return Response({

            "results":
                serializer.data,

            "pagination": {

                "page":
                    page,

                "page_size":
                    page_size,

                "total":
                    total_count,

                "total_pages":
                    total_pages,

                "has_next":
                    page <
                    total_pages,

                "has_previous":
                    page >
                    1,

            },

            "filters": {

                "search":
                    search,

                "state":
                    state,

                "lga":
                    lga,

                "unit":
                    unit,

                "category":
                    category,

                "membership_status":
                    membership_status,

                "payment_status":
                    payment_status,

                "certificate_status":
                    certificate_status,

                "date_from":
                    date_from,

                "date_to":
                    date_to,

            }

        })


class MemberReportExcelExportView(APIView):
    """
    Export all members matching the supplied report filters to Excel.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Member.objects.all().order_by("-created_at")

        # ---------------------------------------------------------
        # Search
        # ---------------------------------------------------------
        search = request.GET.get("search", "").strip()

        if search:
            queryset = queryset.filter(
                Q(registration_number__icontains=search)
                | Q(full_name__icontains=search)
                | Q(surname__icontains=search)
                | Q(first_name__icontains=search)
                | Q(other_names__icontains=search)
                | Q(phone_number__icontains=search)
                | Q(email__icontains=search)
                | Q(business_name__icontains=search)
            )

        # ---------------------------------------------------------
        # Geographic filters
        # ---------------------------------------------------------
        state = request.GET.get("state", "").strip()
        lga = request.GET.get("lga", "").strip()
        unit = request.GET.get("unit", "").strip()

        if state:
          queryset = queryset.filter(state__iexact=state)

        if lga:
           queryset = queryset.filter(lga__iexact=lga)

        if unit:
           queryset = queryset.filter(unit__iexact=unit)

        # ---------------------------------------------------------
        # Membership filters
        # ---------------------------------------------------------
        category = request.GET.get("category", "").strip()
        membership_status = request.GET.get(
            "membership_status",
            ""
        ).strip()

        payment_status = request.GET.get(
            "payment_status",
            ""
        ).strip()

        certificate_status = request.GET.get(
            "certificate_status",
            ""
        ).strip()

        if category:
            queryset = queryset.filter(
                membership_category=category
            )

        if membership_status:
            queryset = queryset.filter(
                membership_status=membership_status
            )

        if payment_status:
            queryset = queryset.filter(
                payment_status=payment_status
            )

        # ---------------------------------------------------------
        # Certificate filter
        # ---------------------------------------------------------
        if certificate_status == "GENERATED":
            queryset = queryset.filter(
                certificate_file__isnull=False
            ).exclude(
                certificate_file=""
            )

        elif certificate_status == "NOT_GENERATED":
            queryset = queryset.filter(
                Q(certificate_file__isnull=True)
                | Q(certificate_file="")
            )

        # ---------------------------------------------------------
        # Date filters
        # ---------------------------------------------------------
        date_from = request.GET.get("date_from", "").strip()
        date_to = request.GET.get("date_to", "").strip()

        if date_from:
            queryset = queryset.filter(
                created_at__date__gte=date_from
            )

        if date_to:
            queryset = queryset.filter(
                created_at__date__lte=date_to
            )

        # ---------------------------------------------------------
        # Create Excel workbook
        # ---------------------------------------------------------
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Member Report"

        headers = [
            "Registration No.",
            "Surname",
            "First Name",
            "Other Names",
            "Full Name",
            "Date of Birth",
            "Phone Number",
            "Email",
            "Residential Address",
            "State",
            "LGA",
            "Unit",
            "Membership Category",
            "Membership Status",
            "Business Name",
            "Business Address",
            "Business Phone",
            "Business Email",
            "Payment Status",
            "Payment Method",
            "Payment Reference",
            "Amount Paid",
            "Certificate Generated",
            "Certificate File",
            "Date Registered",
            "Last Updated",
            "Approved At",
        ]

        worksheet.append(headers)

        # ---------------------------------------------------------
        # Write member records
        # ---------------------------------------------------------
        for member in queryset.iterator():
            certificate_exists = (
                bool(member.certificate_file)
            )

            certificate_url = ""

            if certificate_exists:
                try:
                    certificate_url = member.certificate_file.url
                except Exception:
                    certificate_url = ""

            worksheet.append([
                member.registration_number or "",
                member.surname or "",
                member.first_name or "",
                member.other_names or "",
                member.full_name or "",
                member.date_of_birth.isoformat()
                if member.date_of_birth
                else "",
                member.phone_number or "",
                member.email or "",
                member.residential_address or "",
                member.state or "",
                member.lga or "",
                member.unit or "",
                member.membership_category or "",
                member.membership_status or "",
                member.business_name or "",
                member.business_address or "",
                member.business_phone or "",
                member.business_email or "",
                member.payment_status or "",
                member.payment_method or "",
                member.payment_reference or "",
                member.amount_paid or "",
                "Yes" if certificate_exists else "No",
                certificate_url,
                member.created_at.strftime("%Y-%m-%d %H:%M:%S")
                if member.created_at
                else "",
                member.updated_at.strftime("%Y-%m-%d %H:%M:%S")
                if member.updated_at
                else "",
                member.approved_at.strftime("%Y-%m-%d %H:%M:%S")
                if member.approved_at
                else "",
            ])

        # ---------------------------------------------------------
        # Format worksheet
        # ---------------------------------------------------------
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions

        # Set useful column widths
        column_widths = {
            "A": 18,
            "B": 18,
            "C": 18,
            "D": 18,
            "E": 28,
            "F": 15,
            "G": 18,
            "H": 28,
            "I": 35,
            "J": 18,
            "K": 22,
            "L": 18,
            "M": 22,
            "N": 22,
            "O": 30,
            "P": 35,
            "Q": 18,
            "R": 28,
            "S": 18,
            "T": 18,
            "U": 25,
            "V": 15,
            "W": 20,
            "X": 45,
            "Y": 22,
            "Z": 22,
            "AA": 22,
        }

        for column, width in column_widths.items():
            worksheet.column_dimensions[column].width = width

        # ---------------------------------------------------------
        # Generate response
        # ---------------------------------------------------------
        output = BytesIO()
        workbook.save(output)
        output.seek(0)

        response = HttpResponse(
            output.getvalue(),
            content_type=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
        )

        response[
            "Content-Disposition"
        ] = (
            'attachment; '
            'filename="NAPPMED_Member_Report.xlsx"'
        )

        return response