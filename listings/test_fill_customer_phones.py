from io import StringIO
from unittest import mock

from datetime import timedelta

import httpx
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from listings import sync_runner
from listings.management.commands import fill_customer_phones
from listings.management.commands.fill_customer_phones import customers_to_fill
from listings.models import Customer, PropertyRequest


def make_request(number, customer=None, **fields):
    customer = customer or Customer.objects.create(name="عميل", external_id=f"{number + 100:024x}")
    return PropertyRequest.objects.create(
        customer=customer, external_id=f"{number:024x}", purpose="للبيع", property_type="شقة",
        property_category="شقق وغرف", city="الرياض", district="الملقا", **fields,
    )


def reply(status, data=None, error=None):
    response = mock.Mock(status_code=status)
    response.json.return_value = {"error": error} if error else {"data": data}
    return response


PAGE = reply(200, {"status": "ACTIVE", "notificationMethods": ["CHAT", "WHATSAPP"]})


class CustomersToFillTests(TestCase):
    def test_one_active_request_per_customer_without_a_number(self):
        first = make_request(1)
        make_request(2, customer=first.customer)
        make_request(3, customer=Customer.objects.create(name="له رقم", phone="0500000003"))
        make_request(4, is_active=False)
        make_request(5).__class__.objects.filter(external_id=f"{5:024x}").update(external_id="aqar-5")
        self.assertEqual(customers_to_fill(), [(first.customer_id, f"{2:024x}")])

    def test_the_request_posted_last_comes_first_whenever_it_was_synced(self):
        now = timezone.now()
        old, today, yesterday = make_request(1), make_request(2), make_request(3)
        for request_obj, days in ((old, 9), (today, 0), (yesterday, 1)):
            PropertyRequest.objects.filter(pk=request_obj.pk).update(requested_at=now - timedelta(days=days))
        self.assertEqual([external_id for _, external_id in customers_to_fill()], [f"{n:024x}" for n in (2, 3, 1)])

    def test_a_request_that_had_no_number_to_give_is_not_asked_about_again(self):
        asked = make_request(1)
        PropertyRequest.objects.filter(pk=asked.pk).update(phone_asked_at=timezone.now())
        waiting = make_request(2)
        self.assertEqual(customers_to_fill(), [(waiting.customer_id, f"{2:024x}")])


class FillCustomerPhonesTests(TestCase):
    def _run(self, replies):
        self.request = mock.Mock(side_effect=replies)
        out = StringIO()
        with mock.patch.object(httpx.Client, "request", self.request), \
                mock.patch.object(fill_customer_phones.time, "sleep"), self.settings(DEALAPP_TOKEN="t", DEALAPP_PULL_PHONES=True):
            try:
                call_command("fill_customer_phones", stdout=out)
            except CommandError as error:
                return out.getvalue() + str(error)
        return out.getvalue()

    def test_the_number_is_asked_for_and_saved(self):
        request = make_request(1)
        output = self._run([PAGE, reply(200, {"phone": "0562354842"})])
        self.assertEqual(Customer.objects.get(pk=request.customer_id).phone, "+966562354842")
        (method, url), kwargs = self.request.call_args
        self.assertEqual((method, url), ("PATCH", f"https://api.dealapp.sa/production/request/{1:024x}/communication-interaction"))
        self.assertEqual(kwargs["json"]["type"], "WHATSAPP")
        self.assertIn("سُحب 1", output)

    def test_closed_and_chat_only_requests_are_not_contacted(self):
        make_request(1), make_request(2), make_request(3)
        output = self._run([
            reply(200, {"status": "CLOSED_EXPIRED", "notificationMethods": ["CALL_PHONE"]}),
            reply(200, {"status": "ACTIVE", "notificationMethods": ["CHAT"]}),
            reply(410),
        ])
        self.assertEqual([call.args[0] for call in self.request.call_args_list], ["GET"] * 3)
        self.assertIn("طلب مغلق 2", output)
        self.assertIn("شات فقط 1", output)

    def test_a_number_on_another_dealapp_customer_is_left_alone(self):
        request = make_request(1)
        Customer.objects.create(name="آخر", phone="0562354842", external_id="another-account")
        self.assertIn("الرقم لعميل آخر 1", self._run([PAGE, reply(200, {"phone": "0562354842"})]))
        self.assertIsNone(Customer.objects.get(pk=request.customer_id).phone)

    def test_a_number_already_on_file_joins_the_request_to_that_customer(self):
        request = make_request(1)
        ours = Customer.objects.create(name="آخر", phone="0562354842")
        self.assertIn("سُحب 1", self._run([PAGE, reply(200, {"phone": "0562354842"})]))
        request.refresh_from_db()
        self.assertEqual(request.customer_id, ours.pk)

    def test_repeated_refusals_end_the_run(self):
        for number in range(1, 6):
            make_request(number)
        output = self._run([PAGE, reply(400), PAGE, reply(200, {"phone": "0"}), PAGE, httpx.ConnectError("x")])
        self.assertIn("3 مرات متتالية", output)
        self.assertEqual(self.request.call_count, 6)

    def test_a_rate_limit_waits_then_carries_on_and_repeated_ones_stop(self):
        request = make_request(1)
        self._run([reply(429), PAGE, reply(429), reply(200, {"phone": "0562354842"})])
        self.assertEqual(Customer.objects.get(pk=request.customer_id).phone, "+966562354842")
        make_request(2)
        self.assertIn("طلب ديل أب التمهل", self._run([reply(429)] * 3))

    def test_the_daily_limit_counts_what_was_already_pulled(self):
        Customer.objects.create(name="اليوم", phone="0500000002", phone_pulled_at=timezone.now())
        for number in range(1, 4):
            make_request(number)
        with self.settings(DEALAPP_PHONE_DAILY_LIMIT=2):
            output = self._run([PAGE, reply(200, {"phone": "0562354842"})])
        self.assertEqual(self.request.call_count, 2)
        self.assertIn("عملاء بدون رقم: 3 | المتاح الآن: 1", output)
        self.assertIsNotNone(Customer.objects.get(phone="+966562354842").phone_pulled_at)

    def test_an_account_under_review_ends_the_run(self):
        make_request(1), make_request(2)
        output = self._run([PAGE, reply(400, None, error={"code": "error.user.underReview"})])
        self.assertIn("تحت المراجعة", output)
        self.assertEqual(self.request.call_count, 2)

    def test_a_refused_token_ends_the_run(self):
        make_request(1)
        self.assertIn("رفض ديل أب مفتاح الحساب", self._run([reply(401)]))

    def test_a_403_with_a_key_still_in_date_is_the_view_limit_not_the_key(self):
        make_request(1)
        output = self._run([reply(403)])
        self.assertIn("حد المشاهدات", output)
        self.assertNotIn("رفض ديل أب مفتاح الحساب", output)

    def test_chat_only_and_closed_requests_are_remembered_and_a_failure_is_not(self):
        chat, closed, failed = make_request(1), make_request(2), make_request(3)
        self._run([
            PAGE, reply(500),                                                    # 3: no answer this time
            reply(200, {"status": "CLOSED_DONE", "notificationMethods": ["CALL_PHONE"]}),  # 2
            reply(200, {"status": "ACTIVE", "notificationMethods": ["CHAT"]}),   # 1
        ])
        for request_obj, remembered in ((chat, True), (closed, True), (failed, False)):
            request_obj.refresh_from_db()
            self.assertEqual(request_obj.phone_asked_at is not None, remembered)
        self.assertEqual(customers_to_fill(), [(failed.customer_id, f"{3:024x}")])


