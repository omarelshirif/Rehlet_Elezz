from io import StringIO
from unittest import mock
from urllib.parse import unquote

from django.test import SimpleTestCase, TestCase

from listings.management.commands.check_listings import Command as CheckCommand
from listings.maps import aqar_location, dealapp_location, map_link
from listings.models import Customer, Property, PropertyMatch, PropertyRequest

RIYADH = "https://www.google.com/maps?q=24.603910,46.595516"


class MapLinkTests(SimpleTestCase):
    def test_reads_each_source(self):
        self.assertEqual(aqar_location({"location": {"lat": 24.60391, "lng": 46.595516}}), {"location_url": RIYADH})
        # DealApp keeps [longitude, latitude].
        self.assertEqual(dealapp_location({"location": {"value": {"coordinates": [46.595516, 24.60391]}}}), {"location_url": RIYADH})
        self.assertEqual(
            dealapp_location({}, {"regaRawData": {"location": {"latitude": "24.60391", "longitude": "46.595516"}}}),
            {"location_url": RIYADH},
        )

    def test_no_link_for_a_missing_or_impossible_point(self):
        for lat, lng in ((0, 0), (None, None), ("x", 46), (46.6, 24.6)):
            self.assertEqual(map_link(lat, lng), "", (lat, lng))
        self.assertEqual(aqar_location({}), {})
        self.assertEqual(dealapp_location({"location": {"value": {"coordinates": [0, 0]}}}), {})


class DailyCheckFillsLinksTests(TestCase):
    def setUp(self):
        self.command = CheckCommand()
        self.command.stdout = StringIO()
        self.command.SOURCES = {"aqar": {"model": Property, "regex": r"^[0-9]+$", "batch": 300, "delay": 0}}

    def _check(self):
        response = mock.Mock(status_code=200)
        response.json.return_value = {"data": {"Listing": {"get": {"id": 1, "location": {"lat": 24.60391, "lng": 46.595516}}}}}
        client = mock.Mock()
        client.post.return_value = response
        self.command._check_source("aqar", lambda ext_id: self.command._check_aqar(client, ext_id))

    def test_fills_an_empty_link_and_leaves_one_an_employee_set(self):
        empty = Property.objects.create(title="a", external_id="111")
        mine = Property.objects.create(title="b", external_id="222", location_url="https://maps.app.goo.gl/mine")
        self._check()
        empty.refresh_from_db()
        mine.refresh_from_db()
        self.assertEqual((empty.location_url, mine.location_url), (RIYADH, "https://maps.app.goo.gl/mine"))


class MessageTests(TestCase):
    def test_the_whatsapp_message_carries_the_map_link_when_there_is_one(self):
        customer = Customer.objects.create(name="عميل", phone="0500000099")
        request = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="أرض", property_category="أرض", city="الرياض", district="الخير",
        )
        prop = Property.objects.create(title="أرض", district="الخير", city="الرياض", price_display="420,000")
        match = PropertyMatch.objects.create(request=request, property=prop, match_score=90)
        self.assertNotIn("الخريطة", unquote(match.generate_whatsapp_link()))
        Property.objects.filter(pk=prop.pk).update(location_url=RIYADH)
        match.refresh_from_db()
        self.assertIn(f"🗺️ الموقع على الخريطة: {RIYADH}", unquote(match.generate_whatsapp_link()))
