from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext, override_settings
from rest_framework.test import APITestCase

from listings import matcher
from listings.management.commands.check_listings import ENDED, LIVE, STOP, UNKNOWN, Command
from listings.models import (
    Customer, Property, PropertyImage, PropertyMatch, PropertyRequest, PropertyVideo, SyncState, parse_price_value,
)


def make_property(external_id=None, **overrides):
    fields = dict(
        title="عقار", city="الرياض", purpose="للبيع", property_type="شقة",
        district="الملقا", price_display="400,000", external_id=external_id,
    )
    fields.update(overrides)
    return Property.objects.create(**fields)


def make_request(external_id=None, phone="0500000041", **overrides):
    customer, _ = Customer.objects.get_or_create(phone=f"+966{phone[1:]}", defaults={"name": "Buyer"})
    fields = dict(
        customer=customer, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
        request_type="شراء", city="الرياض", district="الملقا", external_id=external_id,
    )
    fields.update(overrides)
    return PropertyRequest.objects.create(**fields)


class StaffTestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.staff = User.objects.create_user(username="s20", password="pw12345678", is_staff=True)
        self.client.force_authenticate(self.staff)


class PropertyEditTests(StaffTestCase):
    def test_employee_can_edit_and_edits_requeue_matching(self):
        prop = make_property()
        matcher.run_pending_matches()
        resp = self.client.patch(f"/api/employee/properties/{prop.id}/", {
            "title": "عنوان جديد", "price_display": "500,000", "manager": self.staff.id,
        }, format="json")
        self.assertEqual(resp.status_code, 200)
        prop.refresh_from_db()
        self.assertEqual((prop.title, prop.price_value, prop.manager), ("عنوان جديد", 500000, self.staff))
        self.assertIsNone(prop.matched_at)

    def test_only_staff_can_be_assigned(self):
        prop = make_property()
        plain = User.objects.create_user(username="plain5", password="pw12345678")
        resp = self.client.patch(f"/api/employee/properties/{prop.id}/", {"manager": plain.id}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_deleting_own_listing_hides_it_like_a_synced_one(self):
        prop = make_property()
        self.assertEqual(self.client.delete(f"/api/employee/properties/{prop.id}/").status_code, 204)
        prop.refresh_from_db()
        self.assertTrue(prop.hidden_by_staff)
        self.assertFalse(prop.is_active)
        self.assertEqual(self.client.get(f"/api/properties/{prop.id}/").status_code, 404)

    def test_deleting_a_synced_listing_hides_it_and_sync_cannot_bring_it_back(self):
        prop = make_property("123")
        self.assertEqual(self.client.delete(f"/api/employee/properties/{prop.id}/").status_code, 204)
        prop.refresh_from_db()
        self.assertTrue(prop.hidden_by_staff)
        self.assertFalse(prop.is_active)

        # What the sync commands do when the listing shows up again.
        Property.objects.update_or_create(external_id="123", defaults={"is_active": True, "price_display": "1"})
        prop.refresh_from_db()
        self.assertFalse(prop.is_active)

        self.assertEqual(self.client.get(f"/api/properties/{prop.id}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/employee/properties/{prop.id}/").status_code, 404)
        self.assertEqual(self.client.get("/api/employee/properties/?type=customer").data["count"], 0)

    def test_visitors_and_non_staff_cannot_edit(self):
        prop = make_property()
        url = f"/api/employee/properties/{prop.id}/"
        self.client.force_authenticate(User.objects.create_user(username="plain6", password="pw12345678"))
        self.assertEqual(self.client.patch(url, {"title": "x"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.delete(url).status_code, 401)
        self.assertTrue(Property.objects.filter(pk=prop.pk).exists())


class RequestEditTests(StaffTestCase):
    def test_edit_and_assign(self):
        request_obj = make_request()
        resp = self.client.patch(f"/api/employee/requests/{request_obj.id}/", {
            "district": "النرجس", "max_price": "900000", "assigned_to": self.staff.id,
        }, format="json")
        self.assertEqual(resp.status_code, 200)
        data = self.client.get(f"/api/employee/requests/{request_obj.id}/").data
        self.assertEqual(data["district"], "النرجس")
        self.assertEqual(data["assigned_to_name"], "s20")

    def test_deleting_a_synced_request_hides_its_matches(self):
        request_obj = make_request("r" * 24)
        prop = make_property("1")
        self.assertTrue(PropertyMatch.objects.filter(request=request_obj, property=prop).exists())
        self.assertEqual(self.client.delete(f"/api/employee/requests/{request_obj.id}/").status_code, 204)
        self.assertEqual(self.client.get("/api/employee/requests/").data["count"], 0)
        self.assertEqual(self.client.get("/api/employee/matches/").data["count"], 0)


class CustomerEditTests(StaffTestCase):
    def test_employee_can_add_a_number_the_source_hid(self):
        customer = Customer.objects.create(name="A", phone=None, external_id="client-1")
        resp = self.client.patch(f"/api/employee/customers/{customer.id}/", {"phone": "0512345678"}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["phone"], "+966512345678")

    def test_invalid_or_taken_numbers_are_refused(self):
        Customer.objects.create(name="A", phone="0512345678")
        other = Customer.objects.create(name="B", phone=None, external_id="client-2")
        url = f"/api/employee/customers/{other.id}/"
        self.assertEqual(self.client.patch(url, {"phone": "123"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"phone": "+966 51 234 5678"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(url, {"phone": ""}, format="json").status_code, 200)


class SearchAndAssignmentTests(StaffTestCase):
    def test_request_search_by_customer_and_district(self):
        make_request(phone="0500000042", district="الملقا")
        make_request(phone="0500000043", district="النرجس")
        self.assertEqual(self.client.get("/api/employee/requests/?q=النرجس").data["count"], 1)
        self.assertEqual(self.client.get("/api/employee/requests/?q=500000042").data["count"], 1)

    def test_mine_and_unassigned_filters(self):
        make_request(phone="0500000044", assigned_to=self.staff)
        make_request(phone="0500000045")
        self.assertEqual(self.client.get("/api/employee/requests/?assigned=me").data["count"], 1)
        self.assertEqual(self.client.get("/api/employee/requests/?assigned=none").data["count"], 1)
        self.assertEqual(self.client.get("/api/employee/requests/").data["count"], 2)

    def test_property_customer_and_inquiry_search(self):
        prop = make_property("555", advertiser_name="مكتب النخبة")
        make_property("556", title="آخر")
        self.assertEqual(self.client.get("/api/employee/properties/?type=customer&q=النخبة").data["count"], 1)
        Customer.objects.create(name="سالم", phone="0512345678")
        self.assertEqual(self.client.get("/api/employee/customers/?q=سالم").data["count"], 1)
        self.assertEqual(self.client.get("/api/employee/customers/?q=512345678").data["count"], 1)
        self.assertEqual(self.client.get("/api/employee/inquiries/?q=شيء").data["count"], 0)
        self.assertIsNotNone(prop.pk)

    def test_staff_list_only_has_staff(self):
        User.objects.create_user(username="plain7", password="pw12345678")
        names = [row["name"] for row in self.client.get("/api/employee/staff/").data]
        self.assertEqual(names, ["s20"])


class PublicFilterTests(APITestCase):
    def setUp(self):
        cache.clear()
        make_property("1", district="الملقا", property_type="شقة", image_count=1)
        make_property("2", district="النرجس", property_type="فيلا", image_count=1)
        make_property("3", district="العليا", property_type="دور", is_active=False, image_count=1)

    def _count(self, query):
        return self.client.get(f"/api/properties/?source=customers&{query}").data["count"]

    def test_district_and_type_filters(self):
        self.assertEqual(self._count("district=النرجس"), 1)
        self.assertEqual(self._count("property_type=شقة"), 1)
        self.assertEqual(self._count("district=النرجس&property_type=شقة"), 0)

    def test_options_list_only_what_visitors_can_find(self):
        data = self.client.get("/api/properties/filters/?source=customers").data
        self.assertEqual(data["districts"], sorted(["الملقا", "النرجس"]))
        self.assertEqual(data["property_types"], sorted(["شقة", "فيلا"]))

    def test_options_have_no_duplicates(self):
        make_property("4", district="الملقا", property_type="شقة", image_count=1)
        cache.clear()
        data = self.client.get("/api/properties/filters/?source=customers").data
        self.assertEqual(data["districts"].count("الملقا"), 1)
        self.assertEqual(data["property_types"].count("شقة"), 1)

    def test_options_respect_source(self):
        self.assertEqual(self.client.get("/api/properties/filters/?source=agency").data["districts"], [])


class ListPerformanceTests(APITestCase):
    def test_public_list_query_count_stays_flat(self):
        for i in range(3):
            make_property(str(i)).images.create(image="a.jpg")
        with CaptureQueriesContext(connection) as few:
            self.client.get("/api/properties/?source=customers")
        for i in range(3, 11):
            make_property(str(i)).images.create(image="a.jpg")
        with CaptureQueriesContext(connection) as many:
            resp = self.client.get("/api/properties/?source=customers")
        self.assertEqual(len(few), len(many))
        self.assertTrue(resp.data["results"][0]["main_image"])

    def test_listings_with_photos_come_first(self):
        without = make_property("1", property_type="أرض سكنية")
        with_photo = make_property("2")
        PropertyImage.objects.create(property=with_photo, image="a.jpg")
        ids = [row["id"] for row in self.client.get("/api/properties/?source=customers").data["results"]]
        self.assertEqual(ids, [with_photo.id, without.id])

    def test_a_listing_without_photos_is_not_on_the_site_unless_it_is_land(self):
        make_property("1", property_type="شقة", district="الملقا")
        land = make_property("2", property_type="أرض", district="النرجس")
        cache.clear()
        ids = [row["id"] for row in self.client.get("/api/properties/?source=customers").data["results"]]
        self.assertEqual(ids, [land.id])
        self.assertEqual(self.client.get("/api/properties/filters/?source=customers").data["districts"], ["النرجس"])

    def test_a_listing_with_only_a_video_is_on_the_site(self):
        filmed = make_property("1", property_type="شقة", district="الملقا")
        PropertyVideo.objects.create(property=filmed, video="a.mp4")
        PropertyVideo.objects.create(property=filmed, video="b.mp4")
        with_photo = make_property("2", property_type="شقة", district="الملقا")
        PropertyImage.objects.create(property=with_photo, image="a.jpg")
        cache.clear()
        rows = self.client.get("/api/properties/?source=customers").data["results"]
        self.assertEqual([(row["id"], row["has_video"]) for row in rows], [(with_photo.id, False), (filmed.id, True)])
        options = self.client.get("/api/properties/filters/?source=customers").data
        self.assertEqual(options["districts"], ["الملقا"])
        self.assertEqual(options["filter_options"]["districts"][0]["count"], 2)


    def test_image_count_follows_adds_and_deletes(self):
        prop = make_property("1")
        image = PropertyImage.objects.create(property=prop, image="a.jpg")
        prop.refresh_from_db()
        self.assertEqual(prop.image_count, 1)
        image.delete()
        prop.refresh_from_db()
        self.assertEqual(prop.image_count, 0)

    def test_price_value_follows_partial_saves(self):
        prop = make_property("1", price_display="100,000")
        self.assertEqual(prop.price_value, 100000)
        prop.price_display = "200,000"
        prop.save(update_fields=["price_display"])
        prop.refresh_from_db()
        self.assertEqual(prop.price_value, 200000)

    def test_parse_price_value(self):
        self.assertEqual(parse_price_value("1,300,000"), 1300000)
        self.assertEqual(parse_price_value("٥٠٠"), 500)
        for empty in ("0", "", None, "سعر السوق", "12.5"):
            self.assertIsNone(parse_price_value(empty))

    def test_one_pass_builds_the_index_once_for_all_rows(self):
        for i in range(30):
            make_property(str(i))
        make_request()
        Property.objects.update(matched_at=None)
        with CaptureQueriesContext(connection) as queries:
            checked, _ = matcher.run_pending_matches()
        self.assertGreaterEqual(checked, 30)
        # The same handful however many rows, including one per newness step.
        self.assertLess(len(queries), 25)


class ClosedRequestTests(APITestCase):
    def setUp(self):
        self.command = Command()

    def _check(self, status, body=None):
        response = mock.Mock(status_code=status)
        response.json.return_value = body or {}
        client = mock.Mock()
        client.get.return_value = response
        return self.command._check_dealapp_request(client, "token", "a" * 24)

    def test_source_answers(self):
        self.assertEqual(self._check(200, {"data": {"status": "CLOSED_OTHER"}}), ENDED)
        self.assertEqual(self._check(200, {"data": {"status": "ACTIVE"}}), LIVE)
        self.assertEqual(self._check(410), ENDED)
        self.assertEqual(self._check(429), STOP)
        self.assertEqual(self._check(403), UNKNOWN)
        self.assertEqual(self._check(200, {"data": {}}), UNKNOWN)

    def test_closed_request_stops_matching_and_hides_matches(self):
        request_obj = make_request("a" * 24)
        make_property("1", image_count=1)
        self.client.force_authenticate(User.objects.create_user(username="s21", password="pw12345678", is_staff=True))
        self.assertEqual(self.client.get("/api/employee/matches/").data["count"], 1)
        PropertyRequest.objects.filter(pk=request_obj.pk).update(is_active=False)
        self.assertEqual(self.client.get("/api/employee/matches/").data["count"], 0)
        make_property("2")
        self.assertEqual(PropertyMatch.objects.filter(request=request_obj).count(), 1)


class FailedSyncAlertTests(APITestCase):
    def test_failed_sync_shows_on_alerts(self):
        self.client.force_authenticate(User.objects.create_user(username="s22", password="pw12345678", is_staff=True))
        self.assertEqual(self.client.get("/api/employee/alerts/").data["failed_syncs"], 0)
        SyncState.objects.create(task="ads", status=SyncState.FAILED, last_message="توكن ديل أب انتهت صلاحيته")
        self.assertEqual(self.client.get("/api/employee/alerts/").data["failed_syncs"], 1)


@override_settings(PUBLIC_MEDIA_ORIGIN="https://example.com")
class ProductionImageUrlTests(APITestCase):
    def test_images_use_the_public_address(self):
        prop = make_property("1")
        prop.images.create(image="properties/images/a.jpg")
        row = self.client.get("/api/properties/?source=customers").data["results"][0]
        self.assertTrue(row["main_image"].startswith("https://example.com/media/"))


class ListFilterTests(APITestCase):
    """The same filters the smart matches list has, on the lists of listings and of requests."""

    def setUp(self):
        cache.clear()
        self.client.force_authenticate(User.objects.create_user("filters", password="pw12345678", is_staff=True))
        make_property("1", district="الملقا", property_type="شقة", purpose="للبيع", price_display="400,000", image_count=1)
        make_property("2", district="النرجس", property_type="فيلا", purpose="للبيع", price_display="2,000,000", image_count=1)
        make_property("3", district="النرجس", property_type="شقة", purpose="للإيجار", price_display="50,000", image_count=1)

    def _titles(self, url):
        return sorted(row["id"] for row in self.client.get(url).data["results"])

    def test_listings_filter_by_several_values_and_by_price(self):
        base = "/api/employee/properties/?type=customer"
        ids = self._titles(base)
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(self._titles(f"{base}&property_type=شقة,فيلا&purpose=للبيع")), 2)
        self.assertEqual(len(self._titles(f"{base}&district=النرجس&min_price=100000")), 1)
        self.assertEqual(len(self._titles(f"{base}&max_price=60000")), 1)

    def test_listing_options_count_the_whole_tab_whatever_is_filtered(self):
        data = self.client.get("/api/employee/properties/?type=customer&property_type=فيلا").data
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["filter_options"]["types"], [{"value": "شقة", "count": 2}, {"value": "فيلا", "count": 1}])
        self.assertEqual(
            data["filter_options"]["districts"], [{"value": "الملقا", "count": 1}, {"value": "النرجس", "count": 2}],
        )
        self.assertEqual([row["value"] for row in data["filter_options"]["purposes"]], ["للبيع", "للإيجار"])

    def test_the_public_list_takes_the_same_filters(self):
        self.client.force_authenticate(None)
        data = self.client.get("/api/properties/?source=all&property_type=شقة,فيلا&purpose=للبيع").data
        self.assertEqual(data["count"], 2)
        options = self.client.get("/api/properties/filters/?source=all").data["filter_options"]
        self.assertEqual(options["types"][0], {"value": "شقة", "count": 2})

    def test_requests_filter_like_the_matches_list(self):
        customer = Customer.objects.create(name="Buyer", phone="0500000041")
        for kind, district in (("شقة", "الملقا"), ("فيلا", "النرجس - الملقا"), ("أرض", "العليا")):
            PropertyRequest.objects.create(
                customer=customer, purpose="للبيع", request_type="شراء", property_type=kind, city="الرياض", district=district,
            )
        ours = PropertyRequest.objects.get(property_type="أرض")
        PropertyRequest.objects.exclude(pk=ours.pk).update(is_agency_request=False)
        own = self.client.get("/api/employee/requests/?own=yes").data
        self.assertEqual([row["id"] for row in own["results"]], [ours.pk])
        self.assertEqual(own["filter_options"]["own_requests"], 1)
        data = self.client.get("/api/employee/requests/?district=الملقا").data
        self.assertEqual(data["count"], 2)
        self.assertEqual(self.client.get("/api/employee/requests/?category=أرض").data["count"], 1)
        self.assertEqual(
            data["filter_options"]["districts"],
            [{"value": "العليا", "count": 1}, {"value": "الملقا", "count": 2}, {"value": "النرجس", "count": 1}],
        )
