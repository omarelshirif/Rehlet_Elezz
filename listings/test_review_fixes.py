"""What the platform review of 2026-11-28 found wrong, each kept right from here on."""
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from listings import background, sync_runner
from listings.api.serializers import HIDDEN_PHONE, hide_phone_numbers
from listings.districts import clean_district
from listings.duplicates import mark_duplicates, source_name
from listings.management.commands.check_listings import ENDED, LIVE, Command as CheckCommand
from listings.management.commands.sync_ads_aqar import Command as AqarCommand
from listings.matcher import refresh_latest_match, visible_match_q
from listings.models import Customer, DistrictQuarterPrice, Property, PropertyMatch, PropertyRequest, SyncCity, SyncState
from listings.phones import phone_search_text


def staff(client, name="reviewer"):
    client.force_authenticate(User.objects.create_user(name, password="pw12345678", is_staff=True))


def listing(external_id, **fields):
    values = dict(
        title="عقار", city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا",
        price_display="400,000", image_count=1, external_id=external_id,
    )
    values.update(fields)
    return Property.objects.create(**values)


class EditKeepsFollowingTheSourceTests(APITestCase):
    def setUp(self):
        staff(self.client)
        self.listing = listing("7000001", age=None, features=None, street="")

    def test_an_empty_field_sent_back_empty_is_not_an_edit(self):
        response = self.client.patch(
            f"/api/employee/properties/{self.listing.id}/",
            {"age": "", "features": "", "street": "", "rooms": None, "district": "الملقا"}, format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.staff_edited_fields, [])

    def test_a_field_that_was_changed_stops_following_the_source(self):
        self.client.patch(f"/api/employee/properties/{self.listing.id}/", {"age": "5 سنوات", "street": ""}, format="json")
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.staff_edited_fields, ["age"])

    def test_a_request_edit_marks_only_what_changed(self):
        request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="سعد"), external_id="r" * 24, purpose="للبيع",
            property_type="شقة", city="الرياض", district="الملقا", area=None,
        )
        self.client.patch(
            f"/api/employee/requests/{request_obj.id}/", {"area": "", "max_price": 900000, "min_rooms": None}, format="json",
        )
        request_obj.refresh_from_db()
        self.assertEqual(request_obj.staff_edited_fields, ["max_price"])


class HiddenNumbersTests(SimpleTestCase):
    def test_a_map_link_and_a_map_position_are_left_whole(self):
        link = "الموقع: https://maps.google.com/?q=24.505848966966,46.540433700566 قريب من الطريق"
        self.assertEqual(hide_phone_numbers(link), link)
        self.assertEqual(hide_phone_numbers("الإحداثيات 24.505848966966"), "الإحداثيات 24.505848966966")
        short = "https://maps.app.goo.gl/AbC1234567890"
        self.assertEqual(hide_phone_numbers(short), short)

    def test_a_number_to_call_is_still_hidden_however_it_is_written(self):
        for text in ("للتواصل 0501234567", "جوال: +966 50 123 4567", "٠٥٠١٢٣٤٥٦٧", "اتصل.0501234567", "wa.me/966501234567"):
            self.assertIn(HIDDEN_PHONE, hide_phone_numbers(text), text)
            self.assertNotIn("4567", hide_phone_numbers(text), text)


