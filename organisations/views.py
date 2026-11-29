from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.exceptions import ValidationError as DjangoValidationError
from django.conf import settings
from django.db import transaction


from rest_framework import status
from rest_framework.exceptions import (
    NotFound,
    ValidationError as DRFValidationError,
)
from rest_framework.parsers import JSONParser
from rest_framework.permissions import (
    AllowAny,
    IsAuthenticated,
)
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import AnonRateThrottle
from rest_framework.pagination import PageNumberPagination


from organisations.models import Organisation
from organisations.models import Organisation

from organisations.serializers import (
    OrganisationSettingsResponseSerializer,
    OrganisationBrandingUpdateSerializer,
    OrganisationBrandingResponseSerializer,
    OrganisationDomainCreateSerializer,
    OrganisationDomainDetailsResponseSerializer,
    OrganisationDomainsListResponseSerializer,
    OrganisationDomainActionResponseSerializer,
    OrganisationDomainRegistrationResponseSerializer,
    PublicTenantResolutionRequestSerializer,
    PublicTenantResolutionResponseSerializer,
    OrganisationApplicationCreateSerializer,
    OrganisationInvitationCreateSerializer,
    OrganisationInvitationValidateSerializer,
    OrganisationInvitationAcceptSerializer,
    OrganisationInvitationListItemSerializer,
    OrganisationApplicationDraftUpdateSerializer,
     )

from organisations.settings_services import (
    get_organisation_settings,
    update_organisation_settings,
    reset_organisation_settings,
)

from organisations.branding_services import (
    get_organisation_branding,
    update_organisation_branding,
)
from organisations.application_services import (
    submit_organisation_application,
    get_or_create_application_draft,
    update_application_draft,
    validate_application_draft,
)
from organisations.invitation_services import (
    create_member_invitation,
    validate_organisation_invitation,
    accept_organisation_invitation,
    list_organisation_invitations,
    revoke_organisation_invitation,
    resend_organisation_invitation,
)

from organisations.invitation_email_services import (
    deliver_organisation_invitation_email,
)


from organisations.domain_services import (
    get_organisation_domains,
    register_custom_domain,
    verify_custom_domain,
    set_primary_domain,
    suspend_domain,
    reactivate_domain,
    deactivate_domain,
    resolve_public_domain,
)
from access_control.models import Role




def translate_django_validation_error(exception):
    """
    Convert Django ValidationError into DRF ValidationError.
    """

    if hasattr(exception, "message_dict"):
        detail = exception.message_dict
    else:
        detail = exception.messages

    raise DRFValidationError(detail=detail)


def get_organisation_or_404(organisation_id):
    """
    Resolve an organisation by UUID.
    """

    organisation = Organisation.objects.filter(
        pk=organisation_id
    ).first()

    if organisation is None:
        raise NotFound("Organisation not found.")

    return organisation


def build_settings_response(organisation, settings):
    """
    Build the standard organisation settings response.
    """

    serializer = OrganisationSettingsResponseSerializer(
        {
            "organisation_id": organisation.id,
            "settings": settings,
        }
    )

    return serializer.data


def build_branding_response(organisation, branding):
    """
    Build the standard organisation branding response.
    """

    serializer = OrganisationBrandingResponseSerializer(
        {
            "organisation_id": organisation.id,
            "branding": branding,
        }
    )

    return serializer.data


class OrganisationSettingsDetailView(APIView):
    """
    Retrieve or update organisation configuration.

    GET requires organisation.settings.view.
    PUT requires organisation.settings.manage.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def get(self, request, organisation_id):

        organisation = get_organisation_or_404(
            organisation_id
        )

        try:

            settings = get_organisation_settings(
                user=request.user,
                organisation=organisation,
            )

        except DjangoValidationError as exception:

            translate_django_validation_error(exception)

        return Response(
            build_settings_response(
                organisation,
                settings,
            ),
            status=status.HTTP_200_OK,
        )

    def put(self, request, organisation_id):

        organisation = get_organisation_or_404(
            organisation_id
        )

        try:

            settings_record = update_organisation_settings(
                user=request.user,
                organisation=organisation,
                settings=request.data,
            )

        except DjangoValidationError as exception:

            translate_django_validation_error(exception)

        return Response(
            build_settings_response(
                organisation,
                settings_record.settings,
            ),
            status=status.HTTP_200_OK,
        )


class OrganisationSettingsResetView(APIView):
    """
    Restore the approved default organisation settings.

    Requires organisation.settings.manage.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request, organisation_id):

        organisation = get_organisation_or_404(
            organisation_id
        )

        try:

            settings_record = reset_organisation_settings(
                user=request.user,
                organisation=organisation,
            )

        except DjangoValidationError as exception:

            translate_django_validation_error(exception)

        return Response(
            {
                "message": "Organisation settings successfully reset.",
                "organisation_id": str(organisation.id),
                "settings": settings_record.settings,
            },
            status=status.HTTP_200_OK,
        )


