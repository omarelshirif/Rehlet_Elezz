"""Tests for the models, API and settings items of the platform review of 2026-11-28
(docs/platform-review-2026-11-28.md); each class names the items it covers."""
import logging
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import OperationalError, connection
from django.db.models import ProtectedError
from django.test import SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone, translation
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, APITestCase, force_authenticate
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from Rehlet_Elezz.settings import SharedRotatingFileHandler, _with_local_twins
from listings.api import urls as api_urls
from listings.api.search import spelling_pattern
from listings.customers import claim_phone, merge_customers
from listings.models import Customer, Favorite, Inquiry, Property, PropertyMatch, PropertyRequest, PropertyVideo
from listings.phones import normalize_phone

ARABIC = "[؀-ۿ]"
SEND = "listings.api.views.send_now"


def make_property(external_id=None, **overrides):
    fields = dict(
        title="شقة للبيع", city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا",
        price_display="400,000", external_id=external_id, image_count=1,
    )
    fields.update(overrides)
    return Property.objects.create(**fields)


def make_request(external_id=None, phone="0500000041", name="مشتري", **overrides):
    customer = overrides.pop("customer", None)
    if customer is None:
        customer, _ = Customer.objects.get_or_create(phone=f"+966{phone[1:]}", defaults={"name": name})
    fields = dict(
        customer=customer, purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
        request_type="شراء", city="الرياض", district="الملقا", external_id=external_id,
    )
    fields.update(overrides)
    return PropertyRequest.objects.create(**fields)


class StaffCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.staff = User.objects.create_user(username="staff", password="pw12345678", is_staff=True, first_name="نورة")
        self.client.force_authenticate(self.staff)

    def count(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        return response.data["count"]


class PublicCase(APITestCase):
    def setUp(self):
        cache.clear()

    def titles(self, query):
        response = self.client.get(f"/api/properties/?source=all&{query}")
        self.assertEqual(response.status_code, 200, query)
        return [row["title"] for row in response.data["results"]]


# ---------------------------------------------------------------------------
# Part 1: fixes
# ---------------------------------------------------------------------------

class LocalOriginTests(PublicCase):
    """ع-1: the public forms post from the browser, which opens the site under either local name."""

    def test_allowing_one_local_name_allows_the_other_on_the_same_port(self):
        self.assertEqual(
            _with_local_twins(["http://localhost:3001"]), ["http://localhost:3001", "http://127.0.0.1:3001"],
        )
        self.assertEqual(
            _with_local_twins(["http://127.0.0.1:3001", "https://example.com"]),
            ["http://127.0.0.1:3001", "https://example.com", "http://localhost:3001"],
        )

    def test_a_form_on_either_address_is_answered_and_a_stranger_is_not(self):
        with self.settings(CORS_ALLOWED_ORIGINS=_with_local_twins(["http://localhost:3001"])):
            for origin in ("http://localhost:3001", "http://127.0.0.1:3001"):
                response = self.client.get("/api/property-requests/options/", HTTP_ORIGIN=origin)
                self.assertEqual(response["Access-Control-Allow-Origin"], origin)
            stranger = self.client.get("/api/property-requests/options/", HTTP_ORIGIN="http://127.0.0.1:9999")
            self.assertFalse(stranger.has_header("Access-Control-Allow-Origin"))


class PhoneFormTests(SimpleTestCase):
    """د-3"""

    def test_the_local_zero_after_the_country_code_is_dropped(self):
        for typed in ("+966 050 123 4567", "00966 050 123 4567", "9660501234567", "+966-0501234567"):
            self.assertEqual(normalize_phone(typed), "+966501234567", typed)

    def test_a_landline_gets_the_country_code_not_a_plus_before_its_zero(self):
        self.assertEqual(normalize_phone("0112345678"), "+966112345678")
        self.assertEqual(normalize_phone("011 234 5678"), "+966112345678")

    def test_another_countrys_local_number_is_not_guessed_at(self):
        for typed in ("01001234567", "0123", "051234567"):
            self.assertIsNone(normalize_phone(typed), typed)


class RegionTests(StaffCase):
    """د-1"""

    def _add(self, city):
        response = self.client.post("/api/employee/requests/", {
            "customer_name": "عميل", "customer_phone": "0512345678", "purpose": "بيع",
            "property_type": "شقة", "city": city, "district": "الملقا",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        return response.data["region"]

    def test_the_region_follows_the_city_and_is_empty_when_unknown(self):
        self.assertEqual(PropertyRequest._meta.get_field("region").default, "")
        self.assertEqual(self._add("الرياض"), "منطقة الرياض")
        self.assertEqual(self._add("مدينة لا نعرف منطقتها"), "")


class HiddenNotDeletedTests(StaffCase):
    """د-2 (and طم-3)"""

    def test_a_request_added_by_hand_is_hidden_with_its_history_and_comes_back(self):
        request_obj = make_request()
        make_property("1")
        match = PropertyMatch.objects.get(request=request_obj)
        self.client.patch(f"/api/employee/matches/{match.id}/", {"is_sent_to_customer": True}, format="json")

        self.assertEqual(self.client.delete(f"/api/employee/requests/{request_obj.id}/").status_code, 204)
        request_obj.refresh_from_db()
        self.assertTrue(request_obj.hidden_by_staff)
        self.assertEqual(self.count("/api/employee/requests/"), 0)
        self.assertEqual(self.count("/api/employee/requests/?hidden=1"), 1)
        self.assertTrue(PropertyMatch.objects.get(pk=match.pk).is_sent_to_customer)

        self.assertEqual(self.client.post(f"/api/employee/requests/{request_obj.id}/restore/").status_code, 204)
        row = self.client.get("/api/employee/requests/").data["results"][0]
        self.assertEqual((row["id"], row["sent_matches"]), (request_obj.id, 1))

    def test_a_listing_added_by_hand_keeps_its_inquiries_when_deleted(self):
        prop = make_property()
        customer = Customer.objects.create(name="زائر", phone="0500000009")
        Inquiry.objects.create(customer=customer, property=prop, message="سؤال")
        self.assertEqual(self.client.delete(f"/api/employee/properties/{prop.id}/").status_code, 204)
        self.assertEqual(Inquiry.objects.count(), 1)
        self.assertEqual(self.count("/api/employee/properties/?type=customer&hidden=1"), 1)

    def test_a_customer_with_requests_cannot_be_deleted_from_under_them(self):
        request_obj = make_request()
        with self.assertRaises(ProtectedError):
            request_obj.customer.delete()


class RequestMatchesQueriesTests(StaffCase):
    """د-4"""

    def _staff_reads(self, request_obj):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(f"/api/employee/requests/{request_obj.id}/matches/")
        self.assertEqual(response.data["matches"][0]["request"]["assigned_to_name"], "نورة")
        return sum('"auth_user"' in query["sql"] for query in queries.captured_queries)

    def test_the_employee_in_charge_is_not_read_again_for_every_match(self):
        request_obj = make_request(assigned_to=self.staff)
        make_property("1")
        with_one = self._staff_reads(request_obj)
        for number in range(2, 6):
            make_property(str(number))
        self.assertEqual(self._staff_reads(request_obj), with_one)


class IndexTests(TestCase):
    """د-7: each index added is one the planner picks for the query it was added for."""

    def _plan(self, queryset):
        sql, params = queryset.query.sql_with_params()
        with connection.cursor() as cursor:
            cursor.execute(f"EXPLAIN QUERY PLAN {sql}", params)
            return " ".join(str(row[-1]) for row in cursor.fetchall())

    def test_whether_anything_was_sent_reads_only_the_sent_matches(self):
        sent = PropertyMatch.objects.filter(request_id=1, is_sent_to_customer=True)
        self.assertIn("match_sent_to_customer", self._plan(sent))

    def test_new_listings_of_a_kind_are_found_by_kind_and_date(self):
        new = Property.objects.filter(
            is_active=True, listing_kind=Property.AD, created_at__gte=timezone.now() - timedelta(days=1),
        )
        self.assertIn("property_kind_created", self._plan(new))


class LoggingTests(SimpleTestCase):
    """د-9"""

    def test_lines_carry_time_and_level_and_the_console_is_kept(self):
        formatter = settings.LOGGING["formatters"]["timed"]["format"]
        self.assertIn("%(asctime)s", formatter)
        self.assertIn("%(levelname)s", formatter)
        self.assertIn("console", settings.LOGGING["root"]["handlers"])
        self.assertEqual(settings.LOG_DIR, Path(settings.BASE_DIR) / "logs")
        self.assertIn("logs/", (Path(settings.BASE_DIR) / ".gitignore").read_text(encoding="utf-8").split())

    def test_tests_do_not_write_into_the_platforms_log(self):
        self.assertNotIn("file", settings.LOGGING["handlers"])

    def _handler(self, folder):
        handler = SharedRotatingFileHandler(
            str(Path(folder) / "platform.log"), maxBytes=300, backupCount=2, encoding="utf-8", delay=True,
        )
        handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        self.addCleanup(handler.close)
        return handler

    def _write(self, handler, text, lines=20):
        for _ in range(lines):
            handler.emit(logging.LogRecord("x", logging.WARNING, __file__, 1, text, None, None))

    def test_the_file_turns_over_at_its_size(self):
        with tempfile.TemporaryDirectory() as folder:
            handler = self._handler(folder)
            self._write(handler, "سطر من السجل")
            handler.close()
            self.assertTrue((Path(folder) / "platform.log.1").exists())
            self.assertFalse((Path(folder) / "platform.log.3").exists())

    def test_a_file_held_by_another_process_keeps_taking_lines_and_keeps_the_older_files(self):
        with tempfile.TemporaryDirectory() as folder:
            handler = self._handler(folder)
            self._write(handler, "قبل")
            older = (Path(folder) / "platform.log.1").read_text(encoding="utf-8")
            with mock.patch("Rehlet_Elezz.settings.os.replace", side_effect=PermissionError):
                self._write(handler, "أثناء")
            handler.close()
            self.assertEqual((Path(folder) / "platform.log.1").read_text(encoding="utf-8"), older)
            self.assertEqual((Path(folder) / "platform.log").read_text(encoding="utf-8").count("أثناء"), 20)


class MediaTests(APITestCase):
    """د-10"""

    def test_photos_are_served_with_debug_off_and_nothing_outside_their_folder_is(self):
        with tempfile.TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder, DEBUG=False):
            (Path(folder) / "properties").mkdir()
            (Path(folder) / "properties" / "photo.jpg").write_bytes(b"a photo")
            response = self.client.get("/media/properties/photo.jpg")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b"".join(response.streaming_content), b"a photo")
            response.close()
            self.assertEqual(self.client.get("/media/properties/missing.jpg").status_code, 404)
            with self.assertLogs("django.security.SuspiciousFileOperation", level="ERROR"):
                self.assertEqual(self.client.get("/media/../manage.py").status_code, 400)
            self.assertEqual(self.client.get("/media/properties/").status_code, 404)


class ErrorAndLanguageTests(PublicCase):
    """د-11 (and ط-4)"""

    def _options_failing_with(self, error):
        with mock.patch("listings.api.views.request_form_options", side_effect=error):
            with self.assertLogs("listings.api.errors", level="ERROR") as logged:
                response = self.client.get("/api/property-requests/options/")
        self.assertEqual(response["Content-Type"], "application/json")
        return response, "\n".join(logged.output)

    def test_an_unexpected_error_is_a_sentence_in_json_and_is_logged(self):
        response, logged = self._options_failing_with(RuntimeError("boom"))
        self.assertEqual(response.status_code, 500)
        self.assertRegex(response.data["detail"], ARABIC)
        self.assertNotIn("boom", response.data["detail"])
        self.assertIn("RuntimeError: boom", logged)
        self.assertIn("PropertyRequestOptionsAPIView", logged)

    def test_a_locked_database_says_try_again(self):
        response, _ = self._options_failing_with(OperationalError("database is locked"))
        self.assertEqual(response.status_code, 503)
        self.assertRegex(response.data["detail"], ARABIC)

    def test_ready_made_messages_are_arabic_for_the_api_only(self):
        response = self.client.post("/api/property-requests/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        for field in ("city", "district", "customer_phone"):
            self.assertRegex(response.data[field][0], ARABIC, field)
        self.assertRegex(self.client.get("/api/properties/999999/").data["detail"], ARABIC)
        self.assertRegex(self.client.get("/api/employee/dashboard/").data["detail"], ARABIC)
        # The language is put back after each request, and the admin keeps the project's own.
        self.assertEqual(translation.get_language(), settings.LANGUAGE_CODE)
        self.assertIn("Log in", self.client.get("/admin/login/").content.decode())


class DefaultPermissionTests(PublicCase):
    """د-12"""

    class Forgotten(APIView):
        """An endpoint whose author said nothing about who may call it."""

        def get(self, request):
            return Response({"ok": True})

    def _call(self, user=None):
        request = APIRequestFactory().get("/anything/")
        if user:
            force_authenticate(request, user=user)
        return self.Forgotten.as_view()(request).status_code

    def test_an_endpoint_that_names_no_permission_is_for_staff(self):
        self.assertEqual(self._call(), 401)
        self.assertEqual(self._call(User.objects.create_user("visitor", password="pw12345678")), 403)
        self.assertEqual(self._call(User.objects.create_user("employee", password="pw12345678", is_staff=True)), 200)

    def test_every_endpoint_says_who_may_call_it(self):
        for pattern in api_urls.urlpatterns:
            view = pattern.callback.view_class
            self.assertIsNot(view.permission_classes, APIView.permission_classes, view.__name__)

    def test_every_public_endpoint_still_answers_a_visitor(self):
        prop = make_property("1")
        user = User.objects.create_user("someone", password="Strong-Pass-2026!")
        for path in ("properties/", "properties/filters/", f"properties/{prop.id}/", "property-requests/options/"):
            self.assertEqual(self.client.get(f"/api/{path}").status_code, 200, path)
        posts = (
            ("inquiries/", {"property": prop.id, "message": "؟", "customer_name": "زائر", "customer_phone": "0500000001"}, 201),
            ("property-requests/", {
                "request_type": "شراء", "property_category": "شقق وغرف", "property_type": "شقة", "city": "الرياض",
                "district": "الملقا", "customer_name": "زائر", "customer_phone": "0500000001",
            }, 201),
            ("auth/register/", {"username": "new", "email": "new@example.com", "password": "Strong-Pass-2026!"}, 201),
            ("auth/login/", {"username": "someone", "password": "Strong-Pass-2026!"}, 200),
            ("auth/refresh/", {"refresh": str(RefreshToken.for_user(user))}, 200),
            ("auth/logout/", {"refresh": str(RefreshToken.for_user(user))}, 204),
        )
        for path, body, expected in posts:
            self.assertEqual(self.client.post(f"/api/{path}", body, format="json").status_code, expected, path)

    def test_the_account_pages_are_for_whoever_is_signed_in_and_the_staff_pages_are_not(self):
        self.client.force_authenticate(User.objects.create_user("visitor", password="pw12345678"))
        self.assertEqual(self.client.get("/api/me/").status_code, 200)
        self.assertEqual(self.client.get("/api/employee/alerts/").status_code, 403)


class PublicRequestFormTests(PublicCase):
    """د-13 (and ط-7)"""

    def _post(self, **overrides):
        payload = {
            "request_type": "شراء", "property_category": "شقق وغرف", "property_type": "شقة",
            "city": "الرياض", "district": "الملقا", "customer_name": "زائر", "customer_phone": "0512345678",
        }
        payload.update(overrides)
        return self.client.post("/api/property-requests/", payload, format="json")

    def test_the_lowest_price_cannot_be_above_the_highest(self):
        response = self._post(min_price=900000, max_price=500000)
        self.assertEqual(response.status_code, 400)
        self.assertRegex(response.data["min_price"][0], ARABIC)
        self.assertEqual(self._post(min_price=500000, max_price=500000).status_code, 201)
        self.assertEqual(self._post(min_price=-5).status_code, 400)

    def test_the_districts_text_has_a_limit(self):
        self.assertEqual(self._post(district="ح" * 501).status_code, 400)
        self.assertEqual(self._post(district=" - ".join(["الملقا"] * 20)).status_code, 201)

    def test_the_same_request_sent_twice_is_taken_once(self):
        self.assertEqual(self._post(max_price=500000).status_code, 201)
        again = self._post(max_price=500000, customer_phone="+966 51 234 5678", customer_name="اسم آخر")
        self.assertEqual(again.status_code, 409)
        self.assertRegex(again.data["detail"], ARABIC)
        self.assertEqual(PropertyRequest.objects.count(), 1)

    def test_a_different_request_or_a_later_one_is_taken(self):
        self.assertEqual(self._post().status_code, 201)
        self.assertEqual(self._post(district="النرجس").status_code, 201)
        self.assertEqual(self._post(max_price=700000).status_code, 201)
        PropertyRequest.objects.update(created_at=timezone.now() - timedelta(hours=2))
        self.assertEqual(self._post().status_code, 201)
        # One the staff closed doesn't stand in the way of asking again.
        PropertyRequest.objects.update(hidden_by_staff=True, is_active=False, created_at=timezone.now())
        self.assertEqual(self._post().status_code, 201)

    def test_sent_again_after_signing_in_it_goes_under_the_account(self):
        self.assertEqual(self._post().status_code, 201)
        user = User.objects.create_user("someone", password="pw12345678")
        self.client.force_authenticate(user)
        payload = {
            "request_type": "شراء", "property_category": "شقق وغرف", "property_type": "شقة",
            "city": "الرياض", "district": "الملقا", "customer_name": "زائر", "customer_phone": "0512345678",
        }
        self.assertEqual(self.client.post("/api/me/requests/", payload, format="json").status_code, 201)
        self.assertEqual(self.client.post("/api/me/requests/", payload, format="json").status_code, 409)

    def test_what_the_visitor_wants_is_kept_and_what_is_the_staffs_is_not_taken(self):
        response = self._post(
            area="200 - 300", min_price=400000, max_price=600000, min_rooms=3, min_bathrooms=2, min_livings=1,
            customer_note="قريب من مدرسة", staff_notes="من الزائر", assigned_to=1, is_serious=True, region="",
        )
        self.assertEqual(response.status_code, 201)
        saved = PropertyRequest.objects.get()
        self.assertEqual(
            (saved.area, saved.min_rooms, saved.min_bathrooms, saved.min_livings, saved.customer_note),
            ("200 - 300", 3, 2, 1, "قريب من مدرسة"),
        )
        self.assertEqual((saved.staff_notes, saved.assigned_to, saved.is_serious), ("", None, False))
        self.assertEqual(saved.region, "منطقة الرياض")
        self.assertEqual(self._post(district="النرجس", min_rooms=-1).status_code, 400)
        self.assertEqual(self._post(district="النرجس", customer_note="ن" * 2001).status_code, 400)


@override_settings(STORAGES={
    **settings.STORAGES, "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class AdminListTests(TestCase):
    """د-15"""

    def setUp(self):
        self.client.force_login(User.objects.create_superuser("root", "root@example.com", "pw12345678"))

    def _queries(self, name):
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.client.get(f"/admin/listings/{name}/").status_code, 200)
        return len(queries)

    def _more_rows(self, start):
        for number in range(start, start + 4):
            owner = Customer.objects.create(name=f"مالك {number}", phone=f"050000{number:04d}")
            prop = make_property(str(number), owner=owner)
            prop.images.create(image_url="https://example.com/a.jpg")
            make_request(phone=f"051000{number:04d}")

    def test_each_list_reads_the_same_number_of_times_however_many_rows_it_has(self):
        self._more_rows(1)
        before = {name: self._queries(name) for name in ("property", "customer", "propertyrequest", "propertymatch")}
        self._more_rows(10)
        for name, queries in before.items():
            self.assertEqual(self._queries(name), queries, name)

    def test_a_listings_page_opens_without_its_matches_and_takes_the_owner_by_number(self):
        self._more_rows(1)
        page = self.client.get(f"/admin/listings/property/{Property.objects.first().id}/change/")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("matches-TOTAL_FORMS", page.content.decode())
        self.assertIn("vForeignKeyRawIdAdminField", page.content.decode())


class SpellingSearchTests(StaffCase):
    """ق-11"""

    def test_the_pattern_takes_every_spelling_of_a_letter_and_only_where_there_is_one(self):
        self.assertEqual(spelling_pattern("اشبيليه"), "*[اأإآ]شب[ىي]ل[ىي][ةه]*")
        self.assertEqual(spelling_pattern("أ*"), "*[اأإآ][*]*")
        self.assertIsNone(spelling_pattern("شقق"))
        self.assertIsNone(spelling_pattern("Villa"))

    def test_the_public_search_finds_a_district_however_it_is_typed(self):
        make_property("1", title="فيلا", district="إشبيلية")
        make_property("2", title="شقة في حي اشبيلية", district="")
        make_property("3", title="معرض تجاري", district="العليا", description="قريب من إشبيلية")
        self.client.force_authenticate(None)
        found = lambda query: sorted(  # noqa: E731
            row["title"] for row in self.client.get("/api/properties/", {"source": "all", "q": query}).data["results"]
        )
        # A title and a district are read in any spelling; a description as typed.
        self.assertEqual(found("اشبيليه"), ["شقة في حي اشبيلية", "فيلا"])
        self.assertEqual(found("إشبيلية"), ["شقة في حي اشبيلية", "فيلا", "معرض تجاري"])
        # Whole letters still: "أرض" is not found inside "معرض".
        self.assertEqual(found("ارض"), [])

    def test_latin_text_is_found_whatever_its_capitals(self):
        make_property("1", title="Villa Deluxe الياسمين")
        self.client.force_authenticate(None)
        for query in ("villa", "VILLA", "villa deluxe الياسمين"):
            self.assertEqual(self.client.get("/api/properties/", {"source": "all", "q": query}).data["count"], 1, query)

    def test_the_staff_searches_read_names_the_same_way(self):
        request_obj = make_request(name="أحمد العتيبي", district="الإزدهار")
        prop = make_property("1", advertiser_name="مؤسسة الأمانة", district="الازدهار")
        Inquiry.objects.create(customer=request_obj.customer, property=prop, message="سؤال")
        for url in (
            "/api/employee/requests/?q=احمد", "/api/employee/requests/?q=الازدهار",
            "/api/employee/customers/?q=احمد العتيبي", "/api/employee/matches/?q=احمد",
            "/api/employee/properties/?q=الامانه", "/api/employee/inquiries/?q=احمد",
        ):
            self.assertEqual(self.count(url), 1, url)
        self.assertEqual(self.count("/api/employee/requests/?q=خالد"), 0)


class MyMatchesTests(APITestCase):
    """ح-3 (ح-8 is in test_account_features)"""

    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("someone", password="pw12345678")
        self.client.force_authenticate(self.user)
        self.mine = make_request(submitted_by=self.user)

    def test_only_listings_the_site_shows_are_offered_and_a_video_is_known(self):
        make_property("1", title="بصور")
        make_property("2", title="بلا صور", image_count=0)
        filmed = make_property("3", title="بفيديو", image_count=0)
        PropertyVideo.objects.create(property=filmed, video="properties/videos/a.mp4")
        repeat = make_property("4", title="مكرر")
        Property.objects.filter(pk=repeat.pk).update(duplicate_of=Property.objects.get(external_id="1"))

        rows = self.client.get(f"/api/me/requests/{self.mine.id}/matches/").data["results"]
        self.assertEqual(sorted((row["title"], row["has_video"]) for row in rows), [("بصور", False), ("بفيديو", True)])
        self.assertEqual(self.client.get("/api/me/requests/").data["results"][0]["match_count"], 2)
        self.assertNotIn("listing_kind", rows[0])

    def test_a_saved_listing_that_ended_is_listed_as_ended(self):
        prop = make_property("1")
        Favorite.objects.create(user=self.user, property=prop)
        Property.objects.filter(pk=prop.pk).update(is_active=False)
        row = self.client.get("/api/me/favorites/").data["results"][0]
        self.assertEqual((row["id"], row["is_active"]), (prop.id, False))


class DashboardMatchesItsListsTests(StaffCase):
    """ل-2, ل-5, ف-15"""

    def setUp(self):
        super().setUp()
        make_request("a" * 24, phone="0500000001", is_serious=True)
        make_request("b" * 24, phone="0500000002")
        make_request("c" * 24, phone="0500000003", is_active=False, is_serious=True)
        make_request("d" * 24, phone="0500000004", hidden_by_staff=True)
        Customer.objects.create(name="بلا رقم", external_id="e" * 24)
        first = make_property("1")
        make_property("2")
        make_property("3", is_active=False)
        make_property("4", hidden_by_staff=True)
        make_property("5", duplicate_of=first)
        make_property("6", listing_kind=Property.OWNER)
        make_property("7", listing_kind=Property.BROKER)
        make_property("8", is_agency_property=True)
        make_property("9", is_agency_property=True, image_count=0)
        self.stats = self.client.get("/api/employee/dashboard/").data

    def test_requests(self):
        self.assertEqual(self.stats["total_requests_count"], self.count("/api/employee/requests/?active=yes"))
        self.assertEqual(self.stats["serious_requests_count"], self.count("/api/employee/requests/?active=yes&serious=yes"))
        self.assertEqual(self.stats["all_requests_count"], self.count("/api/employee/requests/"))
        self.assertEqual(
            (self.stats["total_requests_count"], self.stats["serious_requests_count"], self.stats["all_requests_count"]),
            (2, 1, 3),
        )
        self.assertEqual(self.count("/api/employee/requests/?active=no"), 1)

    def test_listings(self):
        kinds = self.stats["listings_by_kind"]
        self.assertEqual(kinds, {"ad": 2, "owner": 1, "broker": 1})
        self.assertEqual(kinds["ad"], self.count("/api/employee/properties/?type=customer&active=yes"))
        self.assertEqual(kinds["owner"], self.count("/api/employee/properties/?kind=owner&type=customer&active=yes"))
        self.assertEqual(kinds["broker"], self.count("/api/employee/properties/?kind=broker&type=customer&active=yes"))
        self.assertEqual(self.stats["customer_properties_count"], 4)

    def test_our_own_listings(self):
        self.assertEqual(self.stats["agency_listings_count"], self.count("/api/employee/properties/?type=agency"))
        self.client.force_authenticate(None)
        self.assertEqual(self.stats["agency_properties_count"], self.count("/api/properties/?source=agency"))
        self.assertEqual((self.stats["agency_listings_count"], self.stats["agency_properties_count"]), (2, 1))

    def test_matches_and_customers(self):
        matches = self.client.get("/api/employee/matches/").data
        self.assertEqual(self.stats["smart_matches_count"], matches["total_matches_found"])
        self.assertGreater(self.stats["smart_matches_count"], 0)
        self.assertEqual(self.stats["total_customers_count"], self.count("/api/employee/customers/"))
        self.assertEqual(self.stats["customers_with_phone_count"], self.count("/api/employee/customers/?phone=yes"))
        self.assertEqual((self.stats["total_customers_count"], self.stats["customers_with_phone_count"]), (5, 4))

    def test_the_match_total_is_read_from_the_requests_without_touching_the_matches(self):
        with CaptureQueriesContext(connection) as queries:
            self.client.get("/api/employee/dashboard/")
        self.assertFalse([query["sql"] for query in queries.captured_queries if "listings_propertymatch" in query["sql"]])


class ResendTests(StaffCase):
    """ت-5"""

    def setUp(self):
        super().setUp()
        make_request()
        make_property("1")
        self.match = PropertyMatch.objects.get()
        self.url = f"/api/employee/matches/{self.match.id}/send-whatsapp/"

    def test_a_listing_already_sent_is_not_sent_again_without_being_told_to(self):
        with mock.patch(SEND, return_value=0) as send:
            self.assertEqual(self.client.post(self.url, {}, format="json").status_code, 200)
            refused = self.client.post(self.url, {}, format="json")
            self.assertEqual(send.call_count, 1)
        self.assertEqual(refused.status_code, 409)
        self.assertEqual((refused.data["code"], refused.data["sent_by_name"]), ("already_sent", "نورة"))
        self.assertIn("نورة", refused.data["detail"])
        self.assertIn(timezone.localtime(refused.data["sent_at"]).strftime("%Y-%m-%d"), refused.data["detail"])

    def test_it_goes_again_when_the_employee_confirms(self):
        PropertyMatch.objects.filter(pk=self.match.pk).update(is_sent_to_customer=True)
        with mock.patch(SEND, return_value=0) as send:
            for body in ({"again": False}, {"again": "yes"}):
                self.assertEqual(self.client.post(self.url, body, format="json").status_code, 409)
            send.assert_not_called()
            self.assertEqual(self.client.post(self.url, {"again": True}, format="json").status_code, 200)
            send.assert_called_once()

    def test_a_send_from_before_the_time_was_kept_is_still_refused_in_words(self):
        PropertyMatch.objects.filter(pk=self.match.pk).update(is_sent_to_customer=True)
        refused = self.client.post(self.url, {}, format="json")
        self.assertEqual((refused.status_code, refused.data["sent_at"], refused.data["sent_by_name"]), (409, None, None))
        self.assertRegex(refused.data["detail"], ARABIC)


class CustomerKindTests(StaffCase):
    """س-1"""

    def setUp(self):
        super().setUp()
        self.broker = Customer.objects.create(name="وسيط", phone="0500000001", identity=Customer.BROKER)
        self.owner = Customer.objects.create(name="مالك", phone="0500000002", identity=Customer.OWNER)
        self.seeker = Customer.objects.create(name="باحث", phone="0500000003", identity=Customer.SEEKER)

    def test_the_kind_shown_never_contradicts_who_the_customer_is(self):
        rows = {row["name"]: row["customer_type"] for row in self.client.get("/api/employee/customers/").data["results"]}
        self.assertEqual(rows, {"وسيط": "agent", "مالك": "owner", "باحث": "buyer"})
        file = self.client.get(f"/api/employee/customers/{self.broker.id}/").data
        self.assertEqual((file["customer_type"], file["customer_type_label"], file["identity"]), ("agent", "مكتب / مسوق", "broker"))

    def test_the_filter_and_its_counts_go_by_the_kind_shown(self):
        data = self.client.get("/api/employee/customers/?customer_type=agent").data
        self.assertEqual([row["name"] for row in data["results"]], ["وسيط"])
        self.assertEqual(self.count("/api/employee/customers/?customer_type=buyer"), 1)
        counts = {row["value"]: row["count"] for row in data["filter_options"]["customer_types"]}
        self.assertEqual(counts, {"agent": 1, "owner": 1, "buyer": 1})


class TakenNumberTests(StaffCase):
    """س-2"""

    def setUp(self):
        super().setUp()
        self.holder = Customer.objects.create(name="سعد", phone="0562354842")
        self.other = Customer.objects.create(name="سعد القحطاني", external_id="c" * 24)
        self.request_obj = make_request("r" * 24, customer=self.other)
        self.url = f"/api/employee/customers/{self.other.id}/"

    def test_a_number_that_is_another_customers_says_whose(self):
        response = self.client.patch(self.url, {"phone": "0562354842"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("سعد", response.data["phone"][0])
        self.assertEqual(response.data["other_customer"], {"id": self.holder.id, "name": "سعد"})
        self.other.refresh_from_db()
        self.assertIsNone(self.other.phone)

    def test_asked_to_the_two_become_one_as_when_the_number_is_pulled(self):
        response = self.client.patch(self.url, {"phone": "0562354842", "merge": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.data["id"], response.data["phone"]), (self.holder.id, "+966562354842"))
        self.assertFalse(Customer.objects.filter(pk=self.other.pk).exists())
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.customer, self.holder)
        self.assertEqual(list(self.holder.names.values_list("name", flat=True)), ["سعد القحطاني"])

    def test_two_source_accounts_are_joined_by_a_mark_not_folded(self):
        Customer.objects.filter(pk=self.holder.pk).update(external_id="haraj-77")
        response = self.client.patch(self.url, {"phone": "0562354842", "merge": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (response.data["id"], response.data["phone"], response.data["same_as"]),
            (self.other.id, "+966562354842", self.holder.id),
        )

    def test_a_free_number_and_other_fields_are_saved_as_before(self):
        response = self.client.patch(self.url, {"phone": "0512345678", "name": "سعد ق"}, format="json")
        self.assertEqual((response.status_code, response.data["phone"]), (200, "+966512345678"))
        self.assertEqual(self.client.patch(self.url, {"phone": "abc"}, format="json").status_code, 400)


class SamePersonTests(StaffCase):
    """س-10"""

    def setUp(self):
        super().setUp()
        self.holder = Customer.objects.create(name="سعد", phone="0562354842", external_id="haraj-77")
        self.account = Customer.objects.create(name="سعد ٢", external_id="c" * 24)
        self.request_obj = make_request("r" * 24, customer=self.account)
        make_property("1")
        self.assertIsNone(claim_phone(self.account, "+966562354842", pulled=True))
        self.account.refresh_from_db()

    def test_the_number_is_kept_by_marking_the_two_as_one_person(self):
        self.assertEqual((self.account.phone, self.account.same_as), (None, self.holder))
        self.assertEqual(self.account.reachable_phone, "+966562354842")
        self.assertIsNotNone(self.account.phone_pulled_at)
        self.assertEqual(Customer.objects.count(), 2)

    def test_the_pages_show_the_number_and_the_lists_count_the_customer_as_reachable(self):
        row = self.client.get("/api/employee/requests/?phone=yes").data["results"][0]
        self.assertEqual(row["customer"]["phone"], "+966562354842")
        self.assertEqual(self.count("/api/employee/requests/?phone=no"), 0)
        self.assertEqual(self.count("/api/employee/matches/?phone=yes"), 1)
        self.assertEqual(self.count("/api/employee/customers/?phone=yes"), 2)
        file = self.client.get(f"/api/employee/customers/{self.account.id}/").data
        self.assertEqual(file["phone"], "+966562354842")
        self.assertEqual(file["same_as"], {"id": self.holder.id, "name": "سعد", "phone": "+966562354842"})
        self.assertEqual(self.client.get("/api/employee/alerts/").data["waiting_requests"], 1)

    def test_a_listing_is_sent_to_that_number(self):
        match = PropertyMatch.objects.get(request=self.request_obj)
        with mock.patch(SEND, return_value=0) as send:
            response = self.client.post(f"/api/employee/matches/{match.id}/send-whatsapp/", {}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(send.call_args.args[0], "+966562354842")
        link = self.client.post(
            f"/api/employee/requests/{self.request_obj.id}/whatsapp-message/", {"match_ids": [match.id]}, format="json",
        )
        self.assertIn("phone=966562354842", link.data["href"])
        self.assertIn("phone=966562354842", match.generate_whatsapp_link())

    def test_the_mark_follows_the_holder_when_it_is_folded_into_another(self):
        kept = Customer.objects.create(name="سعد الأصل", phone="0500000099")
        Customer.objects.filter(pk=self.holder.pk).update(phone=None)
        merge_customers(kept, Customer.objects.get(pk=self.holder.pk))
        self.account.refresh_from_db()
        self.assertEqual((self.account.same_as, self.account.reachable_phone), (kept, "+966500000099"))


class WaitingBadgeTests(StaffCase):
    """م-2"""

    def setUp(self):
        super().setUp()
        self.waiting = make_request("a" * 24, phone="0500000001", assigned_to=self.staff)
        self.sent = make_request("b" * 24, phone="0500000002")
        make_request("c" * 24, customer=Customer.objects.create(name="بلا رقم", external_id="x" * 24))
        make_request("d" * 24, phone="0500000004", district="حي بلا عقارات")
        make_request("e" * 24, phone="0500000005")
        make_property("1")
        match = PropertyMatch.objects.get(request=self.sent)
        self.client.patch(f"/api/employee/matches/{match.id}/", {"is_sent_to_customer": True}, format="json")
        Inquiry.objects.create(customer=self.waiting.customer, property=Property.objects.get(), status="new")
        Inquiry.objects.create(customer=self.sent.customer, property=Property.objects.get(), status="contacted")

    def test_the_new_keys_count_work_to_do_and_each_is_a_list_that_can_be_opened(self):
        alerts = self.client.get("/api/employee/alerts/").data
        self.assertEqual(alerts["waiting_requests"], 2)
        self.assertEqual(alerts["waiting_requests"], self.count("/api/employee/matches/?phone=yes&sent=no"))
        self.assertEqual(alerts["my_waiting_requests"], 1)
        self.assertEqual(alerts["my_waiting_requests"], self.count("/api/employee/matches/?phone=yes&sent=no&assigned=me"))
        self.assertEqual((alerts["waiting_owner_requests"], alerts["waiting_broker_requests"]), (0, 0))
        self.assertEqual(alerts["waiting_inquiries"], 1)
        self.assertEqual(alerts["waiting_inquiries"], self.count("/api/employee/inquiries/?status=new"))

    def test_the_old_keys_are_as_they_were(self):
        alerts = self.client.get("/api/employee/alerts/").data
        self.assertEqual((alerts["new_requests"], alerts["new_properties"], alerts["new_inquiries"]), (5, 1, 1))
        for key in ("new_matches", "new_owner_matches", "new_broker_matches", "new_customers", "failed_syncs"):
            self.assertIn(key, alerts)


# ---------------------------------------------------------------------------
# Part 2: what the pages will be wired to
# ---------------------------------------------------------------------------

class FacetCountTests(PublicCase):
    """ق-3"""

    def setUp(self):
        super().setUp()
        make_property("1", title="أ")
        make_property("2", title="ب", price_display="900,000")
        make_property("3", title="ج", property_type="فيلا", purpose="للإيجار")
        make_property("4", title="د", district="النرجس")

    def _options(self, query=""):
        data = self.client.get(f"/api/properties/filters/?source=all&{query}").data
        return {
            name: {row["value"]: row["count"] for row in rows} for name, rows in data["filter_options"].items()
        }, data

    def test_without_a_filter_every_listing_is_counted(self):
        options, data = self._options()
        self.assertEqual(options["types"], {"شقة": 3, "فيلا": 1})
        self.assertEqual(options["districts"], {"الملقا": 3, "النرجس": 1})
        self.assertEqual((data["districts"], data["property_types"]), (["الملقا", "النرجس"], ["شقة", "فيلا"]))

    def test_each_menu_counts_what_the_other_filters_leave(self):
        options, _ = self._options("district=الملقا")
        self.assertEqual(options["types"], {"شقة": 2, "فيلا": 1})
        self.assertEqual(options["purposes"], {"للبيع": 2, "للإيجار": 1})
        # Its own menu keeps every choice, so another district can still be picked.
        self.assertEqual(options["districts"], {"الملقا": 3, "النرجس": 1})

        options, data = self._options("district=الملقا&property_type=فيلا")
        self.assertEqual(options["districts"], {"الملقا": 1})
        self.assertEqual(options["types"], {"شقة": 2, "فيلا": 1})
        self.assertEqual(options["purposes"], {"للإيجار": 1})
        self.assertEqual(data["districts"], ["الملقا"])

    def test_ranges_and_the_search_narrow_every_menu(self):
        options, _ = self._options("min_price=500000")
        self.assertEqual((options["types"], options["districts"]), ({"شقة": 1}, {"الملقا": 1}))
        options, _ = self._options("q=النرجس")
        self.assertEqual(options["districts"], {"النرجس": 1})

    def test_the_counts_are_the_lists_own(self):
        for query in ("district=الملقا", "district=الملقا&purpose=للبيع", "min_price=500000", "property_type=شقة"):
            options, _ = self._options(query)
            for kind, count in options["types"].items():
                separator = "&" if "property_type" not in query else "&unused="
                url = f"/api/properties/?source=all&{query}{separator}" + ("" if "unused" in separator else f"property_type={kind}")
                if "property_type=شقة" in query and kind != "شقة":
                    url = f"/api/properties/?source=all&property_type={kind}"
                self.assertEqual(self.client.get(url).data["count"], count, (query, kind))


class PublicSortTests(PublicCase):
    """ق-4"""

    def setUp(self):
        super().setUp()
        now = timezone.now()
        make_property("1", title="قديم رخيص", price_display="100,000", area=300, listed_at=now - timedelta(days=30), image_count=5)
        make_property("2", title="جديد غالٍ", price_display="900,000", area=100, listed_at=now - timedelta(days=1))
        make_property("3", title="بلا سعر", price_display="", area=None, listed_at=now - timedelta(days=10), image_count=3)

    def test_each_order_and_the_sites_own_when_none_is_asked_for(self):
        self.assertEqual(self.titles(""), ["قديم رخيص", "بلا سعر", "جديد غالٍ"])
        self.assertEqual(self.titles("sort=nonsense"), ["قديم رخيص", "بلا سعر", "جديد غالٍ"])
        self.assertEqual(self.titles("sort=-date"), ["جديد غالٍ", "بلا سعر", "قديم رخيص"])
        self.assertEqual(self.titles("sort=date"), ["قديم رخيص", "بلا سعر", "جديد غالٍ"])
        # A listing without the figure goes last either way.
        self.assertEqual(self.titles("sort=price"), ["قديم رخيص", "جديد غالٍ", "بلا سعر"])
        self.assertEqual(self.titles("sort=-price"), ["جديد غالٍ", "قديم رخيص", "بلا سعر"])
        self.assertEqual(self.titles("sort=area"), ["جديد غالٍ", "قديم رخيص", "بلا سعر"])
        self.assertEqual(self.titles("sort=-area"), ["قديم رخيص", "جديد غالٍ", "بلا سعر"])


class PublicMeasureFilterTests(PublicCase):
    """ق-5"""

    def test_area_rooms_and_bathrooms(self):
        make_property("1", title="صغيرة", area=90, rooms=2, bathrooms=1)
        make_property("2", title="وسط", area=150, rooms=3, bathrooms=2)
        make_property("3", title="كبيرة", area=400, rooms=6, bathrooms=5)
        make_property("4", title="بلا تفاصيل", area=None, rooms=None, bathrooms=None)
        self.assertEqual(sorted(self.titles("min_area=100&max_area=200")), ["وسط"])
        self.assertEqual(sorted(self.titles("max_area=150")), ["صغيرة", "وسط"])
        self.assertEqual(sorted(self.titles("min_rooms=3")), ["كبيرة", "وسط"])
        self.assertEqual(sorted(self.titles("min_bathrooms=2&min_rooms=4")), ["كبيرة"])
        self.assertEqual(len(self.titles("min_rooms=abc")), 4)

    def test_rent_period_is_the_one_the_card_writes(self):
        make_property("1", title="شهري بالمبلغ", purpose="للإيجار", price_display="5,000", rent_period="annual")
        make_property("2", title="سنوي", purpose="للإيجار", price_display="60,000")
        make_property("3", title="يومي", purpose="إيجار", price_display="500", rent_period="daily")
        make_property("4", title="شهري بالنص", purpose="للإيجار", price_display="12,000", rent_period="monthly")
        make_property("5", title="بيع", price_display="5,000")
        for period, expected in (
            ("monthly", ["شهري بالمبلغ", "شهري بالنص"]), ("annual", ["سنوي"]), ("daily", ["يومي"]),
        ):
            response = self.client.get(f"/api/properties/?source=all&rent_period={period}")
            self.assertEqual(sorted(row["title"] for row in response.data["results"]), expected)
            self.assertEqual({row["price_period"] for row in response.data["results"]}, {period})
        self.assertEqual(len(self.titles("rent_period=weekly")), 5)


class TypeCategoryTests(StaffCase):
    """ق-7, طم-7, ب-10"""

    def setUp(self):
        super().setUp()
        for number, kind in enumerate(("فيلا", "فيلا", "قصر", "شقة", "أرض سكنية", "ارض", "عقار"), start=1):
            make_property(str(number), title=kind, property_type=kind)

    def test_the_menu_groups_the_types_under_the_ten_kinds(self):
        categories = self.client.get("/api/properties/filters/?source=all").data["filter_options"]["categories"]
        self.assertEqual(
            [(row["value"], row["count"]) for row in categories],
            [("أراضي", 2), ("فلل وقصور", 3), ("شقق وغرف", 1), ("أخرى", 1)],
        )
        self.assertEqual(categories[1]["types"], [{"value": "فيلا", "count": 2}, {"value": "قصر", "count": 1}])

    def test_choosing_a_kind_chooses_its_types(self):
        public = self.client.get("/api/properties/?source=all&category=فلل وقصور").data
        self.assertEqual(sorted(row["title"] for row in public["results"]), ["فيلا", "فيلا", "قصر"])
        self.assertEqual(self.count("/api/properties/?source=all&category=أراضي,أخرى"), 3)
        self.assertEqual(self.count("/api/properties/?source=all&category=فلل وقصور&property_type=قصر"), 1)
        self.assertEqual(self.count("/api/properties/?source=all&category=لا شيء"), 0)
        self.assertEqual(self.count("/api/employee/properties/?type=customer&category=شقق وغرف"), 1)

    def test_a_kind_stays_on_offer_while_one_of_its_types_is_chosen(self):
        options = self.client.get("/api/properties/filters/?source=all&category=فلل وقصور&property_type=قصر").data["filter_options"]
        self.assertEqual({row["value"]: row["count"] for row in options["categories"]}["أراضي"], 2)
        self.assertEqual({row["value"]: row["count"] for row in options["types"]}, {"فيلا": 2, "قصر": 1})

    def test_the_request_forms_get_the_same_grouping(self):
        for url in ("/api/property-requests/options/", "/api/employee/request-options/"):
            groups = {row["value"]: row["types"] for row in self.client.get(url).data["type_categories"]}
            self.assertEqual(groups["فلل وقصور"], ["فيلا", "قصر"], url)
            self.assertEqual(groups["أخرى"], ["عقار"], url)


class StaffFormFieldTests(StaffCase):
    """طم-6, عم-5"""

    def _request(self, **extra):
        return self.client.post("/api/employee/requests/", {
            "customer_name": "عميل", "customer_phone": "0512345678", "purpose": "إيجار",
            "property_type": "شقة", "city": "الرياض", "district": "الملقا", **extra,
        }, format="json")

    def test_a_request_takes_everything_it_can_carry(self):
        colleague = User.objects.create_user("colleague", password="pw12345678", is_staff=True)
        response = self._request(
            min_price=30000, max_price=50000, area="120", min_rooms=3, min_bathrooms=2, min_livings=1,
            customer_note="دور أرضي", staff_notes="اتصل مساءً", assigned_to=colleague.id,
        )
        self.assertEqual(response.status_code, 201)
        saved = PropertyRequest.objects.get()
        self.assertEqual(
            (saved.min_price, saved.max_price, saved.area, saved.min_rooms, saved.min_bathrooms, saved.min_livings),
            (30000, 50000, "120", 3, 2, 1),
        )
        self.assertEqual((saved.customer_note, saved.staff_notes, saved.assigned_to), ("دور أرضي", "اتصل مساءً", colleague))

    def test_a_request_is_the_employees_who_took_it_unless_told_otherwise(self):
        self.assertEqual(self._request().data["assigned_to"], self.staff.id)
        self.assertIsNone(self._request(district="النرجس", assigned_to=None).data["assigned_to"])
        visitor = User.objects.create_user("visitor", password="pw12345678")
        self.assertEqual(self._request(district="العليا", assigned_to=visitor.id).status_code, 400)
        self.assertEqual(self._request(district="حطين", min_price=9, max_price=5).status_code, 400)

    def test_a_listing_takes_what_its_edit_form_takes(self):
        owner = Customer.objects.create(name="مالك", phone="0500000001")
        response = self.client.post("/api/employee/properties/", {
            "title": "فيلا للإيجار", "purpose": "للإيجار", "property_type": "فيلا", "city": "الرياض",
            "district": "الملقا", "price_display": "120,000", "is_agency_property": "true",
            "license_number": "7200123456", "street": "شارع الأمير", "livings": "2", "features": "مسبح",
            "location_url": "https://maps.app.goo.gl/abc", "rent_period": "annual",
            "advertiser_name": "مكتب", "advertiser_phone": "0500000002", "agent_name": "خالد",
            "agent_phone": "050 000 0003", "manager": str(self.staff.id), "owner": str(owner.id),
        }, format="multipart")
        self.assertEqual(response.status_code, 201)
        saved = Property.objects.get()
        self.assertEqual(
            (saved.license_number, saved.street, saved.livings, saved.features, saved.location_url, saved.rent_period),
            ("7200123456", "شارع الأمير", 2, "مسبح", "https://maps.app.goo.gl/abc", "annual"),
        )
        self.assertEqual(
            (saved.advertiser_name, saved.advertiser_phone, saved.agent_name, saved.agent_phone, saved.manager, saved.owner),
            ("مكتب", "+966500000002", "خالد", "+966500000003", self.staff, owner),
        )
        self.assertEqual(response.data["rent_period"], "annual")

    def test_a_listings_wrong_values_are_refused_and_the_short_form_still_works(self):
        short = {"title": "شقة"}
        self.assertEqual(self.client.post("/api/employee/properties/", short, format="multipart").status_code, 201)
        for field, value in (("agent_phone", "123"), ("rent_period", "weekly"), ("location_url", "not a link"), ("owner", "999")):
            response = self.client.post("/api/employee/properties/", {**short, field: value}, format="multipart")
            self.assertEqual(response.status_code, 400, field)
            self.assertIn(field, response.data)

    def test_the_edit_form_takes_the_map_link_the_rent_period_and_the_owner(self):
        prop = make_property("1", purpose="للإيجار")
        owner = Customer.objects.create(name="مالك", phone="0500000001")
        response = self.client.patch(f"/api/employee/properties/{prop.id}/", {
            "location_url": "https://maps.app.goo.gl/abc", "rent_period": "monthly", "owner": owner.id,
        }, format="json")
        self.assertEqual(response.status_code, 200)
        prop.refresh_from_db()
        self.assertEqual((prop.location_url, prop.rent_period, prop.owner), ("https://maps.app.goo.gl/abc", "monthly", owner))
        # The sync leaves alone what an employee set on a synced listing.
        self.assertEqual(prop.staff_edited_fields, ["location_url", "owner", "rent_period"])


class WorkStateRowTests(StaffCase):
    """طم-9, عم-10"""

    def test_a_request_row_says_how_far_the_work_went(self):
        worked = make_request("a" * 24, phone="0500000001", staff_notes="اتصلت به")
        make_request("b" * 24, phone="0500000002", district="حي بلا عقارات")
        make_property("1")
        make_property("2")
        match = PropertyMatch.objects.filter(request=worked).first()
        self.client.patch(f"/api/employee/matches/{match.id}/", {"is_sent_to_customer": True}, format="json")
        rows = {row["id"]: row for row in self.client.get("/api/employee/requests/").data["results"]}
        row = rows[worked.id]
        self.assertEqual((row["visible_matches"], row["sent_matches"], row["has_staff_notes"]), (2, 1, True))
        self.assertEqual((row["owner_matches"], row["broker_matches"]), (0, 0))
        other = next(row for key, row in rows.items() if key != worked.id)
        self.assertEqual((other["visible_matches"], other["sent_matches"], other["has_staff_notes"]), (0, 0, False))

    def test_a_listing_row_says_whose_it_is_and_what_it_fits(self):
        make_request("a" * 24, phone="0500000001")
        make_request("b" * 24, phone="0500000002")
        make_request("c" * 24, phone="0500000003", is_active=False)
        fitted = make_property("1", manager=self.staff, advertiser_name="مكتب", image_count=4, advert_image_count=1)
        make_property("7200000001", district="حي بلا طلبات")
        rows = {row["id"]: row for row in self.client.get("/api/employee/properties/?type=customer").data["results"]}
        row = rows[fitted.id]
        self.assertEqual((row["manager_name"], row["advertiser_name"], row["source"]), ("نورة", "مكتب", "عقار"))
        self.assertEqual((row["image_count"], row["advert_image_count"], row["open_requests"]), (4, 1, 2))
        self.assertEqual((row["is_agency_property"], row["listing_kind"]), (False, "ad"))
        other = next(row for key, row in rows.items() if key != fitted.id)
        self.assertEqual((other["manager_name"], other["open_requests"]), (None, 0))

    def test_the_counts_of_a_page_are_read_once_not_once_a_row(self):
        make_request()

        def reads():
            with CaptureQueriesContext(connection) as queries:
                self.client.get("/api/employee/properties/?type=customer")
                self.client.get("/api/employee/requests/")
            return len(queries)

        make_property("1")
        before = reads()
        for number in range(2, 8):
            make_property(str(number))
            make_request(phone=f"050000010{number}")
        self.assertEqual(reads(), before)


class ListingStateFilterTests(StaffCase):
    """عم-11"""

    def setUp(self):
        super().setUp()
        first = make_property("1", title="كامل", license_number="7200123456")
        make_property("2", title="بلا صور", image_count=0)
        make_property("3", title="صوره إعلانات", image_count=2, advert_image_count=2)
        make_property("4", title="بلا سعر", price_display="")
        make_property("5", title="منتهٍ", is_active=False)
        make_property("6", title="مكرر", duplicate_of=first, license_number="7200123456")

    def _titles(self, query):
        response = self.client.get(f"/api/employee/properties/?type=customer&{query}")
        return sorted(row["title"] for row in response.data["results"])

    def test_each_filter(self):
        self.assertEqual(self._titles("no_photos=yes"), ["بلا صور", "صوره إعلانات"])
        self.assertEqual(self._titles("no_price=yes"), ["بلا سعر"])
        self.assertEqual(self._titles("ended=yes"), ["منتهٍ"])
        self.assertEqual(self._titles("active=no"), ["منتهٍ"])
        self.assertEqual(self._titles("repeats=yes"), ["مكرر"])
        self.assertEqual(self._titles("no_photos=yes&active=yes&no_price=yes"), [])
        self.assertEqual(len(self._titles("")), 5)

    def test_a_listing_is_found_by_its_licence_number_on_every_source(self):
        self.assertEqual(self._titles("q=7200123456"), ["كامل", "مكرر"])
        self.assertEqual(self._titles("q=72001"), ["كامل", "مكرر"])

    def test_a_repeat_says_which_listing_it_repeats(self):
        row = self.client.get("/api/employee/properties/?type=customer&repeats=yes").data["results"][0]
        self.assertEqual(row["duplicate_of"], Property.objects.get(external_id="1").id)


class InquiryListTests(StaffCase):
    """س-7, س-8"""

    def setUp(self):
        super().setUp()
        self.asked = make_property("1", title="المسؤول عنه")
        other = make_property("2")
        customer = Customer.objects.create(name="زائر", phone="0500000001")
        Inquiry.objects.create(customer=customer, property=self.asked, message="أول", status="new")
        Inquiry.objects.create(customer=customer, property=self.asked, message="ثانٍ", status="contacted")
        Inquiry.objects.create(customer=customer, property=other, message="ثالث", status="new")

    def test_by_status_and_by_listing(self):
        self.assertEqual(self.count("/api/employee/inquiries/?status=new"), 2)
        self.assertEqual(self.count("/api/employee/inquiries/?status=new,contacted"), 3)
        self.assertEqual(self.count("/api/employee/inquiries/?status=closed"), 0)
        self.assertEqual(self.count(f"/api/employee/inquiries/?property={self.asked.id}"), 2)
        self.assertEqual(self.count(f"/api/employee/inquiries/?property={self.asked.id}&status=new"), 1)
        self.assertEqual(self.count("/api/employee/inquiries/?property=abc"), 3)

    def test_the_menu_counts_every_status_whatever_one_is_chosen(self):
        data = self.client.get(f"/api/employee/inquiries/?status=new&property={self.asked.id}").data
        self.assertEqual(
            [(row["value"], row["label"], row["count"]) for row in data["filter_options"]["statuses"]],
            [("new", "جديد", 1), ("contacted", "تم التواصل", 1), ("visited", "تمت المعاينة", 0), ("closed", "تم البيع/الإيجار", 0)],
        )

    def test_a_listings_page_knows_how_many_asked_about_it(self):
        self.assertEqual(self.client.get(f"/api/employee/properties/{self.asked.id}/").data["inquiries_count"], 2)


class MatchListSearchTests(StaffCase):
    """ت-8"""

    def setUp(self):
        super().setUp()
        self.mine = make_request("a" * 24, phone="0500000001", name="أحمد", assigned_to=self.staff)
        colleague = User.objects.create_user("colleague", password="pw12345678", is_staff=True)
        make_request("b" * 24, phone="0500000002", name="خالد", assigned_to=colleague)
        make_request("c" * 24, phone="0500000003", name="سارة", district="الملقا - النرجس")
        make_property("1")
        make_property("2", listing_kind=Property.OWNER)

    def _names(self, query, kind=""):
        data = self.client.get(f"/api/employee/matches/?{query}{'&kind=' + kind if kind else ''}").data
        return sorted(row["customer"]["name"] for row in data["matches"]), data

    def test_search_by_name_number_or_district(self):
        self.assertEqual(self._names("q=احمد")[0], ["أحمد"])
        self.assertEqual(self._names("q=0500000002")[0], ["خالد"])
        self.assertEqual(self._names("q=النرجس")[0], ["سارة"])
        self.assertEqual(self._names("q=لا أحد")[0], [])

    def test_mine_and_nobodys(self):
        self.assertEqual(self._names("assigned=me")[0], ["أحمد"])
        self.assertEqual(self._names("assigned=none")[0], ["سارة"])
        self.assertEqual(len(self._names("")[0]), 3)

    def test_the_totals_follow_the_search_and_the_other_lists_take_it_too(self):
        names, data = self._names("assigned=me")
        self.assertEqual((data["count"], data["total_matches_found"]), (1, 1))
        self.assertEqual(self._names("q=احمد", kind="owner")[0], ["أحمد"])
        self.assertEqual(self._names("assigned=none", kind="broker")[0], [])

    def test_the_list_can_put_the_newest_match_first(self):
        now = timezone.now()
        for days, name in enumerate(("خالد", "أحمد", "سارة")):
            PropertyRequest.objects.filter(customer__name=name).update(latest_match_at=now - timedelta(days=days))
        newest_first = [row["customer"]["name"] for row in self.client.get("/api/employee/matches/?sort=-latest").data["matches"]]
        self.assertEqual(newest_first, ["خالد", "أحمد", "سارة"])