class DistrictFieldTests(SimpleTestCase):
    def test_only_a_district_is_kept(self):
        self.assertEqual(clean_district("شارع أحمد الغزالي حي العارض"), "العارض")
        self.assertEqual(clean_district("قرطبة شارع جبل طارق حي قرطبة"), "قرطبة")
        self.assertEqual(clean_district("حي النسيم الغربي"), "النسيم الغربي")
        self.assertEqual(clean_district("شارع حمادة ضاحية نمار"), "ضاحية نمار")
        self.assertEqual(clean_district("الخير صلبوخ حريملاء 6918215"), "الخير صلبوخ حريملاء")
        self.assertEqual(clean_district("جامعة الإمام محمد بن سعود الإسلامية"), "جامعة الإمام محمد بن سعود الإسلامية")
        self.assertEqual(clean_district("  الملقا "), "الملقا")

    def test_a_street_or_a_piece_of_an_advert_is_not_a_district(self):
        for text in ("شارع", "شارع التخصصي", "000 ريال\n\n📞 للاستفسار والتواصل", "400 م²، مقسّم إلى استراحتين",
                     "125 متر الطبيعة ممتازة وقريبة من الدائري الثاني", "", None):
            self.assertEqual(clean_district(text), "", text)

    def test_aqar_reads_the_district_after_the_last_hay(self):
        command = AqarCommand()
        command.city = SyncCity(name="الرياض")
        extract = command.extract_district_from_uri
        self.assertEqual(extract("حي-شارع-أحمد-الغزالي-حي-العارض-الرياض-منطقة-الرياض-6978365"), "العارض")
        self.assertEqual(extract("طريق-الملك-فهد-حي-الخير-صلبوخ-حريملاء-6918215"), "الخير صلبوخ حريملاء")
        self.assertEqual(extract("شارع-عيد-ابن-محمد-الانصاري-ضاحية-نمار-الرياض-منطقة-الرياض-1"), "ضاحية نمار")
        self.assertEqual(command.extract_district_from_content("فيلا للبيع, 000 ريال\n📞 للاستفسار"), "")
        self.assertEqual(command.extract_district_from_content("شقة للإيجار, حي الملقا, الرياض"), "الملقا")


class DistrictFilterTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        for number, district in enumerate(["إشبيلية", "إشبيلية", "اشبيلية", "الملقا", "الملقا", "الملقا", "عنوان شارع"]):
            listing(f"80000{number}", district=district)

    def test_visitors_get_each_district_once_however_its_listings_spell_it(self):
        data = self.client.get("/api/properties/filters/?source=all").data
        self.assertEqual(data["districts"], ["إشبيلية", "الملقا", "عنوان شارع"])
        self.assertEqual(
            [(row["value"], row["count"]) for row in data["filter_options"]["districts"]],
            [("إشبيلية", 3), ("الملقا", 3), ("عنوان شارع", 1)],
        )

    def test_choosing_a_district_finds_its_listings_however_they_spell_it(self):
        found = self.client.get("/api/properties/", {"source": "all", "district": "إشبيلية"}).data
        self.assertEqual(found["count"], 3)

    def test_the_request_form_offers_a_district_nothing_is_listed_in_yet(self):
        DistrictQuarterPrice.objects.create(
            city="الرياض", district="الصحافة", unit_type="شقة", year=2026, quarter=3, fetched_at=timezone.now(),
        )
        districts = self.client.get("/api/property-requests/options/").data["districts"]["الرياض"]
        self.assertIn("الصحافة", districts)
        self.assertNotIn("عنوان شارع", districts)


class SyncQueueTimingTests(SimpleTestCase):
    def setUp(self):
        background._queue_thread = None
        background._waiting.clear()
        self.addCleanup(setattr, background, "_queue_thread", None)
        self.addCleanup(background._waiting.clear)

    def test_what_a_cycle_could_not_start_starts_when_the_old_run_ends(self):
        started = []
        alive = {"queue": True}
        running = {"check_listings"}

        class FakeThread:
            def __init__(self, target, args=(), name=None, daemon=None):
                started.append(args[0] if target.__name__ == "run_claimed_task" else "queue")

            def start(self):
                pass

            def is_alive(self):
                return alive["queue"]

        background._queue_thread = FakeThread(background._run_queue)
        started.clear()
        with mock.patch("listings.sync_runner.claim_task", side_effect=lambda task: task not in running), \
                mock.patch.object(background.threading, "Thread", FakeThread):
            background.start_sync_cycle()
            # The queue and the check are still going: only the other long task starts.
            self.assertEqual(started, ["marketing"])
            self.assertEqual(background._waiting, {"check_listings", background.QUEUE})
            alive["queue"] = False
            running.clear()
            background.start_waiting_tasks()
            self.assertEqual(started, ["marketing", "check_listings", "queue"])
            self.assertEqual(background._waiting, set())
            # Nothing is owed any more, so nothing starts twice.
            background.start_waiting_tasks()
            self.assertEqual(len(started), 3)

    def test_one_task_that_cannot_be_claimed_does_not_drop_the_rest(self):
        ran = []

        def claim(task):
            if task == "aqar":
                raise DatabaseError("database is locked")
            return True

        with mock.patch("listings.sync_runner.claim_task", side_effect=claim), \
                mock.patch("listings.sync_runner.run_claimed_task", side_effect=ran.append), \
                mock.patch.object(background, "close_old_connections"), self.assertLogs("listings.background", "ERROR"):
            background._run_queue(["ads", "aqar", "requests"])
        self.assertEqual(ran, ["ads", "requests"])


