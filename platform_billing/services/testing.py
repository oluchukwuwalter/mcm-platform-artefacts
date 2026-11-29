"""Deterministic test adapter for the pre-Phase-5 billing implementation.

Do not configure this adapter in production. It returns a supplied aggregate
result and performs no database queries.
"""

from datetime import date
from uuid import UUID

from platform_billing.services.member_count import BillableMemberCountResult


class StaticBillableMemberCountAdapter:
    """Return one fixed result while recording calls for unit tests."""

    def __init__(self, billable_member_count, source_fingerprint="test-static-adapter-v1"):
        self.result = BillableMemberCountResult(
            billable_member_count=billable_member_count,
            source_fingerprint=source_fingerprint,
        )
        self.calls = []

    def count_billable_members(
        self,
        *,
        organisation_id: UUID,
        snapshot_date: date,
    ) -> BillableMemberCountResult:
        self.calls.append({
            "organisation_id": organisation_id,
            "snapshot_date": snapshot_date,
        })
        return self.result