class OrganisationBrandingDetailView(APIView):
    """
    Retrieve or partially update organisation branding.

    GET requires organisation.branding.view.

    PATCH requires organisation.branding.manage.

    Branding image references use existing FileAsset UUIDs.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def get(self, request, organisation_id):

        organisation = get_organisation_or_404(
            organisation_id
        )

        try:

            branding = get_organisation_branding(
                user=request.user,
                organisation=organisation,
            )

        except DjangoValidationError as exception:

            translate_django_validation_error(exception)

        return Response(
            build_branding_response(
                organisation,
                branding,
            ),
            status=status.HTTP_200_OK,
        )

    def patch(self, request, organisation_id):

        organisation = get_organisation_or_404(
            organisation_id
        )

        # Validate the incoming request structure.
        request_serializer = OrganisationBrandingUpdateSerializer(
            data=request.data
        )

        request_serializer.is_valid(
            raise_exception=True
        )

        validated_data = request_serializer.validated_data

        try:

            branding = update_organisation_branding(
                user=request.user,
                organisation=organisation,
                assets=validated_data.get("assets"),
                colours=validated_data.get("colours"),
            )

        except DjangoValidationError as exception:

            translate_django_validation_error(exception)

        return Response(
            build_branding_response(
                organisation,
                branding,
            ),
            status=status.HTTP_200_OK,
        )

def build_domains_list_response(organisation, domains):
    """
    Build the standard organisation domains response.
    """

    serializer = OrganisationDomainsListResponseSerializer(
        {
            "organisation_id": organisation.id,
            "domains": domains,
        }
    )

    return serializer.data


def build_domain_action_response(organisation, domain):
    """
    Build the standard domain lifecycle response.
    """

    serializer = OrganisationDomainActionResponseSerializer(
        {
            "organisation_id": organisation.id,
            "domain": domain,
        }
    )

    return serializer.data


def build_domain_registration_response(organisation, result):
    """
    Build the custom-domain registration response.

    DNS verification instructions are disclosed only
    in this response.
    """

    serializer = OrganisationDomainRegistrationResponseSerializer(
        {
            "organisation_id": organisation.id,
            "domain": result["domain"],
            "verification": result["verification"],
        }
    )

    return serializer.data


class OrganisationDomainListCreateView(APIView):
    """
    List and register organisation domains.

    GET requires:
        organisation.domain.view

    POST requires:
        organisation.domain.manage

    POST registers a custom domain and returns its
    DNS TXT verification instructions.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def get(self, request, organisation_id):

        organisation = get_organisation_or_404(
            organisation_id
        )

        try:

            domains = get_organisation_domains(
                user=request.user,
                organisation=organisation,
            )

        except DjangoValidationError as exception:

            translate_django_validation_error(exception)

        return Response(
            build_domains_list_response(
                organisation,
                domains,
            ),
            status=status.HTTP_200_OK,
        )

    def post(self, request, organisation_id):

        organisation = get_organisation_or_404(
            organisation_id
        )

        request_serializer = OrganisationDomainCreateSerializer(
            data=request.data
        )

        request_serializer.is_valid(
            raise_exception=True
        )

        try:

            result = register_custom_domain(
                user=request.user,
                organisation=organisation,
                hostname=request_serializer.validated_data["hostname"],
            )

        except DjangoValidationError as exception:

            translate_django_validation_error(exception)

        return Response(
            build_domain_registration_response(
                organisation,
                result,
            ),
            status=status.HTTP_201_CREATED,
        )



