from django.conf import settings
from django.core.mail import send_mail
from organisations.models import InvitationEvent


def send_organisation_invitation_email(
    *,
    invitation,
    invitation_url,
):
    """
    Send an organisation invitation email.

    The raw invitation token must only appear in the
    invitation URL and must never be persisted or logged.
    """

    organisation = invitation.organisation

    subject = (
        f"Invitation to join {organisation.display_name} "
        "on MCM"
    )

    message = f"""
Hello,

You have been invited to join {organisation.display_name}
on the Multisims Membership and Certification Management
Platform (MCM).

To accept this invitation, use the link below:

{invitation_url}

This invitation expires on:
{invitation.expires_at.strftime("%d %B %Y at %H:%M UTC")}

If you were not expecting this invitation, you can
safely ignore this email.

Regards,
MCM Team
Multisims Technologies
"""

    return send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[invitation.email],
        fail_silently=False,
    )

def deliver_organisation_invitation_email(
    *,
    invitation,
    invitation_url,
):
    """
    Deliver an organisation invitation email and record its outcome.

    The raw token is used only in the email URL.
    It is never stored in the audit metadata.
    """

    try:
        sent_count = send_organisation_invitation_email(
            invitation=invitation,
            invitation_url=invitation_url,
        )

        if sent_count != 1:
            raise RuntimeError(
                "The email backend did not accept the invitation email."
            )

    except Exception as exception:

        InvitationEvent.objects.create(
            invitation=invitation,
            organisation=invitation.organisation,
            event_type=InvitationEvent.EventType.DELIVERY_FAILED,
            performed_by=invitation.invited_by,
            metadata={
                "error_type": type(exception).__name__,
            },
        )

        # Allow the registered post-commit callback to report the failure.
        raise

    InvitationEvent.objects.create(
        invitation=invitation,
        organisation=invitation.organisation,
        event_type=InvitationEvent.EventType.SENT,
        performed_by=invitation.invited_by,
        metadata={
            "backend_accepted": True,
        },
    )

    return sent_count