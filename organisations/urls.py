from django.urls import path

from organisations.views import (
    OrganisationSettingsDetailView,
    OrganisationSettingsResetView,
    OrganisationBrandingDetailView,
    OrganisationDomainListCreateView,
    OrganisationDomainVerificationView,
    OrganisationDomainPrimaryView,
    OrganisationDomainSuspendView,
    OrganisationDomainReactivateView,
    OrganisationDomainDeactivateView,
    PublicTenantDomainResolutionView,
    OrganisationApplicationCreateView,
    OrganisationInvitationCreateView,
    OrganisationInvitationRevokeView,
    OrganisationInvitationResendView,
    OrganisationInvitationValidateView,
    OrganisationInvitationAcceptView,
    OrganisationApplicationDraftView,
    OrganisationApplicationDraftValidateView,
)


urlpatterns = [

    # Organisation settings
    path(
        "<uuid:organisation_id>/settings/",
        OrganisationSettingsDetailView.as_view(),
        name="organisation-settings",
    ),

    path(
        "<uuid:organisation_id>/settings/reset/",
        OrganisationSettingsResetView.as_view(),
        name="organisation-settings-reset",
    ),

    # Organisation branding
    path(
        "<uuid:organisation_id>/branding/",
        OrganisationBrandingDetailView.as_view(),
        name="organisation-branding",
    ),

    # Organisation domain management
    path(
        "<uuid:organisation_id>/domains/",
        OrganisationDomainListCreateView.as_view(),
        name="organisation-domains",
    ),

    path(
        "<uuid:organisation_id>/domains/<uuid:domain_id>/verify/",
        OrganisationDomainVerificationView.as_view(),
        name="organisation-domain-verify",
    ),

    path(
        "<uuid:organisation_id>/domains/<uuid:domain_id>/primary/",
        OrganisationDomainPrimaryView.as_view(),
        name="organisation-domain-primary",
    ),

    path(
        "<uuid:organisation_id>/domains/<uuid:domain_id>/suspend/",
        OrganisationDomainSuspendView.as_view(),
        name="organisation-domain-suspend",
    ),

    path(
        "<uuid:organisation_id>/domains/<uuid:domain_id>/reactivate/",
        OrganisationDomainReactivateView.as_view(),
        name="organisation-domain-reactivate",
    ),

    path(
        "<uuid:organisation_id>/domains/<uuid:domain_id>/deactivate/",
        OrganisationDomainDeactivateView.as_view(),
        name="organisation-domain-deactivate",
    ),

    # Public tenant domain resolution
    path(
        "public/resolve-domain/",
        PublicTenantDomainResolutionView.as_view(),
        name="public-tenant-domain-resolution",
    ),

        # Public organisation registration
    path(
        "public/applications/",
        OrganisationApplicationCreateView.as_view(),
        name="organisation-application-create",
    ),
    # Organisation invitations

    path(
        "<uuid:organisation_id>/invitations/",
        OrganisationInvitationCreateView.as_view(),
        name="organisation-invitations",
    ),

    # Public invitation validation

    path(
        "public/invitations/validate/",
        OrganisationInvitationValidateView.as_view(),
        name="organisation-invitation-validate",
    ),

    # Authenticated invitation acceptance

    path(
        "invitations/accept/",
        OrganisationInvitationAcceptView.as_view(),
        name="organisation-invitation-accept",
    ),
    path(
    "<uuid:organisation_id>/invitations/<uuid:invitation_id>/revoke/",
    OrganisationInvitationRevokeView.as_view(),
    name="organisation-invitation-revoke",
),
path(
    "<uuid:organisation_id>/invitations/<uuid:invitation_id>/resend/",
    OrganisationInvitationResendView.as_view(),
    name="organisation-invitation-resend",
),
    # Authenticated organisation application drafts

    path(
        "applications/draft/",
        OrganisationApplicationDraftView.as_view(),
        name="organisation-application-draft",
    ),

    path(
        "applications/draft/validate/",
        OrganisationApplicationDraftValidateView.as_view(),
        name="organisation-application-draft-validate",
    ),
]