class BaseOrganisationDomainActionView(APIView):
    """
    Base view for organisation domain lifecycle actions.

    Each operation delegates to its corresponding
    domain service. Business rules remain in the
    service layer.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    service_function = None

    def post(
        self,
        request,
        organisation_id,
        domain_id,
    ):

        organisation = get_organisation_or_404(
            organisation_id
        )

        # Lifecycle endpoints do not accept request payloads.
        if request.data:
            raise DRFValidationError(
                "This operation does not accept a request body."
            )

        try:

            domain = self.service_function(
                user=request.user,
                organisation=organisation,
                domain_id=domain_id,
            )

        except DjangoValidationError as exception:

            translate_django_validation_error(exception)

        return Response(
            build_domain_action_response(
                organisation,
                domain,
            ),
            status=status.HTTP_200_OK,
        )



class OrganisationDomainVerificationView(
    BaseOrganisationDomainActionView
):
    """
    Verify a custom domain through its DNS TXT record.
    """

    service_function = staticmethod(verify_custom_domain)


class OrganisationDomainPrimaryView(
    BaseOrganisationDomainActionView
):
    """
    Set an active, verified domain as primary.
    """

    service_function = staticmethod(set_primary_domain)


class OrganisationDomainSuspendView(
    BaseOrganisationDomainActionView
):
    """
    Suspend an organisation domain.
    """

    service_function = staticmethod(suspend_domain)


class OrganisationDomainReactivateView(
    BaseOrganisationDomainActionView
):
    """
    Reactivate a suspended, verified domain.
    """

    service_function = staticmethod(reactivate_domain)


class OrganisationDomainDeactivateView(
    BaseOrganisationDomainActionView
):
    """
    Permanently deactivate an organisation domain.
    """

    service_function = staticmethod(deactivate_domain)


class OrganisationApplicationThrottle(AnonRateThrottle):
    scope = "organisation_application"

# ============================================================
# ORGANISATION APPLICATION DRAFT API
# ============================================================

class OrganisationApplicationDraftView(APIView):
    """
    Authenticated applicant draft management.

    GET:
        Retrieve an existing draft or create one.

    PATCH:
        Partially update an existing draft.

    Applicant identity is always derived from request.user.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def get(self, request):

        draft, created = get_or_create_application_draft(
            applicant=request.user
        )

        return Response(
            {
                "message": (
                    "Application draft created successfully."
                    if created
                    else "Application draft retrieved successfully."
                ),
                "draft": {
                    "id": str(draft.id),
                    "data": draft.data,
                    "status": draft.status,
                    "created_at": draft.created_at,
                    "updated_at": draft.updated_at,
                },
            },
            status=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            ),
        )

    def patch(self, request):

        serializer = OrganisationApplicationDraftUpdateSerializer(
            data=request.data
        )

        serializer.is_valid(raise_exception=True)

        try:
            draft = update_application_draft(
                applicant=request.user,
                validated_data=serializer.validated_data,
            )

        except DjangoValidationError as exception:
            translate_django_validation_error(exception)

        return Response(
            {
                "message": "Application draft saved successfully.",
                "draft": {
                    "id": str(draft.id),
                    "data": draft.data,
                    "status": draft.status,
                    "updated_at": draft.updated_at,
                },
            },
            status=status.HTTP_200_OK,
        )


