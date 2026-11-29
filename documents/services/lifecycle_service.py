from django.core.exceptions import (
    ObjectDoesNotExist,
    PermissionDenied,
)
from django.db import transaction
from django.utils import timezone

from access_control.permissions import (
    has_organisation_permission,
    has_platform_permission,
)
from django.db.models import Q
from documents.models import FileAsset
from platform_billing.models import PlatformPayment



class FileLifecycleService:
    """
    Manages the lifecycle of FileAsset records.

    Current functionality:
    - Authorised soft deletion.
    - Organisation-level deletion permissions.
    - Platform-level deletion permissions.
    - Preservation of physical files.

    Physical deletion is deliberately excluded.
    """

    @transaction.atomic
    def soft_delete_file(
        self,
        *,
        file_asset_id,
        user,
    ):
        # 1. Validate the authenticated user.
        if (
            not user
            or not user.is_authenticated
            or not user.is_active
        ):
            raise PermissionDenied(
                "An active authenticated user is required."
            )

        # 2. Retrieve and lock the FileAsset record.
        try:
            file_asset = FileAsset.objects.select_for_update().get(
                id=file_asset_id
            )
        except (
            FileAsset.DoesNotExist,
            ValueError,
            TypeError,
        ):
            raise ObjectDoesNotExist(
                "The requested file does not exist."
            )

        # 3. Reject files that have already been deleted.
        if file_asset.status == FileAsset.Status.DELETED:
            raise PermissionDenied(
                "This file has already been deleted."
            )

        # 4. Check the appropriate permission scope.
        if file_asset.organisation is None:

            authorised = has_platform_permission(
                user=user,
                permission_code="documents.delete",
            )

        else:

            authorised = has_organisation_permission(
                user=user,
                organisation=file_asset.organisation,
                permission_code="documents.delete",
            )

        if not authorised:
            raise PermissionDenied(
                "You do not have permission to delete this file."
            )


        # 5. Prevent deletion of files currently assigned
        # to organisation branding.
        from organisations.models import OrganisationBranding

        assigned_to_branding = OrganisationBranding.objects.filter(
            Q(logo_id=file_asset.id)
            | Q(favicon_id=file_asset.id)
            | Q(social_image_id=file_asset.id)
        ).exists()

        if assigned_to_branding:
            raise PermissionDenied(
                "This file is currently assigned to organisation "
                "branding. Replace or remove the branding reference "
                "before deleting this file."
            )
                # 6. Prevent deletion of financial evidence linked to payments.
        

        linked_to_payment = PlatformPayment.objects.filter(
            evidence_file_id=file_asset.pk
        ).exists()

        if linked_to_payment:
            raise PermissionDenied(
                "This file is linked to a platform payment and must "
                "be retained as part of the financial audit trail."
            )
        # 5. Perform soft deletion.
        file_asset.status = FileAsset.Status.DELETED
        file_asset.deleted_at = timezone.now()

        file_asset.save(
            update_fields=[
                "status",
                "deleted_at",
                "updated_at",
            ]
        )

        # 6. Return the updated record.
        return file_asset