class HourlyDealappPassTests(TestCase):
    """What is left of the day's numbers goes to the newest requests still without one."""

    def _run(self, replies, **settings):
        self.request = mock.Mock(side_effect=replies)
        out = StringIO()
        with mock.patch.object(httpx.Client, "request", self.request), \
                mock.patch.object(fill_customer_phones.time, "sleep"), \
                self.settings(DEALAPP_TOKEN="t", DEALAPP_PULL_PHONES=True, **settings):
            call_command("pull_dealapp_phones", stdout=out)
        return out.getvalue()

    def _pulled(self):
        return Customer.objects.exclude(phone=None).exclude(name="اليوم").count()

    def test_it_runs_with_the_other_scheduled_tasks_after_the_requests_sync(self):
        tasks = list(sync_runner.ALL_COMMANDS)
        self.assertEqual(sync_runner.ALL_COMMANDS["dealapp_phones"], "pull_dealapp_phones")
        self.assertLess(tasks.index("requests"), tasks.index("dealapp_phones"))

    def test_a_few_numbers_each_hour_the_newest_request_first(self):
        for number in range(1, 9):
            make_request(number)
        numbers = [reply(200, {"phone": f"05623548{n:02d}"}) for n in range(8)]
        self._run([step for number in numbers for step in (PAGE, number)])
        self.assertEqual(self._pulled(), 5)
        newest = PropertyRequest.objects.order_by("-id")[:5]
        self.assertTrue(all(request_obj.customer.phone for request_obj in newest))

    def test_some_of_the_daily_limit_is_kept_for_new_requests(self):
        for index in range(3):
            Customer.objects.create(name="اليوم", phone=f"050000010{index}", phone_pulled_at=timezone.now())
        for number in range(1, 6):
            make_request(number)
        output = self._run([PAGE, reply(200, {"phone": "0562354841"}), PAGE, reply(200, {"phone": "0562354842"})],
                           DEALAPP_PHONE_DAILY_LIMIT=15)
        self.assertEqual(self._pulled(), 2)  # 15 a day, 3 used, 10 kept for new requests
        self.assertIn("المتاح الآن: 2", output)
        self.assertEqual(self._run([], DEALAPP_PHONE_DAILY_LIMIT=13).count("تم سحبه"), 0)
        self.request.assert_not_called()

    def test_chat_only_requests_do_not_use_up_the_hour(self):
        for number in range(1, 5):
            make_request(number)
        chat = reply(200, {"status": "ACTIVE", "notificationMethods": ["CHAT"]})
        self._run([chat, chat, chat, PAGE, reply(200, {"phone": "0562354841"})])
        self.assertEqual(self._pulled(), 1)
        self.assertEqual(PropertyRequest.objects.exclude(phone_asked_at=None).count(), 3)

    def test_it_can_be_turned_off(self):
        make_request(1)
        self.request = mock.Mock()
        out = StringIO()
        with mock.patch.object(httpx.Client, "request", self.request), self.settings(DEALAPP_TOKEN="t", DEALAPP_PULL_PHONES=False):
            call_command("pull_dealapp_phones", stdout=out)
        self.request.assert_not_called()
        self.assertIn("متوقف", out.getvalue())