class OrganisationApplicationDraftValidateView(APIView):
    """
    Validates an applicant's saved application draft.

    Validation does not submit the application,
    initiate payment or provision an organisation.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def post(self, request):

        try:
            result = validate_application_draft(
                applicant=request.user
            )

        except DjangoValidationError as exception:
            translate_django_validation_error(exception)

        return Response(
            {
                "message": (
                    "Application is complete and ready for the next stage."
                    if result["is_complete"]
                    else "Application is incomplete."
                ),
                "validation": {
                    "draft_id": result["draft_id"],
                    "is_complete": result["is_complete"],
                    "errors": result["errors"],
                },
            },
            status=status.HTTP_200_OK,
        )
    
class OrganisationApplicationCreateView(APIView):
    """
    Public organisation registration endpoint.

    Authentication:
        Not required.

    Behaviour:
        - Validates application information.
        - Submits a pending organisation application.
        - Returns a unique application reference.
        - Does not provision an organisation.
    """

    permission_classes = [AllowAny]
    throttle_classes = [OrganisationApplicationThrottle]
    parser_classes = [JSONParser]

    def post(self, request):

        request_serializer = OrganisationApplicationCreateSerializer(
            data=request.data
        )

        request_serializer.is_valid(raise_exception=True)

        try:
            application = submit_organisation_application(
                validated_data=request_serializer.validated_data
            )

        except DjangoValidationError as exception:
            translate_django_validation_error(exception)

        return Response(
            {
                "message": "Organisation application submitted successfully.",
                "application": {
                    "id": str(application.id),
                    "reference": application.reference,
                    "status": application.status,
                    "submitted_at": application.created_at,
                },
            },
            status=status.HTTP_201_CREATED,
        )
    
class PublicTenantDomainResolutionView(APIView):
    """
    Publicly resolve an organisation from an explicitly
    supplied hostname.

    Authentication:
        Not required.

    Request:
        POST JSON containing hostname.

    Resolution:
        Only ACTIVE, verified domains belonging to ACTIVE
        organisations are eligible.

    Security:
        - Does not trust Host or X-Forwarded-Host.
        - Does not disclose why resolution failed.
        - Does not expose verification credentials.
        - Does not expose internal organisation information.
    """

    permission_classes = [AllowAny]
    parser_classes = [JSONParser]

    def post(self, request):

        request_serializer = (
            PublicTenantResolutionRequestSerializer(
                data=request.data
            )
        )

        request_serializer.is_valid(
            raise_exception=True
        )

        hostname = request_serializer.validated_data["hostname"]

        domain = resolve_public_domain(
            hostname=hostname,
        )

        if domain is None:
            raise NotFound("Tenant not found.")

        response_serializer = (
            PublicTenantResolutionResponseSerializer(
                {
                    "organisation": {
                        "id": domain.organisation.id,
                        "slug": domain.organisation.slug,
                        "display_name": domain.organisation.display_name,
                    },
                    "domain": {
                        "hostname": domain.hostname,
                        "domain_type": domain.domain_type,
                    },
                }
            )
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_200_OK,
        )
class OrganisationInvitationPagination(PageNumberPagination):
    """
    Pagination settings for organisation invitations.
    """

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 100


class OrganisationInvitationCreateView(APIView):
    """
    Create an invitation for an organisation member.

    Requires organisation.members.manage permission.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]
    def get(self, request, organisation_id):
        """
        List invitations belonging to an organisation.

        Supports status and email filters.
        Requires organisation.members.manage permission.
        """

        try:
            organisation = Organisation.objects.get(
                pk=organisation_id
            )

        except Organisation.DoesNotExist:
            raise NotFound("Organisation not found.")

        try:
            invitations = list_organisation_invitations(
                organisation=organisation,
                requested_by=request.user,
                status=request.query_params.get("status"),
                email=request.query_params.get("email"),
            )

        except DjangoValidationError as exception:
            translate_django_validation_error(exception)

        paginator = OrganisationInvitationPagination()

        page = paginator.paginate_queryset(
            invitations,
            request,
            view=self,
        )

        serializer = OrganisationInvitationListItemSerializer(
            page,
            many=True,
        )

        return paginator.get_paginated_response(
            serializer.data
        )
    def post(self, request, organisation_id):

        serializer = OrganisationInvitationCreateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        try:
            organisation = Organisation.objects.get(
                pk=organisation_id
            )

            role = Role.objects.get(
                pk=serializer.validated_data["role_id"],
                organisation=organisation,
            )

            result = create_member_invitation(
                organisation=organisation,
                email=serializer.validated_data["email"],
                role=role,
                invited_by=request.user,
            )

        except Organisation.DoesNotExist:
            raise NotFound("Organisation not found.")

        except Role.DoesNotExist:
            raise DRFValidationError({
                "role_id": "The selected role is invalid for this organisation."
            })

        except DjangoValidationError as exception:
            translate_django_validation_error(exception)

        invitation = result["invitation"]
        raw_token = result["raw_token"]

        invitation_url = (
            f"{settings.MCM_FRONTEND_BASE_URL}"
            f"/accept-invitation#token={raw_token}"
        )

        transaction.on_commit(
            lambda: deliver_organisation_invitation_email(
            invitation=invitation,
            invitation_url=invitation_url,
        ),
            robust=True,
        )

        return Response(
            {
                "message": "Invitation created successfully.",
                "invitation": {
                    "id": str(invitation.id),
                    "email": invitation.email,
                    "role": invitation.role.code,
                    "status": invitation.status,
                    "expires_at": invitation.expires_at,
                },
            },
            status=status.HTTP_201_CREATED,
        )