class SyncStateWriteTests(TestCase):
    def test_how_a_run_ended_is_written_again_when_the_database_is_busy(self):
        sync_runner.claim_task("ads")
        real = SyncState.objects.filter
        tries = []

        def busy_once(*args, **kwargs):
            tries.append(1)
            if len(tries) == 1:
                raise DatabaseError("database is locked")
            return real(*args, **kwargs)

        with mock.patch.object(sync_runner, "call_command"), mock.patch.object(sync_runner.time, "sleep"), \
                mock.patch.object(sync_runner.connection, "close"), \
                mock.patch.object(SyncState.objects, "filter", side_effect=busy_once):
            sync_runner.run_claimed_task("ads")
        self.assertEqual(SyncState.objects.get(task="ads").status, SyncState.SUCCESS)


class CheckOrderTests(TestCase):
    def setUp(self):
        self.command = CheckCommand()
        self.command.stdout = StringIO()
        self.command.SOURCES = {
            "aqar": {"model": Property, "regex": r"^[0-9]+$", "batch": 3, "delay": 0},
            "wasalt": {"model": Property, "regex": r"^wasalt-[0-9]+$", "batch": 30, "delay": 0},
        }

    def test_listings_that_could_be_sent_are_asked_about_first(self):
        old = timezone.now() - timezone.timedelta(days=9)
        plain = [listing(str(9000001 + i), district="العليا", source_checked_at=old) for i in range(3)]
        wanted = listing("9000009", source_checked_at=timezone.now() - timezone.timedelta(days=2))
        PropertyRequest.objects.create(
            customer=Customer.objects.create(name="سعد", phone="0500000077"), purpose="للبيع", property_type="شقة",
            city="الرياض", district="الملقا", max_price=500000,
        )
        self.assertTrue(PropertyMatch.objects.filter(property=wanted, match_score__gte=60).exists())
        batch = [pk for pk, _ in self.command._batch("aqar")]
        # Two thirds of the batch go to the sendable ones; the rest is the longest unchecked.
        self.assertEqual(batch, [wanted.pk, plain[0].pk, plain[1].pk])

    def test_a_source_that_looks_wrong_does_not_stop_the_next_one(self):
        self.command.SOURCES["aqar"]["batch"] = 30
        for number in range(10):
            listing(str(9100001 + number))
        other = listing("wasalt-55")
        problems = []
        self.command._check("aqar", lambda external_id: ENDED, problems)
        self.command._check("wasalt", lambda external_id: LIVE, problems)
        self.assertEqual(len(problems), 1)
        self.assertEqual(Property.objects.filter(is_active=True).count(), 11)
        other.refresh_from_db()
        self.assertIsNotNone(other.source_checked_at)

    def test_the_run_reports_what_went_wrong_after_checking_everything(self):
        def chain(problems):
            problems.append("aqar: نسبة غير طبيعية")

        with mock.patch.object(CheckCommand, "_aqar_and_wasalt", side_effect=chain, autospec=True) as first, \
                mock.patch.object(CheckCommand, "_dealapp", autospec=True) as second, \
                mock.patch("listings.management.commands.check_listings.connection"):
            first.side_effect = lambda command, problems: problems.append("aqar: نسبة غير طبيعية")
            with self.assertRaisesMessage(CommandError, "aqar: نسبة غير طبيعية"):
                call_command("check_listings", stdout=StringIO())
        second.assert_called_once()


