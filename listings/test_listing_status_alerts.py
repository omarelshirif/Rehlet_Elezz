from datetime import timedelta
from io import StringIO
from unittest import mock
from urllib.parse import unquote

import httpx
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from listings import alerts, matcher, sync_runner
from listings.management.commands.check_listings import ENDED, LIVE, STOP, UNKNOWN, Command
from listings.models import Customer, Inquiry, Property, PropertyMatch, PropertyRequest


def make_request(phone="0500000031", **overrides):
    fields = dict(
        purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
        request_type="شراء", city="الرياض", district="الملقا", max_price=500000,
    )
    fields.update(overrides)
    return PropertyRequest.objects.create(customer=Customer.objects.create(name="Buyer", phone=phone), **fields)


def make_property(external_id="6000001", **overrides):
    fields = dict(
        title="عقار", city="الرياض", purpose="للبيع", property_type="شقة",
        district="الملقا", price_display="400,000", external_id=external_id,
        image_count=1,  # matches only show for listings with photos
    )
    fields.update(overrides)
    return Property.objects.create(**fields)


def response(status=200, body=None):
    return httpx.Response(status, json=body if body is not None else {}, request=httpx.Request("GET", "https://x"))


class SourceAnswerTests(TestCase):
    """Only an explicit answer from the source may end a listing."""

    def setUp(self):
        self.command = Command()

    def _aqar(self, result):
        client = mock.Mock()
        client.post = mock.Mock(side_effect=result) if isinstance(result, Exception) else mock.Mock(return_value=result)
        return self.command._check_aqar(client, "123")

    def _dealapp(self, result):
        client = mock.Mock()
        client.get = mock.Mock(side_effect=result) if isinstance(result, Exception) else mock.Mock(return_value=result)
        return self.command._check_dealapp(client, "token", "a" * 24)

    def test_aqar(self):
        self.assertEqual(self._aqar(response(body={"errors": [{"message": "الإعلان غير موجود"}], "data": None})), ENDED)
        self.assertEqual(self._aqar(response(body={"data": {"Listing": {"get": {"id": 123}}}})), LIVE)
        self.assertEqual(self._aqar(response(body={"errors": [{"message": "خطأ آخر"}]})), UNKNOWN)
        self.assertEqual(self._aqar(response(403)), UNKNOWN)
        self.assertEqual(self._aqar(response(500)), UNKNOWN)
        self.assertEqual(self._aqar(response(429)), STOP)
        self.assertEqual(self._aqar(httpx.ConnectTimeout("slow")), UNKNOWN)

    def test_dealapp(self):
        self.assertEqual(self._dealapp(response(410)), ENDED)
        self.assertEqual(self._dealapp(response(body={"data": {"published": False}})), ENDED)
        self.assertEqual(self._dealapp(response(body={"data": {"published": True}})), LIVE)
        self.assertEqual(self._dealapp(response(403)), UNKNOWN)
        self.assertEqual(self._dealapp(response(500)), UNKNOWN)
        self.assertEqual(self._dealapp(response(429)), STOP)
        self.assertEqual(self._dealapp(httpx.ConnectTimeout("slow")), UNKNOWN)


