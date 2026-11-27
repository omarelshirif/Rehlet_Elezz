from decimal import Decimal
from urllib.parse import unquote

from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APITestCase

from listings.models import Customer, Property, PropertyMatch, PropertyRequest, budget_display


class MissingTitleTests(APITestCase):
    def test_listing_without_a_title_gets_a_readable_one(self):
        prop = Property.objects.create(
            title="", external_id="1", property_type="شقة", purpose="للإيجار", district="الملقا", city="الرياض",
        )
        self.assertEqual(prop.title, "شقة للإيجار في الملقا")

    def test_a_real_title_is_kept(self):
        self.assertEqual(Property.objects.create(title="فيلا مميزة", external_id="2").title, "فيلا مميزة")

    def test_title_is_filled_when_sync_updates_with_an_empty_one(self):
        prop = Property.objects.create(title="قديم", external_id="3", property_type="دور", purpose="للبيع", city="الرياض")
        Property.objects.update_or_create(external_id="3", defaults={"title": ""})
        prop.refresh_from_db()
        self.assertEqual(prop.title, "دور للبيع في الرياض")


class RequestDisplayTests(APITestCase):
    def _request(self, **overrides):
        customer = Customer.objects.create(name="A", phone=None, external_id=f"c{Customer.objects.count()}")
        fields = dict(customer=customer, purpose="للإيجار", property_type="شقة", city="الرياض", district="الملقا")
        fields.update(overrides)
        return PropertyRequest.objects.create(**fields)

    def test_request_type_comes_from_purpose_when_sources_leave_it_empty(self):
        self.assertEqual(self._request(purpose="للإيجار").request_type, "إيجار")
        self.assertEqual(self._request(purpose="للبيع").request_type, "شراء")
        self.assertEqual(self._request(purpose="بيع").request_type, "شراء")
        self.assertEqual(self._request(purpose="للبيع", request_type="إيجار").request_type, "إيجار")

    def test_budget_is_shown_for_requests_from_the_forms(self):
        self.assertEqual(self._request(max_price=Decimal("500000")).price_display, "حتى 500,000 ريال")
        self.assertEqual(self._request(min_price=100, max_price=200).price_display, "100 - 200 ريال")
        self.assertEqual(self._request(min_price=100).price_display, "من 100 ريال")

    def test_market_price_text_from_a_source_is_kept(self):
        self.assertEqual(self._request(price_display="سعر السوق").price_display, "سعر السوق")

    def test_format(self):
        self.assertEqual(budget_display(Decimal("300"), Decimal("300")), "300 ريال")
        self.assertIsNone(budget_display(None, None))


class WhatsappAddressTests(APITestCase):
    def test_message_uses_the_district_when_there_is_no_address(self):
        customer = Customer.objects.create(name="A", phone="0512345678")
        request_obj = PropertyRequest.objects.create(
            customer=customer, purpose="للبيع", property_type="شقة", city="الرياض", district="الملقا",
        )
        Property.objects.create(title="t", external_id="1", city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا")
        message = unquote(PropertyMatch.objects.get(request=request_obj).generate_whatsapp_link())
        self.assertIn("الموقع: الملقا - الرياض", message)
        self.assertNotIn("غير محدد", message)


class LoginMessageTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_wrong_password_message_is_arabic(self):
        User.objects.create_user(username="someone", password="pw12345678")
        resp = self.client.post("/api/auth/login/", {"username": "someone", "password": "wrong"}, format="json")
        self.assertEqual(resp.status_code, 401)
        self.assertRegex(resp.data["detail"], "[؀-ۿ]")


class AllListingsSourceTests(APITestCase):
    def setUp(self):
        cache.clear()
        Property.objects.create(title="وكالة", external_id="1", is_agency_property=True, district="الملقا", image_count=1)
        Property.objects.create(title="عميل", external_id="2", district="النرجس", image_count=1)

    def test_all_shows_both_sources(self):
        self.assertEqual(self.client.get("/api/properties/?source=all").data["count"], 2)
        self.assertEqual(self.client.get("/api/properties/filters/?source=all").data["districts"], ["الملقا", "النرجس"])

    def test_each_source_still_filters(self):
        self.assertEqual(self.client.get("/api/properties/?source=agency").data["count"], 1)
        self.assertEqual(self.client.get("/api/properties/?source=customers").data["count"], 1)
        self.assertEqual(self.client.get("/api/properties/filters/?source=agency").data["districts"], ["الملقا"])
