from datetime import datetime, timezone as dt_timezone
from io import StringIO
from unittest import mock

from django.test import SimpleTestCase, TestCase

from listings.api.serializers import PropertyRequestSerializer, PropertySerializer
from listings.management.commands.check_listings import LIVE, Command as CheckCommand
from listings.management.commands.sync_ads import listing_date
from listings.management.commands.sync_ads_aqar import aqar_listing_date
from listings.management.commands.sync_requests import request_details
from listings.models import Customer, Property, PropertyRequest
from listings.sync_runner import source_datetime

NOV_10 = datetime(2026, 11, 10, 20, 49, 21, 502000, tzinfo=dt_timezone.utc)


def make_request(external_id=None, phone="0500000071"):
    return PropertyRequest.objects.create(
        customer=Customer.objects.create(name="Buyer", phone=phone), external_id=external_id,
        purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
        city="الرياض", district="الملقا",
    )


def make_property(external_id=None):
    return Property.objects.create(
        title="عقار", city="الرياض", purpose="للبيع", property_type="شقة",
        district="الملقا", price_display="400,000", external_id=external_id,
    )


class SourceDateParsingTests(SimpleTestCase):
    def test_dealapp_text_and_aqar_seconds(self):
        self.assertEqual(source_datetime("2026-11-10T20:49:21.502Z"), NOV_10)
        self.assertEqual(source_datetime(1794338696), datetime.fromtimestamp(1794338696, tz=dt_timezone.utc))

    def test_nothing_usable_gives_none(self):
        for value in (None, "", 0, -5, True, "not a date"):
            self.assertIsNone(source_datetime(value), value)

    def test_aqar_uses_create_time_when_not_published(self):
        self.assertEqual(
            aqar_listing_date({"published_at": None, "create_time": 1794338696}),
            {"listed_at": datetime.fromtimestamp(1794338696, tz=dt_timezone.utc)},
        )
        self.assertEqual(aqar_listing_date({}), {})

    def test_dealapp_ad_date_falls_back_to_the_list_item(self):
        self.assertEqual(listing_date({}, {"createdAt": "2026-11-10T20:49:21.502Z"}), {"listed_at": NOV_10})
        self.assertEqual(listing_date({}, {}), {})

    def test_serious_requests(self):
        self.assertEqual(
            request_details({"createdAt": "2026-11-10T20:49:21.502Z", "requestType": "SERIOUS"}),
            {"requested_at": NOV_10, "is_serious": True},
        )
        self.assertEqual(request_details({"requestType": "NORMAL"}), {"is_serious": False})
        # Without a type, an earlier "serious" stays as it was.
        self.assertEqual(request_details({}), {})


class OwnRowsAreDatedTests(TestCase):
    def test_our_listings_and_requests_are_dated_when_added(self):
        self.assertIsNotNone(make_property().listed_at)
        self.assertIsNotNone(make_request().requested_at)

    def test_synced_rows_wait_for_the_source_date(self):
        self.assertIsNone(make_property("6000001").listed_at)
        self.assertIsNone(make_request("a" * 24).requested_at)

    def test_the_api_sends_the_dates_and_the_serious_flag(self):
        self.assertIn("listed_at", PropertySerializer(make_property()).data)
        data = PropertyRequestSerializer(make_request()).data
        self.assertIn("requested_at", data)
        self.assertFalse(data["is_serious"])


class DailyCheckFillsDatesTests(TestCase):
    """Older synced rows get their dates from the answers the daily check already receives."""

    def setUp(self):
        self.command = CheckCommand()
        self.command.stdout = StringIO()
        self.command.SOURCES = {
            "dealapp_requests": {"model": PropertyRequest, "regex": r"^[0-9a-f]{24}$", "batch": 60, "delay": 0},
        }

    def _client(self, body):
        response = mock.Mock(status_code=200)
        response.json.return_value = body
        client = mock.Mock()
        client.get.return_value = response
        return client

    def test_a_live_request_gets_its_date_and_serious_flag(self):
        request = make_request("a" * 24)
        client = self._client({"data": {"status": "ACTIVE", "requestType": "SERIOUS", "createdAt": "2026-11-10T20:49:21.502Z"}})
        self.command._check_source(
            "dealapp_requests", lambda ext_id: self.command._check_dealapp_request(client, "token", ext_id)
        )
        request.refresh_from_db()
        self.assertEqual((request.requested_at, request.is_serious), (NOV_10, True))

    def test_an_answer_without_dates_changes_nothing(self):
        request = make_request("b" * 24)
        client = self._client({"data": {"status": "ACTIVE"}})
        self.assertEqual(self.command._check_dealapp_request(client, "token", "b" * 24), LIVE)
        self.command._check_source(
            "dealapp_requests", lambda ext_id: self.command._check_dealapp_request(client, "token", ext_id)
        )
        request.refresh_from_db()
        self.assertEqual((request.requested_at, request.is_serious), (None, False))
