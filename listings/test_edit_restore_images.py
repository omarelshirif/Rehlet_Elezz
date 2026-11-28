import io
import shutil
import tempfile
from pathlib import Path

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from PIL import Image
from rest_framework.test import APITestCase

from listings import matcher
from listings.models import Customer, Property, PropertyMatch, PropertyRequest, canonical_property_type


def make_property(external_id=None, **overrides):
    fields = dict(
        title="عقار", city="الرياض", purpose="للبيع", property_type="شقة",
        district="الملقا", price_display="400,000", external_id=external_id,
        image_count=1,  # matches only show for listings with photos
    )
    fields.update(overrides)
    return Property.objects.create(**fields)


def make_request(external_id=None, phone="0500000051", **overrides):
    customer, _ = Customer.objects.get_or_create(phone=f"+966{phone[1:]}", defaults={"name": "Buyer"})
    fields = dict(
        customer=customer, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
        request_type="شراء", city="الرياض", district="الملقا", external_id=external_id,
    )
    fields.update(overrides)
    return PropertyRequest.objects.create(**fields)


def image_file(name="a.jpg"):
    buffer = io.BytesIO()
    Image.new("RGB", (5, 5)).save(buffer, format="JPEG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


class StaffTestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.client.force_authenticate(User.objects.create_user(username="s30", password="pw12345678", is_staff=True))


class StaffEditsSurviveSyncTests(StaffTestCase):
    def _sync(self, **fields):
        # What the sync commands do each time they see this listing.
        Property.objects.update_or_create(external_id="900", defaults=fields)

    def test_corrected_fields_keep_their_value_and_others_still_update(self):
        prop = make_property("900", price_display="100,000", title="من المصدر")
        self.client.patch(f"/api/employee/properties/{prop.id}/", {"title": "عنوان الموظف"}, format="json")

        self._sync(title="من المصدر تاني", price_display="200,000")

        prop.refresh_from_db()
        self.assertEqual(prop.title, "عنوان الموظف")
        self.assertEqual(prop.price_display, "200,000")
        self.assertEqual(prop.price_value, 200000)

    def test_corrected_price_keeps_its_number_too(self):
        prop = make_property("900", price_display="100,000")
        self.client.patch(f"/api/employee/properties/{prop.id}/", {"price_display": "150,000"}, format="json")
        self._sync(price_display="999,000")
        prop.refresh_from_db()
        self.assertEqual((prop.price_display, prop.price_value), ("150,000", 150000))

    def test_unchanged_fields_and_assignment_do_not_lock_anything(self):
        prop = make_property("900", title="نفس العنوان")
        staff = User.objects.get(username="s30")
        self.client.patch(f"/api/employee/properties/{prop.id}/", {"title": "نفس العنوان", "manager": staff.id}, format="json")
        prop.refresh_from_db()
        self.assertEqual(prop.staff_edited_fields, [])

    def test_the_agency_own_listings_are_not_tracked(self):
        prop = make_property()
        self.client.patch(f"/api/employee/properties/{prop.id}/", {"title": "جديد"}, format="json")
        prop.refresh_from_db()
        self.assertEqual(prop.staff_edited_fields, [])


class RestoreTests(StaffTestCase):
    def test_hidden_listing_can_be_found_and_restored(self):
        prop = make_property("901")
        self.client.delete(f"/api/employee/properties/{prop.id}/")
        hidden = self.client.get("/api/employee/properties/?type=customer&hidden=1").data
        self.assertEqual([row["id"] for row in hidden["results"]], [prop.id])

        self.assertEqual(self.client.post(f"/api/employee/properties/{prop.id}/restore/").status_code, 204)
        prop.refresh_from_db()
        self.assertFalse(prop.hidden_by_staff)
        self.assertTrue(prop.is_active)
        self.assertEqual(self.client.get(f"/api/properties/{prop.id}/").status_code, 200)
        self.assertEqual(self.client.get("/api/employee/properties/?type=customer&hidden=1").data["count"], 0)

    def test_restored_listing_matches_again(self):
        request_obj = make_request()
        prop = make_property("902")
        self.client.delete(f"/api/employee/properties/{prop.id}/")
        matcher.run_pending_matches()
        self.assertEqual(self.client.get(f"/api/employee/requests/{request_obj.id}/matches/").data["matches"], [])
        self.client.post(f"/api/employee/properties/{prop.id}/restore/")
        matcher.run_pending_matches()
        self.assertEqual(len(self.client.get(f"/api/employee/requests/{request_obj.id}/matches/").data["matches"]), 1)

    def test_hidden_request_can_be_restored(self):
        request_obj = make_request("r" * 24)
        self.client.delete(f"/api/employee/requests/{request_obj.id}/")
        self.assertEqual(self.client.get("/api/employee/requests/?hidden=1").data["count"], 1)
        self.assertEqual(self.client.post(f"/api/employee/requests/{request_obj.id}/restore/").status_code, 204)
        self.assertEqual(self.client.get("/api/employee/requests/").data["count"], 1)

    def test_only_hidden_rows_can_be_restored_and_only_by_staff(self):
        prop = make_property("903")
        self.assertEqual(self.client.post(f"/api/employee/properties/{prop.id}/restore/").status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(f"/api/employee/properties/{prop.id}/restore/").status_code, 401)


class PropertyImagesTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)

    def _add(self, prop, files):
        return self.client.post(f"/api/employee/properties/{prop.id}/images/", {"images": files}, format="multipart")

    def test_add_and_delete_keeps_count_and_removes_the_file(self):
        prop = make_property("904", image_count=0)
        resp = self._add(prop, [image_file("one.jpg"), image_file("two.jpg")])
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(len(resp.data), 2)
        prop.refresh_from_db()
        self.assertEqual(prop.image_count, 2)

        image = prop.images.order_by("id").first()
        path = Path(image.image.path)
        self.assertTrue(path.exists())
        deleted = self.client.delete(f"/api/employee/properties/{prop.id}/images/{image.id}/")
        self.assertEqual(deleted.status_code, 204)
        self.assertFalse(path.exists())
        prop.refresh_from_db()
        self.assertEqual(prop.image_count, 1)

    def test_synced_listing_stops_redownloading_photos_once_edited(self):
        prop = make_property("905")
        self._add(prop, [image_file()])
        prop.refresh_from_db()
        self.assertIn("images", prop.staff_edited_fields)

    def test_limit_counts_photos_already_there(self):
        prop = make_property("906")
        self.assertEqual(self._add(prop, [image_file(f"{i}.jpg") for i in range(20)]).status_code, 201)
        resp = self._add(prop, [image_file("extra.jpg")])
        self.assertEqual(resp.status_code, 400)
        self.assertIn("20", resp.data["images"][0])

    def test_image_of_another_property_cannot_be_deleted_through_this_one(self):
        first, second = make_property("907"), make_property("908")
        self._add(first, [image_file()])
        image = first.images.first()
        self.assertEqual(self.client.delete(f"/api/employee/properties/{second.id}/images/{image.id}/").status_code, 404)
        self.assertEqual(first.images.count(), 1)

    def test_deleting_a_listing_keeps_its_files_for_when_it_is_restored(self):
        prop = make_property()
        self._add(prop, [image_file()])
        path = Path(prop.images.first().image.path)
        self.client.delete(f"/api/employee/properties/{prop.id}/")
        self.assertTrue(path.exists())
        self.assertEqual(self.client.post(f"/api/employee/properties/{prop.id}/restore/").status_code, 204)
        self.assertEqual(len(self.client.get(f"/api/employee/properties/{prop.id}/").data["images"]), 1)