class CheckBatchTests(TestCase):
    def setUp(self):
        self.command = Command()
        self.command.stdout = StringIO()
        self.command.SOURCES = {"aqar": {"regex": r"^[0-9]+$", "batch": 300, "delay": 0}}

    def _run(self, answers):
        answers = iter(answers)
        self.command._check_source("aqar", lambda external_id: next(answers))

    def test_ended_listing_is_marked_and_unknown_is_retried_later(self):
        ended, live, unknown = make_property("1"), make_property("2"), make_property("3")
        self._run([ENDED, LIVE, UNKNOWN])
        ended.refresh_from_db(), live.refresh_from_db(), unknown.refresh_from_db()
        self.assertFalse(ended.is_active)
        self.assertIsNotNone(ended.source_ended_at)
        self.assertTrue(live.is_active)
        self.assertIsNotNone(live.source_checked_at)
        self.assertTrue(unknown.is_active)
        self.assertIsNone(unknown.source_checked_at)

    def test_rate_limit_stops_the_batch_but_keeps_earlier_answers(self):
        first, second = make_property("1"), make_property("2")
        self._run([ENDED, STOP])
        first.refresh_from_db(), second.refresh_from_db()
        self.assertFalse(first.is_active)
        self.assertIsNone(second.source_checked_at)

    def test_implausible_share_of_ended_listings_changes_nothing(self):
        for i in range(10):
            make_property(str(i + 1))
        with self.assertRaises(CommandError):
            self._run([ENDED] * 10)
        self.assertEqual(Property.objects.filter(is_active=True).count(), 10)

    def test_listings_are_not_rechecked_within_a_day_and_own_listings_never(self):
        make_property("1", source_checked_at=timezone.now())
        make_property("2", is_agency_property=True)
        make_property("not-a-source-id")
        due = make_property("3", source_checked_at=timezone.now() - timedelta(days=2))
        never = make_property("4")
        self.assertEqual([pk for pk, _ in self.command._batch("aqar")], [never.pk, due.pk])

    def test_batch_runs_as_a_background_task_but_not_a_panel_button(self):
        self.assertIn("check_listings", sync_runner.ALL_COMMANDS)
        self.assertNotIn("check_listings", sync_runner.TASK_COMMANDS)
        with mock.patch("listings.management.commands.check_listings.Command.handle", return_value=None) as handle:
            call_command("check_listings")
        handle.assert_called_once()


class EndedListingVisibilityTests(APITestCase):
    def setUp(self):
        self.request_obj = make_request()
        self.prop = make_property()
        self.match = PropertyMatch.objects.get(request=self.request_obj, property=self.prop)
        Property.objects.filter(pk=self.prop.pk).update(is_active=False)
        self.url = f"/api/employee/requests/{self.request_obj.id}/matches/"
        self.staff = User.objects.create_user(username="s9", password="pw12345678", is_staff=True)

    def test_visitors_cannot_see_an_ended_listing(self):
        # Gone, and said to be: the page offers similar listings instead (410, not a bare 404).
        response = self.client.get(f"/api/properties/{self.prop.id}/")
        self.assertEqual((response.status_code, response.data["ended"]), (410, True))
        self.assertNotIn("title", response.data)
        self.assertEqual(self.client.get("/api/properties/?source=customers").data["count"], 0)

    def test_its_matches_are_hidden_unless_someone_worked_on_them(self):
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.get(self.url).data["matches"], [])
        self.assertEqual(self.client.get(self.url).data["hidden_matches"], 1)

        PropertyMatch.objects.filter(pk=self.match.pk).update(is_handled=True)
        row = self.client.get(self.url).data["matches"][0]
        self.assertFalse(row["property"]["is_active"])

    def test_employees_still_see_it_marked_as_ended(self):
        self.client.force_authenticate(self.staff)
        resp = self.client.get(f"/api/employee/properties/{self.prop.id}/")
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.data["is_active"])

    def test_no_new_matches_form_with_an_ended_listing(self):
        PropertyMatch.objects.all().delete()
        matcher.find_matches_for_request(self.request_obj)
        make_request(phone="0500000032")
        matcher.run_pending_matches()
        self.assertEqual(PropertyMatch.objects.count(), 0)

    def test_listing_that_comes_back_matches_again(self):
        PropertyMatch.objects.all().delete()
        self.prop.is_active = True
        self.prop.save(update_fields=["is_active"])
        matcher.run_pending_matches()
        self.assertTrue(PropertyMatch.objects.filter(property=self.prop).exists())


