import asyncio
from datetime import timedelta
from io import StringIO
from unittest.mock import AsyncMock, patch

import httpx
from django.test import SimpleTestCase
from django.utils import timezone

from listings.management.commands.sync_ads_aqar import Command
from listings.models import SyncCity


def _command():
    command = Command(stdout=StringIO(), stderr=StringIO())
    command.city = SyncCity(name="الرياض", aqar_id=21)
    command._session_hdrs = {}
    command._target_city_id = 21
    command.deadline = float("inf")
    command.MAX_ADS = None
    command.total_saved = 0
    command.total_updated = 0
    command.failure = None
    return command


def _run(handler, call):
    """Runs call(client) against canned responses, without really waiting between tries."""

    async def main():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await call(client)

    with patch("listings.management.commands.sync_ads_aqar.asyncio.sleep", new=AsyncMock()):
        return asyncio.run(main())


GOOD = {"data": {"Search": {"find": {"total": 0, "listings": []}}}}


class AqarRetryTests(SimpleTestCase):
    def _post(self, command):
        return lambda client: command._gql_post(client, "query", {})

    def test_a_passing_server_error_is_tried_again(self):
        answers = [httpx.Response(503, text="busy"), httpx.Response(200, json=GOOD)]
        command = _command()
        self.assertEqual(_run(lambda request: answers.pop(0), self._post(command)), GOOD)
        self.assertEqual(answers, [])

    def test_a_dropped_connection_is_tried_again(self):
        calls = []

        def handler(request):
            calls.append(1)
            if len(calls) == 1:
                raise httpx.ConnectError("reset", request=request)
            return httpx.Response(200, json=GOOD)

        self.assertEqual(_run(handler, self._post(_command())), GOOD)

    def test_a_refusal_is_not_pushed_against(self):
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(403, text="no")

        command = _command()
        self.assertIsNone(_run(handler, self._post(command)))
        self.assertEqual(len(calls), 1)
        self.assertIn("403", command.last_problem)

    def test_rate_limit_that_never_clears_is_named(self):
        command = _command()
        self.assertIsNone(_run(lambda request: httpx.Response(429), self._post(command)))
        self.assertIn("429", command.last_problem)


class AqarFailureMessageTests(SimpleTestCase):
    def _window(self, command):
        now = timezone.now()
        return lambda client: command._sync_window(client, now - timedelta(days=1), now)

    def test_failure_says_what_the_site_answered(self):
        command = _command()
        self.assertFalse(_run(lambda request: httpx.Response(503, text="busy"), self._window(command)))
        self.assertIn("فشل جلب الإعلانات من عقار", command.failure)
        self.assertIn("503", command.failure)

    def test_empty_answer_is_named_too(self):
        command = _command()
        self.assertFalse(_run(lambda request: httpx.Response(200, json={"data": None}), self._window(command)))
        self.assertIn("رد فاضي", command.failure)

    def test_an_older_detail_problem_is_not_blamed_for_a_later_empty_page(self):
        command = _command()
        command.last_problem = "HTTP 500"
        _run(lambda request: httpx.Response(200, json={"data": None}), self._window(command))
        self.assertNotIn("500", command.failure)
