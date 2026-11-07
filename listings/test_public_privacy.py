from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from listings.models import Customer, Inquiry, Property

PRIVATE_FIELDS = {
    "owner", "agent_name", "agent_phone", "advertiser_name", "advertiser_phone",
    "advertiser_type", "commission", "link", "external_id", "address",
}


class PublicPropertyPrivacyTests(APITestCase):
    def setUp(self):
        owner = Customer.objects.create(name="Owner", phone="0511111111")
        self.prop = Property.objects.create(
            title="t", external_id="ext-1", owner=owner, commission=100,
            advertiser_name="Advertiser", advertiser_phone="0522222222",
            agent_name="Agent", agent_phone="0533333333", link="https://example.com/ad",
            description="للتواصل 0544444444 أو ٠٥٥ ٥٥٥ ٥٥٥٥ والسعر 1,500,000 ريال",
            features="واتساب +966 55 123 4567",
        )

    def _public(self, prop=None):
        resp = self.client.get(f"/api/properties/{(prop or self.prop).id}/")
        self.assertEqual(resp.status_code, 200)
        return resp

    def test_no_private_fields_for_visitors(self):
        data = self._public().data
        self.assertEqual(PRIVATE_FIELDS & set(data), set())
        self.assertEqual(data["contact_phone"], settings.AGENCY_PHONE)
        self.assertEqual(data["contact_name"], settings.AGENCY_NAME)
        for phone in ("511111111", "0522222222", "0533333333", "example.com"):
            self.assertNotIn(phone, str(self._public().content))

    def test_phone_numbers_in_listing_text_are_hidden_but_prices_stay(self):
        data = self._public().data
        self.assertNotIn("0544444444", data["description"])
        self.assertNotIn("٠٥٥", data["description"])
        self.assertIn("1,500,000", data["description"])
        self.assertNotIn("123 4567", data["features"])

    def test_agency_listing_shows_the_agency_contact_only(self):
        self.prop.is_agency_property = True
        self.prop.save()
        data = self._public().data
        self.assertEqual(data["contact_phone"], "0533333333")
        self.assertEqual(data["contact_name"], "Agent")
        self.assertNotIn("0522222222", str(self._public().content))

    def test_agency_listing_without_an_agent_shows_the_agency(self):
        self.prop.is_agency_property = True
        self.prop.agent_phone = ""
        self.prop.save()
        data = self._public().data
        self.assertEqual(data["contact_phone"], settings.AGENCY_PHONE)
        self.assertEqual(data["contact_name"], settings.AGENCY_NAME)

    def test_employees_still_see_everything(self):
        staff = User.objects.create_user(username="s1", password="pw12345678", is_staff=True)
        self.client.force_authenticate(staff)
        resp = self.client.get(f"/api/employee/properties/{self.prop.id}/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["advertiser_phone"], "0522222222")
        self.assertEqual(resp.data["owner"]["phone"], "+966511111111")
        self.assertIn("0544444444", resp.data["description"])


class PublicInquiryTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.prop = Property.objects.create(title="t", external_id="ext-2")

    def _post(self, **overrides):
        payload = {
            "property": self.prop.id, "message": "هل العقار متاح؟",
            "customer_name": "Visitor", "customer_phone": "050 000 0001",
        }
        payload.update(overrides)
        return self.client.post("/api/inquiries/", payload, format="json")

    def test_visitor_inquiry_is_saved_with_a_new_customer(self):
        resp = self._post()
        self.assertEqual(resp.status_code, 201)
        inquiry = Inquiry.objects.get()
        self.assertEqual(inquiry.customer.phone, "+966500000001")
        self.assertEqual(inquiry.customer.name, "Visitor")
        self.assertEqual(inquiry.status, "new")
        self.assertNotIn("customer_phone", resp.data)

    def test_arabic_digits_are_accepted(self):
        self.assertEqual(self._post(customer_phone="٠٥٠٠٠٠٠٠٠٢").status_code, 201)
        self.assertEqual(Customer.objects.get().phone, "+966500000002")

    def test_returning_customer_is_reused_and_not_renamed(self):
        Customer.objects.create(name="Existing", phone="0500000001")
        self.assertEqual(self._post(customer_name="Someone Else").status_code, 201)
        self.assertEqual(Customer.objects.count(), 1)
        self.assertEqual(Customer.objects.get().name, "Existing")

    def test_invalid_input_is_rejected(self):
        self.assertEqual(self._post(customer_phone="abc").status_code, 400)
        self.assertEqual(self._post(customer_phone="123").status_code, 400)
        self.assertEqual(self._post(message="").status_code, 400)
        self.assertEqual(self._post(property=999999).status_code, 400)
        self.assertEqual(Inquiry.objects.count(), 0)

    def test_visitor_cannot_set_status(self):
        self._post(status="closed")
        self.assertEqual(Inquiry.objects.get().status, "new")

    def test_too_many_inquiries_are_throttled(self):
        with mock.patch.object(ScopedRateThrottle, "THROTTLE_RATES", {"public_inquiries": "2/hour"}):
            self.assertEqual(self._post().status_code, 201)
            self.assertEqual(self._post().status_code, 201)
            self.assertEqual(self._post().status_code, 429)


class EmployeeInquiryInboxTests(APITestCase):
    def setUp(self):
        customer = Customer.objects.create(name="Visitor", phone="0500000003")
        prop = Property.objects.create(title="عقار", external_id="ext-3")
        self.inquiry = Inquiry.objects.create(customer=customer, property=prop, message="سؤال")
        self.url = f"/api/employee/inquiries/{self.inquiry.id}/"
        self.staff = User.objects.create_user(username="s2", password="pw12345678", is_staff=True)

    def test_inbox_lists_contact_details_for_staff(self):
        self.client.force_authenticate(self.staff)
        resp = self.client.get("/api/employee/inquiries/")
        self.assertEqual(resp.status_code, 200)
        row = resp.data["results"][0]
        self.assertEqual(row["customer_phone"], "+966500000003")
        self.assertEqual(row["property_title"], "عقار")

    def test_status_can_be_updated_but_nothing_else(self):
        self.client.force_authenticate(self.staff)
        resp = self.client.patch(self.url, {"status": "contacted", "message": "تغيير"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.inquiry.refresh_from_db()
        self.assertEqual(self.inquiry.status, "contacted")
        self.assertEqual(self.inquiry.message, "سؤال")
        self.assertEqual(self.client.patch(self.url, {"status": "nope"}, format="json").status_code, 400)

    def test_inbox_is_staff_only(self):
        self.assertEqual(self.client.get("/api/employee/inquiries/").status_code, 401)
        self.assertEqual(self.client.patch(self.url, {"status": "closed"}, format="json").status_code, 401)
        self.client.force_authenticate(User.objects.create_user(username="plain2", password="pw12345678"))
        self.assertEqual(self.client.get("/api/employee/inquiries/").status_code, 403)
        self.assertEqual(self.client.patch(self.url, {"status": "closed"}, format="json").status_code, 403)
