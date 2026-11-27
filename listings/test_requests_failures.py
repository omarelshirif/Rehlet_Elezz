from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, OperationalError
from django.test import SimpleTestCase, TestCase

from listings.management.commands.sync_requests import Command
from listings.models import SyncProgress
from listings.sync_runner import error_kind


class ErrorKindTests(SimpleTestCase):
    def test_database_errors_keep_their_reason(self):
        self.assertEqual(
            error_kind(OperationalError("database is locked")),
            "OperationalError (database is locked)",
        )
        self.assertEqual(
            error_kind(IntegrityError("UNIQUE constraint failed: listings_customer.phone")),
            "IntegrityError (UNIQUE constraint failed: listings_customer.phone)",
        )

    def test_other_errors_are_counted_by_type_only(self):
        # Their messages can quote the request's own data, which doesn't belong in a status line.
        self.assertEqual(error_kind(ValueError("invalid literal for int(): 'abc'")), "ValueError")


def _run_with(errors, failure=None):
    async def fake_fetch(self, cutoff, limit=None):
        for error in errors:
            self.item_errors[error_kind(error)] += 1
        self.failure = failure

    out = StringIO()
    with patch.object(Command, "TOKEN", "test-token"), patch.object(Command, "fetch_and_sync", fake_fetch):
        call_command("sync_requests", stdout=out)
    return out.getvalue()


class RequestsFailureMessageTests(TestCase):
    def test_the_warning_says_why_requests_failed(self):
        output = _run_with([OperationalError("database is locked")] * 2 + [ValueError("x")])
        self.assertIn("فشل 3 طلب (OperationalError (database is locked): 2، ValueError: 1)", output)

    def test_failed_requests_keep_the_checkpoint_so_they_are_tried_again(self):
        _run_with([ValueError("x")])
        self.assertIsNone(SyncProgress.objects.get(task="requests").checkpoint)

    def test_a_clean_run_moves_the_checkpoint(self):
        output = _run_with([])
        self.assertNotIn("فشل", output)
        self.assertIsNotNone(SyncProgress.objects.get(task="requests").checkpoint)

    def test_a_failed_run_also_reports_the_requests_that_failed_before_it(self):
        with self.assertRaisesMessage(CommandError, "فشل في جلب الطلبات من ديل أب | فشل 1 طلب (ValueError: 1)"):
            _run_with([ValueError("x")], failure="فشل في جلب الطلبات من ديل أب")
