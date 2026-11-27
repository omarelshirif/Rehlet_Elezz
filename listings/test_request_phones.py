import asyncio
from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO
from unittest import mock

import httpx
from django.test import SimpleTestCase, TransactionTestCase

from listings.management.commands import sync_requests
from listings.management.commands.sync_requests import Command, contact_method
from listings.models import Customer, SyncCity


class ContactMethodTests(SimpleTestCase):
    def test_a_call_is_preferred_then_whatsapp(self):
        self.assertEqual(contact_method({"notificationMethods": ["CHAT", "CALL_PHONE", "WHATSAPP"]}), "CALL_PHONE")
        self.assertEqual(contact_method({"notificationMethods": ["CHAT", "WHATSAPP"]}), "WHATSAPP")

    def test_chat_only_customers_have_no_number_to_ask_for(self):
        for item in ({}, {"notificationMethods": None}, {"notificationMethods": ["CHAT"]}):
            self.assertEqual(contact_method(item), "", item)


def request_item(number, **extra):
    return {
        "_id": f"{number:024x}", "createdAt": "2026-11-10T20:49:21.502Z", "purpose": "BUY",
        "city": {"name_ar": "الرياض"}, "propertyType": {"name_ar": "شقة"},
        "client": {"id": f"{number + 100:024x}", "name": "عميل", "role": "CLIENT", "phone": "0"},
        "notificationMethods": ["CHAT", "CALL_PHONE", "WHATSAPP"], **extra,
    }


def reply(status, phone=None):
    response = mock.Mock(status_code=status)
    response.json.return_value = {"data": {"phone": phone}} if phone is not None else {"error": {}}
    return response


class RequestSyncPullsPhonesTests(TransactionTestCase):
    # The sync saves through the async ORM on another thread, outside a TestCase transaction.
    def _sync(self, items, replies, **attrs):
        command = Command()
        command.stdout = StringIO()
        command.city = SyncCity(name="الرياض", dealapp_id="a" * 24)
        command.item_errors, command.failure = mock.MagicMock(), None
        for name, value in attrs.items():
            setattr(command, name, value)
        page = {"hasNextNormalPage": False, "data": items}
        self.patch = mock.AsyncMock(side_effect=replies)
        with mock.patch.object(Command, "safe_fetch", mock.AsyncMock(return_value=page)), \
                mock.patch.object(httpx.AsyncClient, "patch", self.patch), \
                mock.patch.object(sync_requests, "human_delay", mock.AsyncMock()):
            asyncio.run(command.fetch_and_sync(cutoff=datetime(2020, 1, 1, tzinfo=dt_timezone.utc)))
        return command

    def _phone(self, number):
        return Customer.objects.get(external_id=f"{number + 100:024x}").phone

    def test_the_number_is_asked_for_the_way_the_call_button_does_and_saved(self):
        command = self._sync([request_item(1)], [reply(200, "0562354842")])
        self.assertEqual(self._phone(1), "+966562354842")
        self.assertEqual(command.phones_pulled, 1)
        (url,), kwargs = self.patch.call_args
        self.assertEqual(url, f"https://api.dealapp.sa/production/request/{1:024x}/communication-interaction")
        self.assertEqual(kwargs["json"], {"type": "CALL_PHONE", "source": {"page": "requestDetails", "request": f"{1:024x}"}})

    def test_a_customer_is_contacted_once_across_their_requests(self):
        second = request_item(2)
        second["client"] = request_item(1)["client"]
        self._sync([request_item(1), second], [reply(200, "0562354842")])
        self.assertEqual(self.patch.call_count, 1)

    def test_nobody_is_contacted_when_there_is_nothing_to_gain(self):
        Customer.objects.create(name="عميل", external_id=f"{103:024x}", phone="0500000003")
        items = [
            request_item(1, notificationMethods=["CHAT"]),
            request_item(2, isCommunicated=True),
            request_item(3),
        ]
        self._sync(items, [])
        self.patch.assert_not_called()

    def test_no_phones_switches_it_off(self):
        self._sync([request_item(1)], [], pull_phones=False)
        self.patch.assert_not_called()
        self.assertIsNone(self._phone(1))

    def test_a_hidden_number_is_not_saved(self):
        command = self._sync([request_item(1)], [reply(200, "0")])
        self.assertIsNone(self._phone(1))
        self.assertIn(f"لم يرجّع رقم عميل الطلب {1:024x} (200)", command.stdout.getvalue())
        self.assertIn("أرقام عملاء: 0 (لم يرجع: 1)", command.stdout.getvalue())

    def test_a_rate_limit_stops_asking_for_the_rest_of_the_run(self):
        command = self._sync([request_item(1), request_item(2)], [reply(429)])
        self.assertEqual(self.patch.call_count, 1)
        self.assertIn("تم إيقاف سحب الأرقام", command.stdout.getvalue())

    def test_repeated_failures_stop_it_but_one_does_not(self):
        items = [request_item(n) for n in range(1, 6)]
        self._sync(items, [reply(500), reply(200, "0562354842"), reply(500), httpx.ConnectError("x"), reply(500)])
        self.assertEqual(self.patch.call_count, 5)
        self.assertEqual(self._phone(2), "+966562354842")
        self._sync([request_item(n) for n in range(11, 16)], [reply(500)] * 3)
        self.assertEqual(self.patch.call_count, 3)

    def test_no_more_than_the_daily_limit_is_asked_for(self):
        from django.utils import timezone
        Customer.objects.create(name="أمس", phone="0500000001", phone_pulled_at=timezone.now() - timedelta(hours=30))
        Customer.objects.create(name="اليوم", phone="0500000002", phone_pulled_at=timezone.now() - timedelta(hours=2))
        with self.settings(DEALAPP_PHONE_DAILY_LIMIT=3):
            command = self._sync(
                [request_item(n) for n in range(1, 5)], [reply(200, "0562354841"), reply(200, "0562354842")],
            )
        self.assertEqual(self.patch.call_count, 2)
        self.assertIsNotNone(Customer.objects.get(phone="+966562354842").phone_pulled_at)
        self.assertIsNone(self._phone(3))
        self.assertIn("وصلنا لحد سحب الأرقام (3 كل 24 ساعة)", command.stdout.getvalue())

    def test_an_account_under_review_is_not_asked_again_in_the_run(self):
        refusal = mock.Mock(status_code=400)
        refusal.json.return_value = {"error": {"code": "error.user.underReview", "message": "x"}}
        command = self._sync([request_item(1), request_item(2)], [refusal])
        self.assertEqual(self.patch.call_count, 1)
        self.assertIn("تحت المراجعة", command.stdout.getvalue())

    def test_a_number_on_another_dealapp_customer_is_left_alone(self):
        Customer.objects.create(name="آخر", phone="0562354842", external_id="another-account")
        command = self._sync([request_item(1)], [reply(200, "0562354842")])
        self.assertIsNone(self._phone(1))
        self.assertIn("مسجّل لعميل آخر", command.stdout.getvalue())
        command.item_errors.__setitem__.assert_not_called()

    def test_a_number_already_on_file_joins_the_request_to_that_customer(self):
        ours = Customer.objects.create(name="آخر", phone="0562354842")
        command = self._sync([request_item(1)], [reply(200, "0562354842")])
        ours.refresh_from_db()
        self.assertEqual(ours.external_id, f"{101:024x}")
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(ours.requests.count(), 1)
        self.assertIn("انضمّت طلباته لنفس العميل", command.stdout.getvalue())
        command.item_errors.__setitem__.assert_not_called()
