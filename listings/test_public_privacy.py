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


# What only the staff's lists carry about a listing (see the review's item د-5).
STAFF_LIST_FIELDS = {
    "listing_kind", "commission_share", "manager", "manager_name", "source", "open_requests",
    "duplicate_of", "image_count", "advert_image_count", "market", "district_market",
}
# Every filter and order the public list takes, with a value that keeps the listing below in it.
PUBLIC_PARAMS = (
    "", "q=secretville", "sort=-date", "sort=price", "sort=-area", "category=فلل وقصور", "property_type=فيلا",
    "min_area=100&max_area=900", "min_rooms=2", "min_bathrooms=1", "district=الملقا", "city=الرياض",
    "min_price=1&max_price=9000000", "purpose=للبيع",
)


class PublicListPrivacyTests(APITestCase):
    def setUp(self):
        cache.clear()
        owner = Customer.objects.create(name="Owner Name", phone="0511111111")
        self.prop = Property.objects.create(
            title="secretville villa", external_id="broker-77", owner=owner, commission=100,
            listing_kind=Property.BROKER, commission_share=50, license_number="7200123456",
            advertiser_name="Advertiser Co", advertiser_phone="0522222222",
            agent_name="Agent Name", agent_phone="0533333333", link="https://source.example/ad",
            city="الرياض", district="الملقا", purpose="للبيع", property_type="فيلا",
            price_display="1,500,000", area=300, rooms=4, bathrooms=3, image_count=2,
        )
        self.secrets = ("511111111", "0522222222", "0533333333", "Advertiser Co", "Agent Name", "Owner Name",
                        "source.example", "broker-77", '"commission', '"listing_kind')

    def _assert_nothing_private(self, response, where):
        self.assertEqual(response.status_code, 200, where)
        body = response.content.decode()
        for secret in self.secrets:
            self.assertNotIn(secret, body, (where, secret))

    def test_the_list_carries_no_staff_field_under_any_filter_or_order(self):
        for params in PUBLIC_PARAMS:
            response = self.client.get(f"/api/properties/?source=all&{params}")
            self._assert_nothing_private(response, params)
            self.assertEqual(response.data["count"], 1, params)
            self.assertEqual((PRIVATE_FIELDS | STAFF_LIST_FIELDS) & set(response.data["results"][0]), set(), params)

    def test_the_filter_menus_carry_none_either(self):
        for params in PUBLIC_PARAMS:
            response = self.client.get(f"/api/properties/filters/?source=all&{params}")
            self._assert_nothing_private(response, params)
            self.assertEqual(
                sorted(response.data["filter_options"]), ["categories", "cities", "districts", "purposes", "types"], params,
            )
        self._assert_nothing_private(self.client.get("/api/property-requests/options/"), "request options")

    def test_the_search_reads_nothing_a_visitor_may_not_see(self):
        for query in ("Advertiser", "Agent", "Owner", "0522222222", "broker-77", "7200123456", "source.example"):
            self.assertEqual(self.client.get("/api/properties/", {"source": "all", "q": query}).data["count"], 0, query)

    def test_the_staffs_own_filters_do_nothing_for_a_visitor(self):
        Property.objects.create(title="ended", external_id="2", is_active=False, image_count=1)
        Property.objects.create(title="hidden", external_id="3", hidden_by_staff=True, image_count=1)
        Property.objects.create(title="repeat", external_id="4", duplicate_of=self.prop, image_count=1)
        for params in ("ended=yes", "active=no", "hidden=1", "repeats=yes", "no_price=yes", "no_photos=yes",
                       "kind=owner", "type=agency", "assigned=none"):
            response = self.client.get(f"/api/properties/?source=all&{params}")
            self.assertEqual([row["id"] for row in response.data["results"]], [self.prop.id], params)

    def test_a_signed_in_visitors_own_lists_are_as_public(self):
        user = User.objects.create_user(username="visitor", password="pw12345678")
        self.client.force_authenticate(user)
        self.client.post("/api/me/favorites/", {"property": self.prop.id})
        response = self.client.get("/api/me/favorites/")
        self._assert_nothing_private(response, "favorites")
        self.assertEqual((PRIVATE_FIELDS | STAFF_LIST_FIELDS) & set(response.data["results"][0]), set())

    def test_a_visitors_request_cannot_set_what_is_the_staffs(self):
        response = self.client.post("/api/property-requests/", {
            "request_type": "شراء", "property_category": "فلل وقصور", "property_type": "فيلا", "city": "الرياض",
            "district": "الملقا", "customer_name": "Visitor", "customer_phone": "0500000001", "min_rooms": 3,
            "customer_note": "note", "staff_notes": "mine", "assigned_to": 1, "is_serious": True, "is_active": False,
            "hidden_by_staff": True, "external_id": "x", "link": "https://evil.example",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("customer_phone", response.data)
        saved = self.prop.matches.get().request
        self.assertEqual((saved.min_rooms, saved.customer_note), (3, "note"))
        self.assertEqual(
            (saved.staff_notes, saved.assigned_to, saved.is_serious, saved.is_active, saved.hidden_by_staff,
             saved.external_id, saved.link),
            ("", None, False, True, False, None, None),
        )

    # What the second wave added to what a visitor can fetch.

    def test_the_photo_count_is_of_the_photos_shown_and_says_nothing_of_the_hidden_ones(self):
        for status in ("", "ad", "failed"):
            self.prop.images.create(image=f"properties/images/{status or 'new'}.jpg", clean_status=status)
        response = self.client.get("/api/properties/?source=all")
        self._assert_nothing_private(response, "photo count")
        row = response.data["results"][0]
        self.assertEqual(row["photo_count"], 1)
        self.assertEqual((PRIVATE_FIELDS | STAFF_LIST_FIELDS) & set(row), set())

    def test_an_ended_listing_tells_only_where_and_what_it_was(self):
        Property.objects.filter(pk=self.prop.pk).update(is_active=False)
        response = self.client.get(f"/api/properties/{self.prop.id}/")
        self.assertEqual(response.status_code, 410)
        self.assertEqual(sorted(response.data), ["city", "detail", "district", "ended", "property_type", "purpose"])
        for secret in (*self.secrets, "secretville", "1,500,000", "7200123456"):
            self.assertNotIn(secret, response.content.decode(), secret)

    def test_a_listing_the_staff_deleted_tells_nothing_at_all(self):
        self.prop.hidden_by_staff = True
        self.prop.save()
        response = self.client.get(f"/api/properties/{self.prop.id}/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(list(response.data), ["detail"])

    def test_the_answer_to_a_new_request_carries_its_number_and_nothing_of_the_staffs(self):
        response = self.client.post("/api/property-requests/", {
            "request_type": "شراء", "property_category": "فلل وقصور", "property_type": "فيلا", "city": "الرياض",
            "district": "الملقا", "customer_name": "Visitor", "customer_phone": "0500000001",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        saved = self.prop.matches.get().request
        self.assertEqual(response.data["id"], saved.id)
        body = response.content.decode()
        for secret in (*self.secrets, "0500000001", "500000001"):
            self.assertNotIn(secret, body, secret)
        staff_only = {
            "staff_notes", "assigned_to", "customer", "external_id", "link", "is_serious", "hidden_by_staff",
            "source_ended_at", "unmatchable_reason", "visible_matches", "matches",
        }
        self.assertEqual(staff_only & set(response.data), set())

    def test_the_staffs_list_keeps_them(self):
        self.client.force_authenticate(User.objects.create_user(username="s9", password="pw12345678", is_staff=True))
        row = self.client.get("/api/employee/properties/?kind=broker").data["results"][0]
        self.assertEqual((row["listing_kind"], row["commission_share"]), ("broker", 50))