class NewMatchAlertTests(APITestCase):
    def setUp(self):
        self.request_obj = make_request()
        self.prop = make_property()
        self.match = PropertyMatch.objects.get(request=self.request_obj, property=self.prop)
        self.client.force_authenticate(User.objects.create_user(username="s10", password="pw12345678", is_staff=True))

    def _alerts(self):
        return self.client.get("/api/employee/alerts/").data["new_matches"]

    def test_counts_recent_good_unhandled_matches(self):
        self.assertEqual(self._alerts(), 1)
        row = self.client.get("/api/employee/matches/").data["matches"][0]
        self.assertEqual(row["new_matches"], 1)

    def test_handled_old_or_weak_matches_do_not_count(self):
        PropertyMatch.objects.filter(pk=self.match.pk).update(is_handled=True)
        self.assertEqual(self._alerts(), 0)
        PropertyMatch.objects.filter(pk=self.match.pk).update(is_handled=False, match_score=10)
        self.assertEqual(self._alerts(), 0)
        PropertyMatch.objects.filter(pk=self.match.pk).update(
            match_score=90, created_at=timezone.now() - timedelta(days=2),
        )
        self.assertEqual(self._alerts(), 0)

    def test_requests_with_the_newest_matches_come_first(self):
        other = make_request(phone="0500000033", district="النرجس")
        make_property("6000002", district="النرجس")
        PropertyMatch.objects.filter(request=other).update(created_at=timezone.now() - timedelta(days=3))
        matcher.refresh_latest_match([other.id])
        rows = self.client.get("/api/employee/matches/").data["matches"]
        self.assertEqual([row["id"] for row in rows], [self.request_obj.id, other.id])

    def test_alerts_require_staff(self):
        self.client.force_authenticate(User.objects.create_user(username="plain4", password="pw12345678"))
        self.assertEqual(self.client.get("/api/employee/alerts/").status_code, 403)


TELEGRAM_ON = dict(MATCH_ALERTS_TELEGRAM=True, TELEGRAM_BOT_TOKEN="SECRET-TOKEN", TELEGRAM_CHAT_ID="1")


class TelegramDigestTests(TestCase):
    def setUp(self):
        self.prop = make_property()
        self.request_obj = make_request()
        self.match = PropertyMatch.objects.get(request=self.request_obj)

    @override_settings(MATCH_ALERTS_TELEGRAM=False, TELEGRAM_BOT_TOKEN="SECRET-TOKEN", TELEGRAM_CHAT_ID="1")
    def test_nothing_is_sent_unless_turned_on(self):
        with mock.patch("listings.alerts.httpx.post") as post:
            self.assertEqual(alerts.send_match_digest(), 0)
        post.assert_not_called()

    @override_settings(**TELEGRAM_ON)
    def test_each_match_is_reported_once_without_customer_details(self):
        with mock.patch("listings.alerts.httpx.post", return_value=response(body={"ok": True})) as post:
            self.assertEqual(alerts.send_match_digest(), 1)
            self.assertEqual(alerts.send_match_digest(), 0)
        post.assert_called_once()
        text = post.call_args.kwargs["json"]["text"]
        self.assertNotIn("Buyer", text)
        self.assertNotIn("0500000031", text)
        self.assertIn("/employee/matches", text)

    @override_settings(**TELEGRAM_ON)
    def test_failed_send_is_retried_and_never_logs_the_token(self):
        error = httpx.ConnectError("failed for https://api.telegram.org/botSECRET-TOKEN/sendMessage")
        with mock.patch("listings.alerts.httpx.post", side_effect=error):
            with self.assertLogs("listings.alerts", level="WARNING") as logs:
                self.assertEqual(alerts.send_match_digest(), 0)
        self.assertNotIn("SECRET-TOKEN", "".join(logs.output))
        self.match.refresh_from_db()
        self.assertIsNone(self.match.notified_at)

    @override_settings(**TELEGRAM_ON)
    def test_turning_it_on_does_not_report_the_backlog(self):
        PropertyMatch.objects.filter(pk=self.match.pk).update(created_at=timezone.now() - timedelta(days=3))
        with mock.patch("listings.alerts.httpx.post") as post:
            self.assertEqual(alerts.send_match_digest(), 0)
        post.assert_not_called()
        self.match.refresh_from_db()
        self.assertIsNotNone(self.match.notified_at)


