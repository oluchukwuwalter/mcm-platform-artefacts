from datetime import date, datetime
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from platform_billing.services.member_count import (
    BillableMemberCountResult,
    resolve_billable_member_count,
)
from platform_billing.services.testing import StaticBillableMemberCountAdapter


class BillableMemberCountResultTests(SimpleTestCase):
    def test_valid_result_is_created(self):
        result = BillableMemberCountResult(12, "membership-source-v1:abc123")
        self.assertEqual(result.billable_member_count, 12)
        self.assertEqual(result.source_fingerprint, "membership-source-v1:abc123")

    def test_zero_count_is_representable(self):
        result = BillableMemberCountResult(0, "membership-source-v1:empty")
        self.assertEqual(result.billable_member_count, 0)

    def test_negative_count_is_rejected(self):
        with self.assertRaises(ValidationError):
            BillableMemberCountResult(-1, "source-v1:abc")

    def test_boolean_count_is_rejected(self):
        with self.assertRaises(ValidationError):
            BillableMemberCountResult(True, "source-v1:abc")

    def test_non_integer_count_is_rejected(self):
        with self.assertRaises(ValidationError):
            BillableMemberCountResult(1.5, "source-v1:abc")

    def test_empty_fingerprint_is_rejected(self):
        with self.assertRaises(ValidationError):
            BillableMemberCountResult(1, "  ")

    def test_fingerprint_over_128_characters_is_rejected(self):
        with self.assertRaises(ValidationError):
            BillableMemberCountResult(1, "x" * 129)

    def test_result_is_immutable(self):
        result = BillableMemberCountResult(1, "source-v1:abc")
        with self.assertRaises((AttributeError, TypeError)):
            result.billable_member_count = 2


class ResolveBillableMemberCountTests(SimpleTestCase):
    def setUp(self):
        self.organisation_id = uuid4()
        self.snapshot_date = date(2026, 11, 10)
        self.adapter = StaticBillableMemberCountAdapter(27)

    def test_resolves_count_from_adapter(self):
        result = resolve_billable_member_count(
            self.adapter,
            organisation_id=self.organisation_id,
            snapshot_date=self.snapshot_date,
        )
        self.assertEqual(result.billable_member_count, 27)

    def test_passes_organisation_and_date_to_adapter(self):
        resolve_billable_member_count(
            self.adapter,
            organisation_id=self.organisation_id,
            snapshot_date=self.snapshot_date,
        )
        self.assertEqual(self.adapter.calls, [{
            "organisation_id": self.organisation_id,
            "snapshot_date": self.snapshot_date,
        }])

    def test_rejects_non_uuid_organisation_id(self):
        with self.assertRaises(ValidationError):
            resolve_billable_member_count(
                self.adapter,
                organisation_id="not-a-uuid",
                snapshot_date=self.snapshot_date,
            )

    def test_rejects_datetime_snapshot(self):
        with self.assertRaises(ValidationError):
            resolve_billable_member_count(
                self.adapter,
                organisation_id=self.organisation_id,
                snapshot_date=datetime(2026, 11, 10, 12, 0),
            )

    def test_rejects_string_snapshot_date(self):
        with self.assertRaises(ValidationError):
            resolve_billable_member_count(
                self.adapter,
                organisation_id=self.organisation_id,
                snapshot_date="2026-11-10",
            )

    def test_rejects_adapter_without_required_method(self):
        with self.assertRaises(ValidationError):
            resolve_billable_member_count(
                object(),
                organisation_id=self.organisation_id,
                snapshot_date=self.snapshot_date,
            )

    def test_rejects_adapter_returning_wrong_type(self):
        class InvalidAdapter:
            def count_billable_members(self, **kwargs):
                return 27

        with self.assertRaises(ValidationError):
            resolve_billable_member_count(
                InvalidAdapter(),
                organisation_id=self.organisation_id,
                snapshot_date=self.snapshot_date,
            )

    def test_static_adapter_is_deterministic(self):
        first = resolve_billable_member_count(
            self.adapter,
            organisation_id=self.organisation_id,
            snapshot_date=self.snapshot_date,
        )
        second = resolve_billable_member_count(
            self.adapter,
            organisation_id=self.organisation_id,
            snapshot_date=self.snapshot_date,
        )
        self.assertEqual(first, second)
