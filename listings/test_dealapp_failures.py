import asyncio
from collections import Counter
from io import StringIO
from unittest.mock import AsyncMock, patch

import httpx
from django.test import SimpleTestCase

from listings.management.commands.sync_ads import LIST_PAGE_TRIES, Command, fetch_list_page

GOOD = {"data": [{"id": "1"}]}


def _fetch(handler):
    async def main():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await fetch_list_page(client, "https://example.test/ads", {"page": 1}, {})

    with patch("listings.management.commands.sync_ads.asyncio.sleep", new=AsyncMock()):
        return asyncio.run(main())


class ListPageRetryTests(SimpleTestCase):
    def test_a_good_page_is_returned_with_its_data(self):
        resp, data = _fetch(lambda request: httpx.Response(200, json=GOOD))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(data, GOOD)

    def test_passing_status_is_tried_again(self):
        for status in (429, 500, 502, 503, 504):
            answers = [httpx.Response(status), httpx.Response(200, json=GOOD)]
            _, data = _fetch(lambda request: answers.pop(0))
            self.assertEqual(data, GOOD, status)

    def test_a_dropped_connection_is_tried_again(self):
        calls = []

        def handler(request):
            calls.append(1)
            if len(calls) == 1:
                raise httpx.ReadTimeout("slow", request=request)
            return httpx.Response(200, json=GOOD)

        self.assertEqual(_fetch(handler)[1], GOOD)

    def test_a_broken_body_is_tried_again(self):
        answers = [httpx.Response(200, text="<html>"), httpx.Response(200, json=GOOD)]
        self.assertEqual(_fetch(lambda request: answers.pop(0))[1], GOOD)

    def test_refusals_are_not_pushed_against(self):
        for status in (401, 403, 404):
            calls = []

            def handler(request):
                calls.append(1)
                return httpx.Response(status)

            resp, data = _fetch(handler)
            self.assertEqual((resp.status_code, data, len(calls)), (status, None, 1))

    def test_it_gives_up_after_its_tries(self):
        calls = []

        def handler(request):
            calls.append(1)
            raise httpx.ConnectError("down", request=request)

        with self.assertRaises(httpx.ConnectError):
            _fetch(handler)
        self.assertEqual(len(calls), LIST_PAGE_TRIES)

        calls.clear()

        def busy(request):
            calls.append(1)
            return httpx.Response(503)

        resp, data = _fetch(busy)
        self.assertEqual((resp.status_code, data, len(calls)), (503, None, LIST_PAGE_TRIES))


class FailureMessageTests(SimpleTestCase):
    def _command(self, failure, errors):
        command = Command(stdout=StringIO(), stderr=StringIO())
        command.failure = failure
        command.item_errors = Counter(errors)
        return command

    def test_item_errors_are_not_lost_when_a_page_fails(self):
        message = self._command("خطأ أثناء جلب الصفحة 45 من ديل أب (ReadTimeout)", {"HTTP 429": 100}).final_failure()
        self.assertIn("ReadTimeout", message)
        self.assertIn("فشل 100 عنصر (HTTP 429: 100)", message)

    def test_a_failure_with_no_item_errors_stands_alone(self):
        self.assertEqual(self._command("توكن", {}).final_failure(), "توكن")