class PricePeriodTests(APITestCase):
    def setUp(self):
        cache.clear()

    def _period(self, **fields):
        prop = make_property(external_id=str(Property.objects.count() + 100), **fields)
        return self.client.get(f"/api/properties/{prop.id}/").data["price_period"]

    def test_visitors_see_how_often_rent_is_paid(self):
        self.assertEqual(self._period(purpose="للإيجار", price_display="60,000", rent_period="annual"), "annual")
        self.assertEqual(self._period(purpose="للإيجار", price_display="5,000", rent_period="monthly"), "monthly")
        self.assertEqual(self._period(purpose="للإيجار", price_display="800", rent_period="daily"), "daily")

    def test_period_is_inferred_when_the_label_cannot_be_believed(self):
        self.assertEqual(self._period(purpose="للإيجار", price_display="2,275", rent_period="annual"), "monthly")
        self.assertEqual(self._period(purpose="للإيجار", price_display="65,000"), "annual")

    def test_no_period_for_sales_or_missing_prices(self):
        self.assertEqual(self._period(purpose="للبيع", price_display="900,000", rent_period="annual"), "")
        self.assertEqual(self._period(purpose="للإيجار", price_display="0"), "")

    def test_list_includes_the_period(self):
        make_property(purpose="للإيجار", price_display="5,000", rent_period="monthly")
        row = self.client.get("/api/properties/?source=customers").data["results"][0]
        self.assertEqual(row["price_period"], "monthly")


class UnpricedListingTests(APITestCase):
    def test_price_range_leaves_out_listings_with_no_price(self):
        make_property("7001", price_display="0")
        priced = make_property("7002", price_display="100,000")
        results = self.client.get("/api/properties/?source=customers&max_price=500000").data["results"]
        self.assertEqual([row["id"] for row in results], [priced.id])

    def test_unpriced_listing_stays_in_the_list_without_a_range(self):
        make_property("7001", price_display="0")
        self.assertEqual(self.client.get("/api/properties/?source=customers").data["count"], 1)


class WhatsappMessageTests(TestCase):
    def _message(self, **fields):
        make_request()
        make_property(**fields)
        link = PropertyMatch.objects.get().generate_whatsapp_link()
        return unquote(link)

    def test_rent_message_says_the_period(self):
        self.assertIn("5,000 ر.س شهريًا", self._rent())

    def _rent(self):
        request_obj = make_request(purpose="للإيجار", max_price=None)
        make_property(purpose="للإيجار", price_display="5,000", rent_period="monthly")
        return unquote(PropertyMatch.objects.get(request=request_obj).generate_whatsapp_link())

    def test_unpriced_message_does_not_say_zero(self):
        message = self._message(price_display="0")
        self.assertIn("عند التواصل", message)
        self.assertNotIn("0 ر.س", message)


class NavBadgeTests(APITestCase):
    """The gold numbers beside requests, properties, inquiries and customers."""

    def setUp(self):
        self.request_obj = make_request()
        self.prop = make_property()
        self.client.force_authenticate(User.objects.create_user(username="s11", password="pw12345678", is_staff=True))

    def _alerts(self):
        return self.client.get("/api/employee/alerts/").data

    def test_counts_what_arrived_in_the_last_day(self):
        data = self._alerts()
        self.assertEqual(data["new_requests"], 1)
        self.assertEqual(data["new_properties"], 1)
        self.assertEqual(data["new_customers"], Customer.objects.count())
        self.assertGreaterEqual(data["new_customers"], 1)

    def test_older_or_hidden_rows_do_not_count(self):
        old = timezone.now() - timedelta(days=2)
        PropertyRequest.objects.update(created_at=old)
        Customer.objects.update(created_at=old)
        Property.objects.update(is_active=False)
        data = self._alerts()
        self.assertEqual((data["new_requests"], data["new_properties"], data["new_customers"]), (0, 0, 0))

    def test_customers_from_before_dates_were_kept_never_count(self):
        Customer.objects.update(created_at=None)
        self.assertEqual(self._alerts()["new_customers"], 0)

    def test_inquiries_count_until_someone_replies(self):
        inquiry = Inquiry.objects.create(customer=self.request_obj.customer, property=self.prop)
        Inquiry.objects.filter(pk=inquiry.pk).update(created_at=timezone.now() - timedelta(days=5))
        self.assertEqual(self._alerts()["new_inquiries"], 1)
        Inquiry.objects.filter(pk=inquiry.pk).update(status="contacted")
        self.assertEqual(self._alerts()["new_inquiries"], 0)
