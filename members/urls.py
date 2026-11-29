from django.urls import path

from .views import (
    RegisterMemberView,
    MemberListView,
    UpdateMemberStatusView,
    GenerateCertificateView,
    VerifyMemberView,
    PublicVerificationView,
    BulkImportMembersView,
    MemberDetailView,
    UpdateMemberView,
    MemberSearchView,
    MemberReportView,
    MemberReportExcelExportView,
    FileCheckView  # <-- Added this import
)

from .analytics_views import DashboardAnalyticsView

urlpatterns = [

    # REGISTER MEMBER
    path(
        "register/",
        RegisterMemberView.as_view()
    ),

    # LIST MEMBERS
    path(
        "",
        MemberListView.as_view()
    ),

    # UPDATE STATUS
    path(
        "<int:member_id>/update-status/",
        UpdateMemberStatusView.as_view()
    ),

    # GENERATE CERTIFICATE
    path(
        "<int:member_id>/generate-certificate/",
        GenerateCertificateView.as_view()
    ),

# ============================================================
# DETAILED MEMBER REPORT
# ============================================================

path(
    "reports/members/",
    MemberReportView.as_view(),
    name="member-report"
),
path(
    "reports/members/export/",
    MemberReportExcelExportView.as_view(),
    name="member-report-export",
),
    # GET SINGLE MEMBER
    path(
        "<int:member_id>/",
        MemberDetailView.as_view()
    ),

    # UPDATE MEMBER
    path(
        "<int:member_id>/update/",
        UpdateMemberView.as_view()
    ),

    # QR / UUID VERIFICATION
    path(
        "verify/<uuid:verification_code>/",
        VerifyMemberView.as_view()
    ),

    # SEARCH VERIFICATION
    path(
        "verify/",
        PublicVerificationView.as_view()
    ),

    # BULK IMPORT
    path(
        "bulk-import/",
        BulkImportMembersView.as_view()
    ),

    # SEARCH
    path(
        "search/",
        MemberSearchView.as_view(),
        name="member-search"
    ),
    
    # DEBUG - FILE CHECK (Added this)
    path(
        'debug/files/',
        FileCheckView.as_view(),
        name='file-check'
    ),

        # DASHBOARD ANALYTICS
    path(
        "analytics/dashboard/",
        DashboardAnalyticsView.as_view(),
        name="dashboard-analytics"
    ),
    
]