class MatchListSortTests(StaffTestCase):
    def test_latest_match_date_follows_visibility(self):
        request_obj = make_request(max_price=500000)
        good = make_property("1", price_display="400,000")
        request_obj.refresh_from_db()
        self.assertIsNotNone(request_obj.latest_match_at)

        # The only match becomes far over budget, so the request leaves the list.
        good.price_display = "9,000,000"
        good.save(update_fields=["price_display"])
        matcher.run_pending_matches()
        request_obj.refresh_from_db()
        self.assertIsNone(request_obj.latest_match_at)
        self.assertEqual(self.client.get("/api/employee/matches/").data["count"], 0)

    def test_ended_listing_removes_the_request_from_the_list(self):
        request_obj = make_request()
        prop = make_property("2")
        Property.objects.filter(pk=prop.pk).update(is_active=False, matched_at=None)
        matcher.run_pending_matches()
        request_obj.refresh_from_db()
        self.assertIsNone(request_obj.latest_match_at)

    def test_marking_a_weak_match_keeps_it_listed(self):
        request_obj = make_request(max_price=100000)
        prop = make_property("3", price_display="9,000,000")
        match = PropertyMatch.objects.get(request=request_obj, property=prop)
        self.assertEqual(self.client.get("/api/employee/matches/").data["count"], 0)
        self.client.patch(f"/api/employee/matches/{match.id}/", {"is_handled": True}, format="json")
        self.assertEqual(self.client.get("/api/employee/matches/").data["count"], 1)

    def test_query_count_does_not_grow_with_matches(self):
        make_request()
        for i in range(3):
            make_property(str(10 + i))
        with CaptureQueriesContext(connection) as few:
            self.client.get("/api/employee/matches/")
        for i in range(15):
            make_property(str(20 + i))
        with CaptureQueriesContext(connection) as many:
            resp = self.client.get("/api/employee/matches/")
        self.assertEqual(len(few), len(many))
        self.assertEqual(resp.data["matches"][0]["total_matches"], 18)


class TypeSpellingTests(StaffTestCase):
    def test_spellings_are_unified_when_saved(self):
        self.assertEqual(make_property("1", property_type="ستوديو").property_type, "استوديو")
        self.assertEqual(make_property("2", property_type="ارض سكنية").property_type, "أرض سكنية")
        self.assertEqual(canonical_property_type("شقة"), "شقة")
        self.assertEqual(canonical_property_type(None), "")

    def test_studio_requests_match_either_spelling(self):
        self.assertTrue(matcher.types_match("ستوديو", "استوديو"))
        self.assertTrue(matcher.types_match("ارض", "أرض سكنية"))