class OrganisationInvitationRevokeView(APIView):
    """
    Revoke an organisation invitation.

    Requires organisation.members.manage permission.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def post(self, request, organisation_id, invitation_id):

        try:
            organisation = Organisation.objects.get(
                pk=organisation_id
            )

            invitation = revoke_organisation_invitation(
                organisation=organisation,
                invitation_id=invitation_id,
                revoked_by=request.user,
            )

        except Organisation.DoesNotExist:
            raise NotFound("Organisation not found.")

        except DjangoValidationError as exception:
            translate_django_validation_error(exception)

        return Response(
            {
                "message": "Invitation processed successfully.",
                "invitation": {
                    "id": str(invitation.pk),
                    "email": invitation.email,
                    "status": invitation.status,
                },
            },
            status=status.HTTP_200_OK,
        )
class OrganisationInvitationResendView(APIView):
    """
    Resend an organisation invitation using a fresh token.

    Requires organisation.members.manage permission
    or the appropriate platform invitation authority.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def post(self, request, organisation_id, invitation_id):

        try:
            organisation = Organisation.objects.get(
                pk=organisation_id
            )

            result = resend_organisation_invitation(
                organisation=organisation,
                invitation_id=invitation_id,
                resent_by=request.user,
            )

        except Organisation.DoesNotExist:
            raise NotFound("Organisation not found.")

        except DjangoValidationError as exception:
            translate_django_validation_error(exception)

        invitation = result["invitation"]
        raw_token = result["raw_token"]

        # Construct the replacement invitation URL.
        invitation_url = (
            f"{settings.MCM_FRONTEND_BASE_URL}"
            f"/accept-invitation#token={raw_token}"
        )

        # Send the replacement invitation after the transaction commits.
        transaction.on_commit(
            lambda: deliver_organisation_invitation_email(
            invitation=invitation,
            invitation_url=invitation_url,
        ),
            robust=True,
        )

        return Response(
            {
                "message": "Invitation resent successfully.",
                "invitation": {
                    "id": str(invitation.pk),
                    "email": invitation.email,
                    "role": invitation.role.code,
                    "status": invitation.status,
                    "expires_at": invitation.expires_at,
                },
            },
            status=status.HTTP_200_OK,
        )
    
class OrganisationInvitationValidateView(APIView):
    """
    Publicly validate an organisation invitation.

    Does not accept the invitation or disclose the token.
    """

    permission_classes = [AllowAny]
    parser_classes = [JSONParser]

    def post(self, request):

        serializer = OrganisationInvitationValidateSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        try:
            invitation = validate_organisation_invitation(
                raw_token=serializer.validated_data["token"]
            )

        except DjangoValidationError as exception:
            translate_django_validation_error(exception)

        return Response(
            {
                "valid": True,
                "invitation": {
                    "email": invitation.email,
                    "organisation": invitation.organisation.display_name,
                    "role": invitation.role.name,
                    "expires_at": invitation.expires_at,
                },
            },
            status=status.HTTP_200_OK,
        )


class OrganisationInvitationAcceptView(APIView):
    """
    Accept an organisation invitation.

    Requires an authenticated account whose email matches
    the invitation email.
    """

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def post(self, request):

        serializer = OrganisationInvitationAcceptSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        try:
            result = accept_organisation_invitation(
                raw_token=serializer.validated_data["token"],
                user=request.user,
            )

        except DjangoValidationError as exception:
            translate_django_validation_error(exception)

        invitation = result["invitation"]
        membership = result["membership"]

        return Response(
            {
                "message": "Invitation accepted successfully.",
                "membership": {
                    "id": str(membership.id),
                    "organisation_id": str(
                        membership.organisation_id
                    ),
                    "organisation": (
                        membership.organisation.display_name
                    ),
                    "status": membership.status,
                    "role": invitation.role.code,
                },
            },
            status=status.HTTP_200_OK,
        )