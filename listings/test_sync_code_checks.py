import asyncio
import builtins
import symtable
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from django.test import SimpleTestCase

from listings.management.commands.sync_ads import fetch_detail

COMMANDS = Path(__file__).parent / "management" / "commands"


def undefined_names(source, filename):
    """Names used in a function that nothing defines, which only fail once that line runs."""
    module = symtable.symtable(source, filename, "exec")
    defined = {s.get_name() for s in module.get_symbols() if s.is_assigned() or s.is_imported()}
    found = set()

    def visit(table):
        for symbol in table.get_symbols():
            name = symbol.get_name()
            # Double-underscore names are Python's own, such as those it adds for annotations.
            if name.startswith("__"):
                continue
            if symbol.is_global() and symbol.is_referenced() and name not in defined and not hasattr(builtins, name):
                found.add(name)
        for child in table.get_children():
            visit(child)

    visit(module)
    return found


class UndefinedNameTests(SimpleTestCase):
    def test_sync_commands_use_no_undefined_names(self):
        # A log line naming a removed variable once lost the images of every new DealApp listing.
        for path in COMMANDS.glob("*.py"):
            self.assertEqual(undefined_names(path.read_text(encoding="utf-8"), path.name), set(), path.name)

    def test_the_check_catches_one(self):
        self.assertEqual(undefined_names("def f():\n    return missing_name\n", "x.py"), {"missing_name"})


class DetailRateLimitTests(SimpleTestCase):
    def _fetch(self, handler):
        sleep = AsyncMock()

        async def main():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await fetch_detail(client, "https://example.test/ad", {})

        with patch("listings.management.commands.sync_ads.asyncio.sleep", new=sleep):
            return asyncio.run(main()), sleep

    def test_it_waits_as_long_as_the_site_asks_then_tries_again(self):
        answers = [httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(200, json={})]
        resp, sleep = self._fetch(lambda request: answers.pop(0))
        self.assertEqual(resp.status_code, 200)
        sleep.assert_awaited_once_with(7.0)

    def test_without_a_stated_wait_it_still_pauses(self):
        answers = [httpx.Response(429), httpx.Response(200, json={})]
        _, sleep = self._fetch(lambda request: answers.pop(0))
        self.assertGreaterEqual(sleep.await_args.args[0], 30.0)

    def test_a_very_long_wait_is_capped(self):
        answers = [httpx.Response(429, headers={"retry-after": "9999"}), httpx.Response(429)]
        resp, sleep = self._fetch(lambda request: answers.pop(0))
        self.assertEqual(resp.status_code, 429)
        sleep.assert_awaited_once_with(120.0)

    def test_it_tries_only_once_more(self):
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(429, headers={"retry-after": "1"})

        resp, _ = self._fetch(handler)
        self.assertEqual((resp.status_code, len(calls)), (429, 2))

    def test_other_answers_come_straight_back(self):
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(404)

        resp, sleep = self._fetch(handler)
        self.assertEqual((resp.status_code, len(calls)), (404, 1))
        sleep.assert_not_awaited()

    def test_a_server_error_gets_one_more_try(self):
        answers = [httpx.Response(500), httpx.Response(200, json={})]
        resp, sleep = self._fetch(lambda request: answers.pop(0))
        self.assertEqual(resp.status_code, 200)
        sleep.assert_awaited_once()

    def test_a_lasting_server_error_comes_back_after_that_try(self):
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(503)

        resp, _ = self._fetch(handler)
        self.assertEqual((resp.status_code, len(calls)), (503, 2))


class RequestsServerErrorTests(SimpleTestCase):
    def _fetch(self, handler):
        from io import StringIO

        from listings.management.commands.sync_requests import Command
        from listings.models import SyncCity

        command = Command(stdout=StringIO(), stderr=StringIO())
        command.city = SyncCity(name="الرياض", dealapp_id="a" * 24)

        async def main():
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                return await command.safe_fetch(client, 1, 1)

        with patch("listings.management.commands.sync_requests.asyncio.sleep", new=AsyncMock()):
            return asyncio.run(main())

    def test_a_server_error_is_tried_again(self):
        answers = [httpx.Response(500), httpx.Response(502), httpx.Response(200, json={"data": []})]
        self.assertEqual(self._fetch(lambda request: answers.pop(0)), {"data": []})

    def test_it_gives_up_after_a_few_tries(self):
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(500, json={"error": {"message": "OOM"}})

        self.assertIsNone(self._fetch(handler))
        self.assertEqual(len(calls), 5)
