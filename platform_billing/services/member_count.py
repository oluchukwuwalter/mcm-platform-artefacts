"""Tenant-safe boundary for obtaining billable-member counts.

This module deliberately has no dependency on the future memberships app.
A production adapter will be implemented when Phase 5 membership models exist.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from django.core.exceptions import ValidationError


@dataclass(frozen=True, slots=True)
class BillableMemberCountResult:
    """Aggregate count and source integrity marker; no member PII."""

    billable_member_count: int
    source_fingerprint: str

    def __post_init__(self):
        if (
            isinstance(self.billable_member_count, bool)
            or not isinstance(self.billable_member_count, int)
            or self.billable_member_count < 0
        ):
            raise ValidationError({
                "billable_member_count": "The billable-member count must be a non-negative integer."
            })

        if (
            not isinstance(self.source_fingerprint, str)
            or not self.source_fingerprint.strip()
            or len(self.source_fingerprint) > 128
        ):
            raise ValidationError({
                "source_fingerprint": "A non-empty source fingerprint of at most 128 characters is required."
            })


class BillableMemberCountAdapter(Protocol):
    """Contract to be implemented by the Phase 5 memberships integration.

    Implementations must scope to the supplied organisation and snapshot date,
    count distinct canonical Member identities whose membership and
    MembershipPeriod are active/valid on that date, and exclude pending,
    suspended, expired and former memberships.
    """

    def count_billable_members(
        self,
        *,
        organisation_id: UUID,
        snapshot_date: date,
    ) -> BillableMemberCountResult:
        """Return an aggregate count and deterministic source fingerprint."""
        ...


def resolve_billable_member_count(
    adapter: BillableMemberCountAdapter,
    *,
    organisation_id: UUID,
    snapshot_date: date,
) -> BillableMemberCountResult:
    """Validate adapter inputs and obtain a well-formed aggregate result."""

    if not isinstance(organisation_id, UUID):
        raise ValidationError({"organisation_id": "A valid organisation UUID is required."})

    if (
        not isinstance(snapshot_date, date)
        or isinstance(snapshot_date, datetime)
    ):
        raise ValidationError({"snapshot_date": "A date is required; datetime values are not accepted."})

    if not callable(getattr(adapter, "count_billable_members", None)):
        raise ValidationError({"adapter": "The adapter must implement count_billable_members()."})

    result = adapter.count_billable_members(
        organisation_id=organisation_id,
        snapshot_date=snapshot_date,
    )

    if not isinstance(result, BillableMemberCountResult):
        raise ValidationError({"adapter": "The adapter returned an invalid result type."})

    return result