class MatchListOrderTests(APITestCase):
    def setUp(self):
        staff(self.client)
        listing("p1")

    def _request(self, name, phone):
        return PropertyRequest.objects.create(
            customer=Customer.objects.create(name=name, phone=phone, external_id=name), purpose="للبيع",
            property_type="شقة", city="الرياض", district="الملقا",
        )

    def _score(self, request_obj, score):
        PropertyMatch.objects.filter(request=request_obj).update(match_score=score)
        refresh_latest_match([request_obj.id])

    def test_a_customer_who_can_be_reached_comes_before_a_better_match_who_cannot(self):
        hidden, reachable = self._request("بلا رقم", None), self._request("له رقم", "0500000088")
        self._score(hidden, 95)
        self._score(reachable, 70)
        ids = lambda query="": [row["id"] for row in self.client.get(f"/api/employee/matches/{query}").data["matches"]]
        self.assertEqual(ids(), [reachable.id, hidden.id])
        # The score column still sorts by the score alone.
        self.assertEqual(ids("?sort=-score"), [hidden.id, reachable.id])


class PhoneSearchTests(APITestCase):
    def setUp(self):
        staff(self.client)
        self.customer = Customer.objects.create(name="فهد", phone="0501234567")
        self.request_obj = PropertyRequest.objects.create(
            customer=self.customer, purpose="للبيع", property_type="شقة", city="الرياض", district="الملقا",
        )

    def test_the_number_is_stored_one_way_and_found_however_it_is_typed(self):
        self.assertEqual(self.customer.phone, "+966501234567")
        for typed in ("0501234567", "501234567", "+966501234567", "966 50 123 4567", "٠٥٠١٢٣٤٥٦٧", "050123"):
            customers = self.client.get("/api/employee/customers/", {"q": typed}).data["results"]
            self.assertEqual([row["id"] for row in customers], [self.customer.id], typed)
            requests = self.client.get("/api/employee/requests/", {"q": typed}).data["results"]
            self.assertEqual([row["id"] for row in requests], [self.request_obj.id], typed)

    def test_a_search_that_is_not_a_number_is_left_as_typed(self):
        self.assertIsNone(phone_search_text("الملقا"))
        self.assertIsNone(phone_search_text("05"))
        self.assertEqual(phone_search_text("0501234567"), "501234567")


class RepeatedAdvertTests(APITestCase):
    LICENCE = "7200123456"

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.first = listing("7100001", license_number=self.LICENCE, area=150)
        self.copy = listing("a" * 24, license_number=self.LICENCE, area=150, image_count=0)
        self.other_unit = listing("wasalt-9", license_number=self.LICENCE, area=90, price_display="250,000")
        self.request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="سعد", phone="0500000099"), purpose="للبيع", property_type="شقة",
            city="الرياض", district="الملقا",
        )

    def test_the_same_advert_from_two_sources_is_shown_once(self):
        Property.objects.filter(pk=self.copy.pk).update(image_count=1)
        self.assertEqual(self.client.get("/api/properties/?source=all").data["count"], 3)
        self.assertEqual(mark_duplicates(), (1, 0))
        self.copy.refresh_from_db(), self.other_unit.refresh_from_db()
        # The one with photos stays; another unit under the same licence is a different property.
        self.assertEqual(self.copy.duplicate_of_id, self.first.pk)
        self.assertIsNone(self.other_unit.duplicate_of_id)
        self.assertEqual(self.client.get("/api/properties/?source=all").data["count"], 2)
        shown = PropertyMatch.objects.filter(visible_match_q(), request=self.request_obj)
        self.assertEqual({match.property_id for match in shown}, {self.first.pk, self.other_unit.pk})
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.visible_matches, 2)
        # Marking again changes nothing.
        self.assertEqual(mark_duplicates(), (0, 0))

    def test_a_copy_comes_back_when_the_one_shown_ends(self):
        mark_duplicates()
        Property.objects.filter(pk=self.first.pk).update(is_active=False)
        self.assertEqual(mark_duplicates(), (0, 1))
        self.copy.refresh_from_db()
        self.assertIsNone(self.copy.duplicate_of_id)

    def test_staff_see_the_other_copies_on_a_listing_and_one_row_in_the_list(self):
        staff(self.client)
        mark_duplicates()
        data = self.client.get(f"/api/employee/properties/{self.first.pk}/").data
        self.assertEqual(data["source"], "عقار")
        self.assertEqual([(row["id"], row["source"]) for row in data["same_advert"]], [(self.copy.pk, "ديل أب")])
        listed = self.client.get("/api/employee/properties/").data
        self.assertEqual(listed["count"], 2)
        # A search still finds the copy by its own number at its source.
        self.assertEqual(self.client.get("/api/employee/properties/", {"q": "a" * 24}).data["count"], 1)

    def test_sources_are_named_from_the_listing_number(self):
        names = [source_name(value) for value in ("6978365", "a" * 24, "wasalt-9", "pf-1", "haraj-1", None)]
        self.assertEqual(names, ["عقار", "ديل أب", "وصلت", "بروبرتي فايندر", "حراج", "مضاف يدويًا"])


class LeftoverRowsTests(TestCase):
    def test_rows_the_two_bugs_left_are_put_right_and_right_ones_left_alone(self):
        frozen = listing("7300001", age=None, street="", rooms=4, staff_edited_fields=["age", "images", "rooms", "street"])
        street = listing("7300002", district="شارع أحمد الغزالي حي العارض")
        advert = listing("7300003", district="000 ريال\n📞 للاستفسار")
        corrected = listing("7300004", district="شارع التخصصي", staff_edited_fields=["district"])
        other_source = listing("wasalt-7", district="العليا 2")
        Property.objects.update(matched_at=timezone.now())

        out = StringIO()
        call_command("fix_reviewed_data", "--dry-run", stdout=out)
        street.refresh_from_db()
        self.assertEqual(street.district, "شارع أحمد الغزالي حي العارض")

        call_command("fix_reviewed_data", stdout=out)
        for row in (frozen, street, advert, corrected, other_source):
            row.refresh_from_db()
        self.assertEqual(frozen.staff_edited_fields, ["images", "rooms"])
        self.assertEqual((street.district, advert.district), ("العارض", ""))
        self.assertIsNone(street.matched_at)
        self.assertEqual((corrected.district, other_source.district), ("شارع التخصصي", "العليا 2"))
        self.assertIn("حقول فارغة رجعت تتحدث من المصدر: 2 | أحياء صُحّحت: 1 | أحياء أُفرغت: 1", out.getvalue())


class PublicPriceSortTests(APITestCase):
    def test_a_placeholder_price_goes_last_with_the_unpriced_whichever_way_the_sort_runs(self):
        cache.clear()
        self.addCleanup(cache.clear)
        cheap = listing("7400001", price_display="300,000")
        dear = listing("7400002", price_display="900,000")
        placeholder = listing("7400003", price_display="1")
        unpriced = listing("7400004", price_display="0")
        ids = lambda sort: [row["id"] for row in self.client.get("/api/properties/", {"source": "all", "sort": sort}).data["results"]]
        self.assertEqual(ids("price")[:2], [cheap.id, dear.id])
        self.assertEqual(ids("-price")[:2], [dear.id, cheap.id])
        self.assertEqual(set(ids("price")[2:]), {placeholder.id, unpriced.id})
