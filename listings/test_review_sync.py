"""The sync, scheduler, numbers, WhatsApp and photo fixes that came out of the platform review of
2026-11-28. Nothing here reaches a source: every answer is made up in the test."""
import asyncio
import os
import shutil
import tempfile
import time
from collections import Counter
from concurrent.futures import Future
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest import mock

import httpx
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import SimpleTestCase, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from listings import dealapp_phones, haraj, haraj_phones, haraj_web, image_cleaning, sync_runner, whatsapp_web
from listings.management.commands import (
    check_listings, clean_ended_photos, fill_customer_phones, maintain_database, pull_haraj_phones, sync_ads,
    sync_indicator_prices, sync_requests, sync_wasalt,
)
from listings.management.commands.backfill_haraj_details import missing_fields
from listings.models import (
    Customer, DistrictQuarterPrice, HarajContactPress, Property, PropertyImage, PropertyMatch, PropertyRequest,
    SyncCity, SyncProgress, SyncState,
)
from listings.phone_pulls import counts_as_ask, phone_pull_statuses, record_ask
from listings.phones import pulled_today
from listings.rega import UNIT_TYPES

MEDIA = tempfile.mkdtemp()


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def make_property(external_id="6000001", **overrides):
    fields = dict(
        title="عقار", city="الرياض", purpose="للبيع", property_type="شقة", district="الملقا",
        price_display="400,000", external_id=external_id,
    )
    fields.update(overrides)
    return Property.objects.create(**fields)


def make_request(number=1, **overrides):
    customer = overrides.pop("customer", None) or Customer.objects.create(name="عميل", external_id=f"{number + 100:024x}")
    fields = dict(
        external_id=f"{number:024x}", purpose="للبيع", property_type="شقة", property_category="شقق وغرف",
        city="الرياض", district="الملقا",
    )
    fields.update(overrides)
    return PropertyRequest.objects.create(customer=customer, **fields)


def matched(listing):
    """Marks the listing as matched, as the background pass leaves it."""
    Property.objects.filter(pk=listing.pk).update(matched_at=timezone.now())


def writes_to(queries, table):
    return [query["sql"] for query in queries if query["sql"].startswith("UPDATE") and table in query["sql"]]


# ── ج-3: every run's output is kept ──────────────────────────────────────────

class RunLogTests(TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def _run(self, task="ads", output="سطر أول\nآخر سطر\n", fails=False):
        def command(name, stdout, stderr, **options):
            stdout.write(output)
            if fails:
                raise RuntimeError("boom")

        self.assertTrue(sync_runner.claim_task(task))
        with mock.patch.object(sync_runner, "RUN_LOG_FOLDER", self.folder), \
                mock.patch.object(sync_runner, "call_command", side_effect=command), \
                mock.patch("django.db.connection.close"), self.assertLogs("listings.sync_runner", "ERROR") if fails else mock.MagicMock():
            sync_runner.run_claimed_task(task)
        return (self.folder / f"{task}.log").read_text(encoding="utf-8")

    def test_the_whole_output_of_each_run_is_added_to_the_task_s_file(self):
        self._run()
        log = self._run(output="تشغيل ثانٍ\n")
        self.assertIn("سطر أول\nآخر سطر\n", log)
        self.assertIn("تشغيل ثانٍ", log)
        self.assertEqual(log.count("بدأ ads ====="), 2)
        self.assertEqual(log.count("انتهى ads ====="), 2)
        # The panel still gets the run's last line only.
        self.assertEqual(SyncState.objects.get(task="ads").last_message, "تشغيل ثانٍ")

    def test_a_failed_run_is_in_the_file_with_its_reason(self):
        log = self._run(fails=True)
        self.assertIn("فشلت المهمة: boom", log)
        self.assertIn("انتهى ads", log)

    def test_a_file_past_its_size_starts_again_and_the_one_before_is_kept(self):
        with mock.patch.object(sync_runner, "RUN_LOG_MAX_BYTES", 30):
            first = self._run(output="قديم " * 20 + "\n")
            second = self._run(output="جديد\n")
        self.assertNotIn("قديم", second)
        self.assertEqual((self.folder / "ads.log.1").read_text(encoding="utf-8"), first)

    def test_tests_write_no_log_and_a_log_that_cannot_open_never_stops_a_run(self):
        self.assertIsNone(sync_runner.RUN_LOG_FOLDER)
        self.assertIsNone(sync_runner.open_run_log("ads"))
        blocked = self.folder / "a-file"
        blocked.write_text("x")
        with mock.patch.object(sync_runner, "RUN_LOG_FOLDER", blocked), self.assertLogs("listings.sync_runner", "ERROR"):
            self.assertIsNone(sync_runner.open_run_log("ads"))


# ── ج-6: a listing seen again unchanged is not written ───────────────────────

class SaveSyncedTests(TestCase):
    FIELDS = {
        "title": "عقار", "city": "الرياض", "purpose": "للبيع", "property_type": "شقة", "district": "الملقا",
        "price_display": "400,000", "area": 150.0, "rooms": "3", "is_active": True, "source_ended_at": None,
    }

    def save(self, fields=None, **more):
        return sync_runner.save_synced(Property, {"external_id": "6000001"}, {**(fields or self.FIELDS), **more})

    def test_a_new_listing_is_created_and_matched_as_before(self):
        saved = self.save()
        self.assertTrue(saved.created)
        self.assertEqual((saved.row.price_value, saved.row.area, saved.changed), (400000, 150.0, {}))

    def test_a_listing_seen_again_unchanged_is_not_written_or_queued(self):
        listing = self.save().row
        matched(listing)
        with CaptureQueriesContext(connection) as queries:
            saved = self.save()
        self.assertEqual((saved.created, saved.changed), (False, {}))
        self.assertEqual(writes_to(queries, "listings_property"), [])
        self.assertIsNotNone(Property.objects.get(pk=listing.pk).matched_at)

    def test_only_what_changed_is_written_and_a_matching_field_queues_it(self):
        listing = self.save().row
        matched(listing)
        saved = self.save(price_display="380,000")
        self.assertEqual(saved.changed, {"price_display": "400,000"})
        listing.refresh_from_db()
        self.assertEqual((listing.price_display, listing.price_value), ("380,000", 380000))
        self.assertIsNone(listing.matched_at)
        self.assertIn("400,000 ← 380,000", sync_runner.price_change_note(saved))

    def test_a_change_outside_matching_is_written_without_queueing(self):
        listing = self.save().row
        matched(listing)
        saved = self.save(source_checked_at=timezone.now(), link="https://example.test/a")
        self.assertEqual(set(saved.changed), {"source_checked_at", "link"})
        self.assertIsNotNone(Property.objects.get(pk=listing.pk).matched_at)

    def test_what_an_employee_corrected_is_left_alone(self):
        listing = self.save().row
        Property.objects.filter(pk=listing.pk).update(district="النرجس", staff_edited_fields=["district"], matched_at=timezone.now())
        saved = self.save()
        self.assertEqual(saved.changed, {})
        self.assertEqual((saved.row.district, Property.objects.get(pk=listing.pk).district), ("النرجس", "النرجس"))

    def test_a_built_title_is_not_rewritten_until_what_it_is_built_from_changes(self):
        fields = {**self.FIELDS, "title": ""}
        listing = self.save(fields).row
        self.assertEqual(listing.title, "شقة للبيع في الملقا")
        matched(listing)
        self.assertEqual(self.save(fields).changed, {})
        moved = self.save(fields, district="النرجس")
        self.assertEqual(set(moved.changed), {"district", "title"})
        self.assertEqual(Property.objects.get(pk=listing.pk).title, "شقة للبيع في النرجس")

    def test_values_are_compared_as_the_model_keeps_them(self):
        listing = self.save(property_type="ارض سكنية").row
        self.assertEqual((listing.property_type, Property.objects.get(pk=listing.pk).area), ("أرض سكنية", Decimal("150.00")))
        self.assertEqual(self.save(property_type="ارض سكنية", area=150, rooms=3).changed, {})

    def test_a_listing_an_employee_removed_is_not_written_back_each_time(self):
        listing = self.save().row
        Property.objects.filter(pk=listing.pk).update(hidden_by_staff=True, is_active=False, matched_at=timezone.now())
        self.assertEqual(self.save().changed, {})
        self.assertIsNotNone(Property.objects.get(pk=listing.pk).matched_at)

    def test_an_ended_listing_seen_again_is_up_again_and_queued(self):
        listing = self.save().row
        Property.objects.filter(pk=listing.pk).update(is_active=False, source_ended_at=timezone.now(), matched_at=timezone.now())
        self.assertEqual(set(self.save().changed), {"is_active", "source_ended_at"})
        listing.refresh_from_db()
        self.assertEqual((listing.is_active, listing.source_ended_at, listing.matched_at), (True, None, None))

    def test_a_missing_row_can_be_left_missing(self):
        self.assertIsNone(sync_runner.save_synced(Property, {"external_id": "nope"}, {"district": "x"}, create=False))
        self.assertFalse(Property.objects.filter(external_id="nope").exists())

    def test_a_request_s_budget_text_is_compared_as_its_save_writes_it(self):
        customer = Customer.objects.create(name="عميل", external_id="haraj-7")
        fields = {
            "customer": customer, "title": "مطلوب شقة للبيع", "property_type": "شقة", "purpose": "للبيع",
            "city": "الرياض", "district": "الملقا", "min_price": None, "max_price": 500000, "price_display": "سعر السوق",
        }
        request_obj = sync_runner.save_synced(PropertyRequest, {"external_id": "haraj-1"}, fields).row
        self.assertEqual(request_obj.price_display, "حتى 500,000 ريال")
        PropertyRequest.objects.filter(pk=request_obj.pk).update(matched_at=timezone.now())
        self.assertEqual(sync_runner.save_synced(PropertyRequest, {"external_id": "haraj-1"}, fields).changed, {})
        self.assertIsNotNone(PropertyRequest.objects.get(pk=request_obj.pk).matched_at)

    def test_a_source_s_own_save_leaves_an_unchanged_listing_out_of_the_queue(self):
        command = sync_wasalt.Command(stdout=StringIO())
        with mock.patch.object(sync_wasalt.Command, "_download_photos"):
            self.assertTrue(command._save(None, {"id": 5}, dict(self.FIELDS)))
            listing = Property.objects.get(external_id="wasalt-5")
            matched(listing)
            first_seen = listing.source_checked_at
            self.assertFalse(command._save(None, {"id": 5}, dict(self.FIELDS)))
        listing.refresh_from_db()
        self.assertIsNotNone(listing.matched_at)
        # Being seen is still recorded: the source check orders its queue by it.
        self.assertGreater(listing.source_checked_at, first_seen)


class EverySourceSeenAgainTests(TestCase):
    """What each source's own reader hands to the save, saved twice: the second time must
    find nothing to write but the "seen now" stamp, or that source would queue every listing
    again each cycle."""

    def assert_seen_again_is_quiet(self, fields, allowed=()):
        fields = {name: value for name, value in fields.items()}
        first = sync_runner.save_synced(Property, {"external_id": "seen-1"}, fields)
        self.assertTrue(first.created)
        matched(first.row)
        again = sync_runner.save_synced(Property, {"external_id": "seen-1"}, fields)
        self.assertEqual(set(again.changed) - set(allowed), set())
        self.assertIsNotNone(Property.objects.get(pk=first.row.pk).matched_at)

    def test_wasalt(self):
        from listings import wasalt
        from listings.test_wasalt_sync import listing

        self.assert_seen_again_is_quiet(wasalt.listing_fields(listing(1)))

    def test_property_finder(self):
        from listings import propertyfinder
        from listings.test_propertyfinder_sync import listing

        self.assert_seen_again_is_quiet(propertyfinder.listing_fields(listing(1)))

    def test_haraj_with_and_without_a_licence(self):
        from listings.test_haraj_sync import post

        self.assert_seen_again_is_quiet(haraj.listing_fields(post(1)))
        Property.objects.all().delete()
        self.assert_seen_again_is_quiet(haraj.listing_fields(haraj_post(LICENCE)))

    def test_dealapp_owners_and_brokers(self):
        from listings.management.commands import sync_dealapp_marketing as marketing
        from listings.test_marketing_sync import entry

        for kind in (Property.OWNER, Property.BROKER):
            Property.objects.all().delete()
            self.assert_seen_again_is_quiet(marketing.listing_fields(kind, entry("a" * 24, kind), None))

    def test_aqar_search_row_and_details(self):
        from asgiref.sync import async_to_sync

        from listings.management.commands.sync_ads_aqar import Command

        command = Command(stdout=StringIO())
        command._city_map, command.total_saved, command.total_updated = {21: "الرياض"}, 0, 0
        item = {
            "id": 7, "category": 1, "price": 1250000.0, "area": 312.5, "beds": 4, "wc": 3, "livings": 2,
            "city_id": 21, "create_time": 1795000000, "ad_license_number": "7200001234",
        }
        async_to_sync(command._save_listing)(item, "7")
        listing = Property.objects.get(external_id="7")
        matched(listing)
        with CaptureQueriesContext(connection) as queries:
            async_to_sync(command._save_listing)(item, "7")
        self.assertEqual(writes_to(queries, "listings_property"), [])
        self.assertIsNotNone(Property.objects.get(pk=listing.pk).matched_at)


# ── ج-7: one item that always fails does not hold a checkpoint for ever ──────

class CheckpointTests(SimpleTestCase):
    def setUp(self):
        self.city = SyncCity(pk=987654, name="مدينة")
        cache.delete("sync-failed-items:ads:987654")
        self.addCleanup(cache.delete, "sync-failed-items:ads:987654")
        self.now = time.time()

    def may_move(self, failed, hours=0, **more):
        with mock.patch.object(sync_runner.time, "time", return_value=self.now + hours * 3600):
            return sync_runner.checkpoint_may_move("ads", self.city, failed, **more)

    def test_nothing_failed_moves_it(self):
        self.assertTrue(self.may_move([]))

    def test_an_item_holds_it_until_it_has_failed_cycle_after_cycle(self):
        self.assertFalse(self.may_move(["a"], hours=0))
        self.assertFalse(self.may_move(["a"], hours=1))
        self.assertTrue(self.may_move(["a"], hours=2))
        self.assertTrue(self.may_move(["a"], hours=3))

    def test_three_runs_in_a_few_minutes_are_not_three_cycles(self):
        for _ in range(4):
            self.assertFalse(self.may_move(["a"], hours=0.1))

    def test_a_new_failure_beside_an_old_one_holds_it_again(self):
        for hours in (0, 1, 2):
            self.may_move(["a"], hours=hours)
        self.assertFalse(self.may_move(["a", "b"], hours=3))

    def test_an_item_that_went_through_starts_from_nothing_if_it_fails_again(self):
        for hours in (0, 1):
            self.may_move(["a"], hours=hours)
        self.assertTrue(self.may_move([], hours=2))
        self.assertFalse(self.may_move(["a"], hours=3))

    def test_a_failure_nobody_can_name_always_holds_it(self):
        for hours in (0, 1, 2, 3):
            self.assertFalse(self.may_move(["a"], hours=hours, failures=2))

    def test_the_line_about_failed_items_says_which_happened(self):
        self.assertIn("فتحركت نقطة التقدم", sync_runner.failed_items_ending(True))
        self.assertIn("سيُعاد فحصها", sync_runner.failed_items_ending(False))


# ── ج-8 and ج-15: DealApp's refusals told apart ──────────────────────────────

def jwt(expires_in):
    import base64
    import json

    payload = base64.urlsafe_b64encode(json.dumps({"exp": int(time.time() + expires_in)}).encode()).decode().rstrip("=")
    return f"x.{payload}.y"


class DealappRefusalTests(SimpleTestCase):
    def refusal(self, status, token="plain-key", page=1, body=None):
        return sync_ads.dealapp_refusal(httpx.Response(status, json=body or {}), token, page)

    def test_a_401_is_the_key(self):
        self.assertEqual(self.refusal(401), sync_ads.KEY_REFUSED)

    def test_a_403_is_the_key_only_when_the_key_has_run_out(self):
        self.assertEqual(self.refusal(403, token=jwt(-60)), sync_ads.KEY_REFUSED)
        self.assertEqual(self.refusal(403, token=jwt(3600)), sync_ads.VIEW_LIMIT)
        self.assertEqual(self.refusal(403), sync_ads.VIEW_LIMIT)

    def test_an_account_under_review_says_so_itself(self):
        body = {"error": {"code": "error.user.underReview", "message": "x"}}
        self.assertEqual(self.refusal(403, body=body), sync_ads.UNDER_REVIEW)

    def test_a_403_far_down_a_list_is_as_far_as_the_list_goes(self):
        self.assertEqual(self.refusal(403, page=45), sync_ads.DEPTH_LIMIT)
        self.assertEqual(self.refusal(403, page=3), sync_ads.VIEW_LIMIT)


class AdsListRefusalTests(SimpleTestCase):
    """The page loop with the fetching replaced; no ad on these pages has an id, so nothing is saved."""

    PAGE = {"data": [{"title": "بلا معرّف"}]}

    def run_city(self, answers):
        command = sync_ads.Command(stdout=StringIO(), stderr=StringIO())
        command.TOKEN, command.city = "plain-key", SyncCity(name="الرياض", dealapp_id="1" * 24)
        command.failure, command.item_errors = None, Counter()
        pages = []

        async def fake_page(client, url, params, headers):
            pages.append(params["page"])
            answer = answers[min(len(pages), len(answers)) - 1]
            if isinstance(answer, Exception):
                raise answer
            return httpx.Response(answer), (self.PAGE if answer == 200 else None)

        now = timezone.now()
        with mock.patch.object(sync_ads, "fetch_list_page", fake_page), \
                mock.patch.object(sync_ads.asyncio, "sleep", new=mock.AsyncMock()):
            asyncio.run(command.fetch_and_sync_ads(cutoff=now - timedelta(days=1), oldest_created=now - timedelta(days=30)))
        return command, pages

    def test_a_403_part_way_down_cuts_the_run_short_instead_of_ending_it_as_done(self):
        command, pages = self.run_city([200, 200, 403])
        self.assertEqual((command.cut_short, command.failure, pages), (3, None, [1, 2, 3]))

    def test_a_403_on_the_first_page_is_a_failure_that_does_not_blame_the_key(self):
        command, _ = self.run_city([403])
        self.assertIn("حد المشاهدات", command.failure)
        self.assertEqual((command.key_refused, command.account_refused), (False, True))

    def test_a_401_asks_for_a_new_key(self):
        command, _ = self.run_city([401])
        self.assertIn("احفظ مفتاحًا جديدًا", command.failure)
        self.assertTrue(command.key_refused)

    def test_the_depth_limit_ends_the_list_as_read(self):
        command, pages = self.run_city([200] * 44 + [403])
        self.assertEqual((command.cut_short, command.failure, pages[-1]), (None, None, 45))

    def test_two_pages_lost_in_a_row_stop_the_city(self):
        command, pages = self.run_city([httpx.ConnectError("down")])
        self.assertEqual(pages, [1, 2])
        self.assertIn("ConnectError", command.failure)


class AdsPerCityOutcomeTests(TestCase):
    def setUp(self):
        SyncCity.objects.update(is_selected=False)
        self.first = SyncCity.objects.update_or_create(name="الرياض", defaults={"dealapp_id": "1" * 24, "is_selected": True})[0]
        self.second = SyncCity.objects.update_or_create(name="جدة", defaults={"dealapp_id": "2" * 24, "is_selected": True})[0]

    def run_sync(self, outcome):
        seen = []

        async def fake_fetch(command, cutoff, oldest_created, limit=None):
            seen.append(command.city.name)
            outcome(command)
            return {"saved": 1, "updated": 0}

        out = StringIO()
        with mock.patch.object(sync_ads.Command, "TOKEN", "plain-key"), \
                mock.patch.object(sync_ads.Command, "fetch_and_sync_ads", fake_fetch):
            try:
                call_command("sync_ads", stdout=out)
            except CommandError as error:
                return seen, out.getvalue() + str(error)
        return seen, out.getvalue()

    def checkpoint(self, city):
        return SyncProgress.objects.get(task="ads", city=city).checkpoint

    def test_a_run_cut_short_says_so_and_keeps_its_checkpoint(self):
        def outcome(command):
            if command.city.name == "الرياض":
                command.cut_short = 3

        _, output = self.run_sync(outcome)
        self.assertIn("الرياض: مقطوع عند الصفحة 3", output)
        self.assertIn("مدن توقفت قراءتها قبل آخرها 1", output)
        self.assertIsNone(self.checkpoint(self.first))
        self.assertIsNotNone(self.checkpoint(self.second))

    def test_one_city_s_own_failure_does_not_stop_the_next_city(self):
        def outcome(command):
            if command.city.name == "الرياض":
                command.failure = "خطأ أثناء جلب الصفحة 2 من ديل أب (ReadTimeout)"

        seen, output = self.run_sync(outcome)
        self.assertEqual(seen, ["الرياض", "جدة"])
        self.assertIn("الرياض: خطأ أثناء جلب الصفحة 2", output)
        self.assertIsNotNone(self.checkpoint(self.second))

    def test_a_refusal_of_the_account_stops_the_other_cities_too(self):
        def outcome(command):
            command.failure, command.account_refused = "حساب ديل أب تحت المراجعة", True

        seen, _ = self.run_sync(outcome)
        self.assertEqual(seen, ["الرياض"])

    def test_an_ad_that_failed_cycle_after_cycle_no_longer_holds_the_checkpoint(self):
        def outcome(command):
            if command.city.name == "الرياض":
                command.item_errors["ValueError"] += 1
                command.failed_ids = command.failed_ids | {"bad-ad"}

        key = f"sync-failed-items:ads:{self.first.pk}"
        self.addCleanup(cache.delete, key)
        _, output = self.run_sync(outcome)
        self.assertIn("سيُعاد فحصها", output)
        self.assertIsNone(self.checkpoint(self.first))
        # Two more hourly cycles have gone by with the same ad failing.
        cache.set(key, {"bad-ad": (2, time.time() - 3 * 3600)})
        _, output = self.run_sync(outcome)
        self.assertIn("فتحركت نقطة التقدم بدونها", output)
        self.assertIsNotNone(self.checkpoint(self.first))


class RequestsListLimitsTests(SimpleTestCase):
    def test_a_list_that_never_says_it_ended_is_read_only_so_far(self):
        command = sync_requests.Command(stdout=StringIO(), stderr=StringIO())
        command.TOKEN, command.city = "plain-key", SyncCity(name="الرياض", dealapp_id="1" * 24)
        command.failure, command.item_errors = None, Counter()
        pages = []

        async def endless(self, client, normal_page, serious_page, retry=0):
            pages.append(normal_page)
            return {"data": [{"note": "بلا معرّف"}], "hasNextNormalPage": True, "nextNormalPage": normal_page + 1}

        with mock.patch.object(sync_requests.Command, "safe_fetch", endless), mock.patch.object(sync_requests, "MAX_PAGES", 3), \
                mock.patch.object(sync_requests.asyncio, "sleep", new=mock.AsyncMock()):
            asyncio.run(command.fetch_and_sync(cutoff=timezone.now() - timedelta(days=1)))
        self.assertEqual(pages, [1, 2, 3])

    def test_no_page_is_asked_for_in_a_packing_nothing_here_can_read(self):
        self.assertNotIn("br", sync_requests.get_random_headers("t")["accept-encoding"].replace(" ", "").split(","))

    def test_a_403_flags_the_key_only_when_the_key_has_run_out(self):
        for token, flagged in ((jwt(-60), True), (jwt(3600), False)):
            command = sync_requests.Command(stdout=StringIO(), stderr=StringIO())
            command.TOKEN, command.city = token, SyncCity(name="الرياض", dealapp_id="1" * 24)

            async def fetch():
                transport = httpx.MockTransport(lambda request: httpx.Response(403, json={}))
                async with httpx.AsyncClient(transport=transport) as client:
                    return await command.safe_fetch(client, 1, 1)

            with mock.patch.object(sync_requests.asyncio, "sleep", new=mock.AsyncMock()):
                self.assertIsNone(asyncio.run(fetch()))
            self.assertEqual(command.key_refused, flagged)
            self.assertIsNotNone(command.refusal)


# ── ج-11: a row that never answers stops starving the batch ──────────────────

class UnreadableAnswersTests(TestCase):
    def setUp(self):
        self.command = check_listings.Command(stdout=StringIO())
        self.command.SOURCES = {"aqar": {"regex": r"^[0-9]+$", "batch": 3, "delay": 0}}
        cache.delete("check-listings-unknown:aqar")
        self.addCleanup(cache.delete, "check-listings-unknown:aqar")
        self.rows = [make_property(str(number)) for number in range(1, 7)]

    def check(self, answers, hours=0):
        answers = iter(answers)
        later = time.time() + hours * 3600
        with mock.patch.object(check_listings.time, "time", return_value=later), mock.patch.object(check_listings.time, "sleep"):
            asked = [pk for pk, _ in self.command._batch("aqar")]
            self.command._check_source("aqar", lambda external_id: next(answers))
        return asked

    def ids(self, *numbers):
        return [self.rows[number - 1].pk for number in numbers]

    def test_a_row_with_no_readable_answer_sits_out_and_the_rows_behind_it_get_their_turn(self):
        self.assertEqual(self.check([check_listings.UNKNOWN, check_listings.LIVE, check_listings.LIVE]), self.ids(1, 2, 3))
        # Before, row 1 was first again here and took a place every hour.
        self.assertEqual(self.check([check_listings.LIVE] * 3, hours=1), self.ids(4, 5, 6))
        self.assertIn("عقار فُحص 2 وانتهى 0 وبلا إجابة مقروءة 1", self.command.stdout.getvalue())

    def test_it_is_asked_again_later_and_waits_longer_each_time(self):
        self.check([check_listings.UNKNOWN, check_listings.LIVE, check_listings.LIVE])
        Property.objects.exclude(pk=self.rows[0].pk).update(source_checked_at=None)
        self.assertNotIn(self.rows[0].pk, self.check([check_listings.LIVE] * 3, hours=5))
        Property.objects.exclude(pk=self.rows[0].pk).update(source_checked_at=None)
        self.assertEqual(self.check([check_listings.UNKNOWN, check_listings.LIVE, check_listings.LIVE], hours=7)[0], self.rows[0].pk)
        Property.objects.exclude(pk=self.rows[0].pk).update(source_checked_at=None)
        # Six hours the first time, twelve the second.
        self.assertNotIn(self.rows[0].pk, self.check([check_listings.LIVE] * 3, hours=7 + 11))
        Property.objects.exclude(pk=self.rows[0].pk).update(source_checked_at=None)
        self.assertEqual(self.check([check_listings.LIVE] * 3, hours=7 + 13)[0], self.rows[0].pk)

    def test_an_answer_puts_the_row_back_in_the_normal_order(self):
        self.check([check_listings.UNKNOWN, check_listings.LIVE, check_listings.LIVE])
        self.check([check_listings.LIVE] * 3, hours=7)
        self.assertEqual(self.command._sitting_out("aqar", Property), {})

    def test_a_source_that_is_down_puts_no_row_aside(self):
        self.check([check_listings.UNKNOWN, check_listings.UNKNOWN, check_listings.LIVE])
        self.assertEqual(self.check([check_listings.LIVE] * 3, hours=1)[:2], self.ids(1, 2))

    def test_another_row_that_later_takes_the_id_is_not_mistaken_for_it(self):
        self.check([check_listings.UNKNOWN, check_listings.LIVE, check_listings.LIVE])
        Property.objects.filter(pk=self.rows[0].pk).update(created_at=timezone.now() + timedelta(seconds=5))
        self.assertEqual(self.command._sitting_out("aqar", Property), {})


# ── ج-12: photos of ended listings ───────────────────────────────────────────

@override_settings(MEDIA_ROOT=MEDIA)
class EndedPhotosTests(TestCase):
    def listing(self, external_id, ended_days_ago, **fields):
        ended = timezone.now() - timedelta(days=ended_days_ago) if ended_days_ago is not None else None
        prop = make_property(external_id, is_active=ended is None, source_ended_at=ended, **fields)
        image = PropertyImage(property=prop)
        image.image.save(f"ended_{external_id}.jpg", ContentFile(b"x" * 2048), save=True)
        return prop, image.image.path

    def run_command(self, **options):
        out = StringIO()
        call_command("clean_ended_photos", stdout=out, **options)
        return out.getvalue()

    def setUp(self):
        self.old, self.old_file = self.listing("1", 120)
        self.recent, self.recent_file = self.listing("2", 40)
        self.live, self.live_file = self.listing("3", None)
        self.ours, self.ours_file = self.listing("4", 120, is_agency_property=True)
        self.sent, self.sent_file = self.listing("5", 120)
        PropertyMatch.objects.create(request=make_request(), property=self.sent, match_score=80, is_sent_to_customer=True)
        self.files = (self.old_file, self.recent_file, self.live_file, self.ours_file, self.sent_file)

    def test_without_the_flag_it_only_says_how_much_they_take(self):
        output = self.run_command()
        self.assertIn("إعلانات منتهية منذ 90 يومًا أو أكثر: 1 | صورها: 1", output)
        self.assertIn("لم يُحذف شيء", output)
        self.assertTrue(all(os.path.exists(path) for path in self.files))
        self.assertEqual(PropertyImage.objects.count(), 5)

    def test_with_the_flag_only_long_ended_unsent_source_listings_lose_their_photos(self):
        output = self.run_command(delete=True)
        self.assertIn("حُذفت: 1", output)
        self.assertFalse(os.path.exists(self.old_file))
        self.assertTrue(all(os.path.exists(path) for path in self.files[1:]))
        self.assertEqual(Property.objects.get(pk=self.old.pk).image_count, 0)

    def test_the_age_can_be_set_and_never_below_a_month(self):
        self.assertIn("أو أكثر: 2 | صورها: 2", self.run_command(days=30))
        with self.assertRaises(CommandError):
            self.run_command(days=7, delete=True)
        self.assertTrue(os.path.exists(self.recent_file))

    def test_it_is_not_part_of_any_schedule(self):
        self.assertNotIn("clean_ended_photos", sync_runner.ALL_COMMANDS.values())
        self.assertEqual(clean_ended_photos.DEFAULT_DAYS, 90)


# ── ج-14, ب-6, ص-11: the licence paragraph of a Haraj advert ─────────────────

LICENCE = """شقة للإيجار بحي الملك فيصل
نسعد بتواصلكم.

معلومات العقار حسب الرخصة
غرض الإعلان: إيجار
سعر الوحدة: 38000
نوع العقار: شقة
عمر العقار: ثلاث سنوات
مساحة العقار: 135.5
واجهة العقار: شرقية
عدد الغرف: 3
رقم المخطط: 1176
رقم القطعة: لا يوجد
عرض الشارع: 20
استخدامات العقار: لا يوجد
الضمانات ومدتها: -

 صاحب الترخيص : مؤسسة للعقارات
-----
الضمانات و مدتها: لايوجد

وصف موقع العقار حسب الصك
المدينة: الرياض
الحي: الملك فيصل
موقع العقار على الخريطة:
https://maps.google.com/?q=24.769241,46.775992
"""


def licence_with(**lines):
    text = LICENCE
    for label, value in lines.items():
        start = text.index(label + ":")
        text = text[:start] + f"{label}: {value}" + text[text.index("\n", start):]
    return text


def haraj_post(body, title="شقة للإيجار", tags=("حراج العقار", "شقق للايجار"), neighbourhood="حي الملك فيصل"):
    return {
        "id": 77, "title": title, "postDate": 1795000000, "authorUsername": "seller", "URL": "1177/شقة/",
        "bodyTEXT": body, "city": "الرياض", "geoNeighborhood": neighbourhood, "tags": list(tags),
    }


class HarajLicenceTests(SimpleTestCase):
    def test_what_the_licence_says_is_read(self):
        self.assertEqual(haraj.licence_details(LICENCE), {
            "purpose": "للإيجار", "price": 38000, "kind": "شقة", "age": "3 سنة", "area": 135.5, "facade": "شرقية",
            "rooms": 3, "plan_number": "1176", "street_width": 20, "district": "الملك فيصل",
            "location_url": "https://www.google.com/maps?q=24.769241,46.775992",
        })

    def test_a_post_without_the_paragraph_gives_nothing(self):
        for text in ("شقة 3 غرف\nالسعر: 38000", "", None):
            self.assertEqual(haraj.licence_details(text), {})

    def test_what_the_licence_leaves_empty_is_left_out(self):
        details = haraj.licence_details(licence_with(**{"واجهة العقار": "-", "عدد الغرف": "لا يوجد", "عرض الشارع": "لا يوجد", "عمر العقار": "-"}))
        self.assertTrue({"facade", "rooms", "street_width", "age"}.isdisjoint(details))

    def test_an_english_licence_is_read_into_the_platform_s_own_words(self):
        details = haraj.licence_details(licence_with(**{
            "غرض الإعلان": "Rent", "نوع العقار": "Apartment", "عمر العقار": "Two Year", "واجهة العقار": "Southern - Eastern",
        }))
        self.assertEqual(
            (details["purpose"], details["kind"], details["age"], details["facade"]),
            ("للإيجار", "شقة", "2 سنة", "جنوبية - شرقية"),
        )
        self.assertNotIn("facade", haraj.licence_details(licence_with(**{"واجهة العقار": "Corner plot"})))

    def test_ages_are_kept_as_matching_reads_them(self):
        for said, kept in (("جديد", "جديد"), ("اقل من سنة", "جديد"), ("سنة", "1 سنة"), ("اكثر من عشر سنوات", "11 سنة"), ("New", "جديد")):
            self.assertEqual(haraj.licence_details(licence_with(**{"عمر العقار": said}))["age"], kept, said)

    def test_a_studio_and_the_other_kinds_are_named_as_elsewhere(self):
        for said, kept in (("شقَّة صغيرة (استوديو)", "استوديو"), ("ارض", "أرض"), ("إستراحة", "استراحة"), ("مصنع", "مصنع"), ("Villa", "فيلا")):
            self.assertEqual(haraj.licence_details(licence_with(**{"نوع العقار": said}))["kind"], kept, said)

    def test_a_post_with_no_price_or_area_in_its_title_takes_them_from_the_licence(self):
        fields = haraj.listing_fields(haraj_post(LICENCE))
        self.assertEqual(
            (fields["price_display"], fields["area"], fields["rooms"], fields["street_width"], fields["facade"], fields["age"], fields["plan_number"]),
            ("38,000", 135.5, 3, 20, "شرقية", "3 سنة", "1176"),
        )
        self.assertEqual((fields["property_type"], fields["district"]), ("شقة", "الملك فيصل"))
        self.assertIn("maps?q=24.769241", fields["location_url"])

    def test_the_title_s_own_price_stands_and_the_licence_s_area_stands_over_a_guess(self):
        fields = haraj.listing_fields(haraj_post(LICENCE, title="شقة للإيجار 40 الف على شارع 20 متر"))
        self.assertEqual((fields["price_display"], fields["area"]), ("40,000", 135.5))

    def test_a_flat_advertised_on_its_building_s_licence_keeps_the_building_s_size_out(self):
        fields = haraj.listing_fields(haraj_post(licence_with(**{"نوع العقار": "عمارة", "مساحة العقار": "900", "عدد الغرف": "42"})))
        self.assertEqual((fields["property_type"], fields["area"], fields["rooms"], fields["price_display"]), ("شقة", None, None, "38,000"))
        # A flat licensed as a flat with a plot's area is the same slip.
        self.assertIsNone(haraj.listing_fields(haraj_post(licence_with(**{"مساحة العقار": "990"})))["area"])

    def test_a_sale_price_too_low_to_be_one_is_left_out(self):
        land = licence_with(**{"غرض الإعلان": "بيع", "نوع العقار": "ارض", "سعر الوحدة": "258", "مساحة العقار": "1867"})
        fields = haraj.listing_fields(haraj_post(land, title="أرض للبيع", tags=("اراضي للبيع",)))
        self.assertEqual((fields["price_display"], fields["area"]), ("0", 1867))

    def test_a_post_filed_under_no_kind_is_saved_as_what_its_licence_says(self):
        fields = haraj.listing_fields(haraj_post(LICENCE, tags=("حراج العقار",)))
        self.assertEqual((fields["property_type"], fields["purpose"]), ("شقة", "للإيجار"))
        self.assertIsNone(haraj.listing_fields(haraj_post("بلا رخصة", tags=("حراج العقار",))))

    def test_the_licence_s_district_fills_in_only_when_haraj_names_none(self):
        self.assertEqual(haraj.listing_fields(haraj_post(LICENCE, neighbourhood="حي العليا"))["district"], "العليا")
        self.assertEqual(haraj.listing_fields(haraj_post(LICENCE, neighbourhood=""))["district"], "الملك فيصل")

    def test_a_post_without_a_licence_leaves_the_licence_s_fields_alone(self):
        fields = haraj.listing_fields(haraj_post("شقة 4 غرف"))
        self.assertTrue({"street_width", "facade", "age", "plan_number", "location_url"}.isdisjoint(fields))


class HarajBackfillTests(TestCase):
    def stored(self, number, **fields):
        return make_property(
            f"haraj-{number}", property_type="شقة", purpose="للإيجار", price_display="0", area=None,
            description=f"شقة للإيجار\n{LICENCE}", **fields,
        )

    def run_command(self, **options):
        out = StringIO()
        call_command("backfill_haraj_details", stdout=out, **options)
        return out.getvalue()

    def test_without_apply_it_changes_nothing_and_says_what_it_would_fill(self):
        listing = self.stored(1)
        output = self.run_command()
        self.assertIn("ستُملأ", output)
        self.assertIn("السعر: 1", output)
        listing.refresh_from_db()
        self.assertEqual((listing.price_display, listing.area, listing.facade), ("0", None, None))

    def test_with_apply_empty_fields_are_filled_and_the_listing_is_matched_again(self):
        listing = self.stored(1)
        matched(listing)
        self.assertIn("مُلئت: 1", self.run_command(apply=True))
        listing.refresh_from_db()
        self.assertEqual(
            (listing.price_display, listing.price_value, listing.area, listing.rooms, listing.street_width, listing.facade, listing.age, listing.plan_number),
            ("38,000", 38000, Decimal("135.50"), 3, 20, "شرقية", "3 سنة", "1176"),
        )
        self.assertIsNone(listing.matched_at)

    def test_a_field_that_holds_a_value_or_that_staff_corrected_is_never_overwritten(self):
        priced = self.stored(1, rooms=5)
        Property.objects.filter(pk=priced.pk).update(price_display="45,000", price_value=45000)
        edited = self.stored(2, staff_edited_fields=["area", "facade"])
        self.run_command(apply=True)
        priced.refresh_from_db(), edited.refresh_from_db()
        self.assertEqual((priced.price_display, priced.rooms, priced.area), ("45,000", 5, Decimal("135.50")))
        self.assertEqual((edited.area, edited.facade, edited.price_display), (None, None, "38,000"))

    def test_other_sources_ended_listings_and_plain_posts_are_left_alone(self):
        ended = self.stored(1, is_active=False)
        other = make_property("6000001", price_display="0", description=LICENCE)
        plain = make_property("haraj-3", price_display="0", description="شقة بلا رخصة")
        self.assertIn("ستُملأ (تجربة، أضف --apply للكتابة): 0", self.run_command())
        self.run_command(apply=True)
        for listing in (ended, other, plain):
            self.assertEqual(Property.objects.get(pk=listing.pk).price_display, "0")
        self.assertEqual(set(missing_fields(ended)) & {"price_display", "area"}, {"price_display", "area"})
        self.run_command(apply=True, all=True)
        self.assertEqual(Property.objects.get(pk=ended.pk).price_display, "38,000")


# ── ج-16: DealApp's daily limit counts asks, not numbers ─────────────────────

def reply(status, data=None, error=None):
    response = mock.Mock(status_code=status)
    response.json.return_value = {"error": error} if error else {"data": data}
    return response


CONTACT_PAGE = reply(200, {"status": "ACTIVE", "notificationMethods": ["CHAT", "WHATSAPP"]})


class DealappAskCountTests(TestCase):
    def fill(self, replies, **settings):
        asked = mock.Mock(side_effect=replies)
        out = StringIO()
        with mock.patch.object(httpx.Client, "request", asked), mock.patch.object(fill_customer_phones.time, "sleep"), \
                self.settings(DEALAPP_TOKEN="t", DEALAPP_PULL_PHONES=True, **settings):
            try:
                call_command("fill_customer_phones", stdout=out)
            except CommandError as error:
                return out.getvalue() + str(error), asked
        return out.getvalue(), asked

    def test_which_answers_mean_dealapp_took_the_contact(self):
        under_review = reply(400, error={"code": "error.user.underReview"})
        for response, taken in ((reply(200, {"phone": "0"}), True), (reply(400), True), (reply(404), True), (reply(500), False),
                                (reply(429), False), (reply(403), False), (under_review, False), (None, False)):
            self.assertEqual(counts_as_ask(response), taken, getattr(response, "status_code", None))

    def test_an_ask_that_brought_no_number_is_counted_and_not_repeated(self):
        request_obj = make_request(1)
        output, _ = self.fill([CONTACT_PAGE, reply(200, {"phone": "0"})])
        self.assertIn("سُئل ولم يرجع رقم 1", output)
        request_obj.refresh_from_db()
        self.assertIsNotNone(request_obj.phone_asked_at)
        self.assertEqual(pulled_today().count(), 1)
        self.assertEqual(fill_customer_phones.customers_to_fill(), [])

    def test_the_daily_limit_is_used_up_by_asks_that_brought_nothing(self):
        make_request(1), make_request(2), make_request(3)
        output, asked = self.fill(
            [CONTACT_PAGE, reply(200, {"phone": "0"}), CONTACT_PAGE, reply(200, {"phone": "0"})], DEALAPP_PHONE_DAILY_LIMIT=2,
        )
        self.assertEqual(asked.call_count, 4)
        output, asked = self.fill([CONTACT_PAGE, reply(200, {"phone": "0562354842"})], DEALAPP_PHONE_DAILY_LIMIT=2)
        asked.assert_not_called()
        self.assertIn("المتاح الآن: 0", output)

    def test_a_number_that_is_another_customer_s_counts_as_an_ask_too(self):
        Customer.objects.create(name="آخر", phone="0562354842", external_id="f" * 24)
        request_obj = make_request(1)
        self.fill([CONTACT_PAGE, reply(200, {"phone": "0562354842"})])
        self.assertEqual(list(pulled_today()), [request_obj.customer])
        self.assertIsNone(Customer.objects.get(pk=request_obj.customer_id).phone)

    def test_a_request_read_without_asking_uses_none_of_the_limit(self):
        make_request(1)
        self.fill([reply(200, {"status": "ACTIVE", "notificationMethods": ["CHAT"]})])
        self.assertEqual(pulled_today().count(), 0)

    def test_an_answer_that_never_came_is_neither_counted_nor_remembered(self):
        request_obj = make_request(1)
        self.fill([CONTACT_PAGE, reply(500)])
        request_obj.refresh_from_db()
        self.assertIsNone(request_obj.phone_asked_at)
        self.assertEqual(pulled_today().count(), 0)

    def test_recording_an_ask_leaves_a_customer_who_has_a_number_alone(self):
        known = Customer.objects.create(name="له رقم", phone="0500000009", external_id="e" * 24)
        request_obj = make_request(1, customer=known)
        record_ask(request_obj.external_id)
        known.refresh_from_db()
        self.assertIsNone(known.phone_pulled_at)

    @override_settings(DEALAPP_TOKEN="t")
    def test_the_employee_s_button_records_its_ask_too(self):
        request_obj = make_request(1)
        page = mock.Mock(status_code=200)
        page.json.return_value = {"data": {"status": "ACTIVE", "notificationMethods": ["CALL_PHONE"]}}
        empty = mock.Mock(status_code=200)
        empty.json.return_value = {"data": {"phone": "0"}}
        with mock.patch.object(httpx.Client, "get", return_value=page), mock.patch.object(httpx.Client, "patch", return_value=empty):
            self.assertEqual(dealapp_phones.pull_request_phone(request_obj.external_id), (None, "لم يُعِد ديل أب رقمًا صالحًا"))
        self.assertEqual(pulled_today().count(), 1)
        self.assertIsNotNone(PropertyRequest.objects.get(pk=request_obj.pk).phone_asked_at)

    def test_the_sync_page_tells_asks_from_numbers(self):
        got = make_request(1, link="https://dealapp.sa/ar/request-details/x")
        Customer.objects.filter(pk=got.customer_id).update(phone="+966500000001", phone_pulled_at=timezone.now())
        record_ask(make_request(2, link="https://dealapp.sa/ar/request-details/y").external_id)
        make_request(3, link="https://dealapp.sa/ar/request-details/z")
        dealapp = phone_pull_statuses()[0]
        self.assertEqual((dealapp["used"], dealapp["found"], dealapp["waiting"]), (2, 1, 1))


# ── ج-17: a Haraj post that is gone is not opened again every hour ───────────

def gone():
    error = haraj_web.ContactFailed(haraj_web.POST_GONE)
    error.unavailable = True
    return error


class HarajGonePostTests(TestCase):
    def setUp(self):
        wait = mock.patch.object(pull_haraj_phones.Command, "WAIT_SECONDS", (0, 0))
        wait.start()
        self.addCleanup(wait.stop)

    def request(self, number):
        customer = Customer.objects.create(name=f"c{number}", external_id=f"haraj-9{number}")
        return make_request(number, customer=customer, external_id=f"haraj-{number}")

    def test_a_gone_post_is_recorded_so_the_hourly_pass_leaves_it(self):
        self.request(21)
        with mock.patch.object(haraj_phones, "contact_number", side_effect=gone()):
            self.assertEqual(haraj_phones.pull_post_phone("haraj-21"), (None, haraj_web.POST_GONE))
        press = HarajContactPress.objects.get(external_id="haraj-21")
        self.assertFalse(press.found)
        self.assertEqual(haraj_phones.waiting_posts(5), [])

    def test_a_window_that_could_not_open_the_post_records_nothing(self):
        self.request(21)
        with mock.patch.object(haraj_phones, "contact_number", side_effect=haraj_web.ContactFailed("تعذر تشغيل نافذة حراج")):
            haraj_phones.pull_post_phone("haraj-21")
        self.assertEqual(HarajContactPress.objects.count(), 0)
        self.assertEqual(len(haraj_phones.waiting_posts(5)), 1)

    def test_post_after_post_gone_is_the_window_failing_so_none_of_them_is_given_up(self):
        for number in (21, 22, 23, 24):
            self.request(number)
        with mock.patch.object(haraj_phones, "contact_number", side_effect=gone()) as asked, \
                self.assertRaisesMessage(CommandError, "توقف بعد 3 محاولات فاشلة متتالية"):
            call_command("pull_haraj_phones", stdout=StringIO())
        self.assertEqual(asked.call_count, 3)
        self.assertEqual(HarajContactPress.objects.count(), 0)

    def test_one_gone_post_among_good_ones_stays_recorded(self):
        for number in (21, 22, 23):
            self.request(number)
        out = StringIO()
        with mock.patch.object(haraj_phones, "contact_number", side_effect=["0562354841", gone(), "0562354843"]):
            call_command("pull_haraj_phones", stdout=out)
        self.assertIn("أرقام حراج: سُحب 2، لم يرجع 1", out.getvalue())
        self.assertEqual(HarajContactPress.objects.filter(found=False).count(), 1)


# ── ج-18, ج-19, ت-4: the WhatsApp window ─────────────────────────────────────

class FakeLocator:
    def __init__(self, visible=False, count=0):
        self.visible, self.total = visible, count
        self.first = self.last = self

    def is_visible(self):
        return self.visible

    def count(self):
        return self.total

    def click(self):
        pass


class FakePage:
    """A WhatsApp Web page that opens the chat at once and sends on the first Enter."""

    def __init__(self, url="about:blank", showing_code=False):
        self.url, self.showing_code = url, showing_code
        self.opened, self.sent = [], 0
        self.keyboard = mock.Mock()
        self.keyboard.press.side_effect = self._press

    def _press(self, key):
        if key == "Enter":
            self.sent += 1

    def goto(self, url, **options):
        self.opened.append(url)
        self.url = url

    def locator(self, selector):
        if selector == "canvas":
            return FakeLocator(visible=self.showing_code)
        if selector == whatsapp_web.COMPOSER:
            return FakeLocator(visible=not self.showing_code)
        return FakeLocator()

    def evaluate(self, script):
        return f"message-{self.sent}" if script == whatsapp_web.LAST_SENT else ""

    def wait_for_timeout(self, milliseconds):
        pass


class WhatsappLogTests(SimpleTestCase):
    def test_a_number_is_logged_by_its_last_three_digits_only(self):
        self.assertEqual(whatsapp_web.masked("+966501234567"), "…567")
        self.assertEqual(whatsapp_web.masked(None), "…")

    def test_a_browser_error_is_logged_without_the_address_it_quotes(self):
        error = RuntimeError(
            "Page.goto: Timeout 60000ms exceeded.\nCall log:\n  - navigating to "
            '"https://web.whatsapp.com/send?phone=966501234567&text=%D8%A7%D9%84%D8%B3%D9%84%D8%A7%D9%85", waiting'
        )
        one_line = RuntimeError("net::ERR_ABORTED at https://web.whatsapp.com/send?phone=966501234567&text=hello%20there now")
        for failure in (error, one_line):
            safe = whatsapp_web.safe_error(failure)
            self.assertTrue(safe.startswith("RuntimeError: "))
            for secret in ("966501234567", "hello", "%D8", "send?"):
                self.assertNotIn(secret, safe)
        self.assertEqual(whatsapp_web.safe_error(ValueError("رقم 966501234567 مرفوض")), "ValueError: رقم …567 مرفوض")

    def test_the_log_lines_of_a_send_hold_neither_the_number_nor_the_text(self):
        with mock.patch.object(whatsapp_web.log, "info") as logged:
            whatsapp_web._send(FakePage(), "+966501234567", "نص الرسالة السري", [], [])
        lines = " ".join(call.args[0] % call.args[1:] for call in logged.call_args_list)
        self.assertIn("…567", lines)
        self.assertNotIn("966501234", lines)
        self.assertNotIn("السري", lines)

    def test_the_tests_do_not_open_the_live_log_file(self):
        self.assertEqual(whatsapp_web.log.handlers, [])


class WhatsappSendTests(SimpleTestCase):
    def setUp(self):
        state = dict(whatsapp_web._link)
        self.addCleanup(whatsapp_web._link.update, state)

    def test_an_unlinked_window_is_told_apart_before_any_chat_is_opened(self):
        page = FakePage(url="https://web.whatsapp.com/", showing_code=True)
        with self.assertRaises(whatsapp_web.NotLinked):
            whatsapp_web._send(page, "+966501234567", "نص", [], [])
        # The address that holds the customer's number was never given to the window.
        self.assertEqual((page.opened, page.sent), ([], 0))

    def test_the_last_known_state_of_the_window_is_kept_for_whoever_asks(self):
        whatsapp_web._link.update(state=whatsapp_web.UNKNOWN, checked_at=None)
        self.assertEqual(whatsapp_web.link_status()["state"], "unknown")
        whatsapp_web._send(FakePage(), "+966501234567", "نص", [], [])
        status = whatsapp_web.link_status()
        self.assertEqual(status["state"], "linked")
        self.assertIsNotNone(status["checked_at"])

    def test_text_that_went_out_before_the_photos_failed_is_said_apart_from_a_failed_send(self):
        page = FakePage()
        for failure in (whatsapp_web.SendFailed("الرسالة خرجت لكن الصور بقيت في المعاينة."), RuntimeError("clipboard")):
            with mock.patch.object(whatsapp_web, "copy_photos", side_effect=failure), \
                    self.assertRaises(whatsapp_web.TextOnlySent) as raised:
                whatsapp_web._send(page, "+966501234567", "نص", ["photo"], [])
            self.assertTrue(raised.exception.text_sent)
            self.assertIsInstance(raised.exception, whatsapp_web.SendFailed)
            self.assertIn("الرسالة خرجت", str(raised.exception))
        self.assertEqual(page.sent, 2)

    def test_a_send_that_never_put_the_text_out_stays_a_plain_failure(self):
        page = FakePage()
        page.keyboard.press.side_effect = None  # Enter changes nothing: the message never shows as sent.
        with self.assertRaises(whatsapp_web.SendFailed) as raised:
            whatsapp_web._send(page, "+966501234567", "نص", ["photo"], [])
        self.assertNotIsInstance(raised.exception, whatsapp_web.TextOnlySent)

    def test_the_photos_alone_can_be_sent_after_the_text_already_went(self):
        page = FakePage()
        with mock.patch.object(whatsapp_web, "copy_photos", return_value=2), \
                mock.patch.object(whatsapp_web, "_send_pasted_files") as pasted:
            self.assertEqual(whatsapp_web._send(page, "+966501234567", "", ["a", "b"], []), 2)
        pasted.assert_called_once()
        self.assertEqual(page.sent, 0)
        self.assertTrue(page.opened[0].endswith("&text="))

    def test_a_press_still_waiting_its_turn_when_its_wait_ends_is_called_off(self):
        waiting = Future()
        with mock.patch.object(whatsapp_web._window, "submit", return_value=waiting), mock.patch.object(whatsapp_web, "JOB_SECONDS", 0.01):
            with self.assertRaises(whatsapp_web.SendFailed) as raised:
                whatsapp_web.send_now("+966501234567", "نص")
        self.assertNotIsInstance(raised.exception, whatsapp_web.StillSending)
        # The window's thread finds it called off and never sends it.
        self.assertFalse(waiting.set_running_or_notify_cancel())

    def test_a_send_still_under_way_reports_how_it_ended_when_it_ends(self):
        running, late = Future(), []
        running.set_running_or_notify_cancel()
        with mock.patch.object(whatsapp_web._window, "submit", return_value=running), mock.patch.object(whatsapp_web, "JOB_SECONDS", 0.01):
            with self.assertRaises(whatsapp_web.StillSending):
                whatsapp_web.send_now("+966501234567", "نص", on_late_result=lambda files, error: late.append((files, error)))
        running.set_result(3)
        self.assertEqual(late, [(3, None)])


# ── ج-20: a photo the reader could not read ──────────────────────────────────

@override_settings(MEDIA_ROOT=MEDIA, IMAGE_CLEANING_ENABLED=True, IMAGE_CLEANING_PER_HOUR=50)
class UnreadablePhotoTests(TestCase):
    def photo(self, status=PropertyImage.UNCHECKED):
        from PIL import Image
        import io

        buffer = io.BytesIO()
        Image.new("RGB", (400, 600), (200, 180, 160)).save(buffer, "JPEG")
        image = PropertyImage(property=self.prop, clean_status=status)
        image.image.save("room.jpg", ContentFile(buffer.getvalue()), save=True)
        return image

    def setUp(self):
        self.prop = make_property("x1")

    def test_a_photo_the_reader_failed_on_is_read_once_more_by_itself(self):
        first, second = self.photo(), self.photo()
        readings = iter([[[], None], [[]]])
        with mock.patch.object(image_cleaning, "read_photos", side_effect=lambda paths, workers=1: next(readings)) as read:
            image_cleaning.check_images([first, second])
        self.assertEqual(read.call_count, 2)
        self.assertEqual(read.call_args_list[1].args[0], [second.image.path])
        self.assertEqual(PropertyImage.objects.get(pk=second.pk).clean_status, PropertyImage.CLEAN)

    def test_a_photo_that_fails_twice_is_recorded_unreadable(self):
        image = self.photo()
        with mock.patch.object(image_cleaning, "read_photos", side_effect=lambda paths, workers=1: [None]):
            image_cleaning.check_images([image])
        self.assertEqual(PropertyImage.objects.get(pk=image.pk).clean_status, PropertyImage.UNREADABLE)

    def test_an_unreadable_photo_is_not_sent_to_a_customer(self):
        good, unreadable = self.photo(PropertyImage.CLEAN), self.photo(PropertyImage.UNREADABLE)
        self.assertEqual(image_cleaning.ready_to_share([good, unreadable]), [good])

    def test_the_ones_already_marked_unreadable_can_be_read_again_by_hand(self):
        stuck, fresh = self.photo(PropertyImage.UNREADABLE), self.photo()
        out = StringIO()
        with mock.patch.object(image_cleaning, "read_photos", side_effect=lambda paths, workers=1: [[] for _ in paths]):
            call_command("clean_images", stdout=out, retry_unreadable=True)
        self.assertEqual(PropertyImage.objects.get(pk=stuck.pk).clean_status, PropertyImage.CLEAN)
        self.assertEqual(PropertyImage.objects.get(pk=fresh.pk).clean_status, PropertyImage.UNCHECKED)


# ── سق-1, سق-2: the Authority's figures ──────────────────────────────────────

class IndicatorPricesSafetyTests(TestCase):
    DISTRICTS = ["الياسمين", "الملقا"]

    def setUp(self):
        from listings import market_prices
        from listings.test_market_prices import asked, chart_row, city_line, page

        market_prices.forget()
        self.addCleanup(market_prices.forget)
        self.asked, self.chart_row, self.city_line, self.page = asked, chart_row, city_line, page
        SyncCity.objects.update(is_selected=False)
        self.city = SyncCity.objects.update_or_create(name="الرياض", defaults={"is_selected": True})[0]
        self.urls = []

    def full(self, url):
        request = httpx.Request("GET", url)
        chosen = self.asked(url)
        if chosen is None:
            return httpx.Response(200, text=self.page(self.DISTRICTS), request=request)
        districts, unit_type = chosen
        rows = [self.city_line(unit_type)] + [self.chart_row(name, unit_type) for name in districts]
        return httpx.Response(200, text=self.page(self.DISTRICTS, rows), request=request)

    def changed_shape(self, url):
        """The pages still come and list the districts, and the figures are no longer in them."""
        return httpx.Response(200, text=self.page(self.DISTRICTS), request=httpx.Request("GET", url))

    def run_sync(self, answer, **options):
        def get(client, url):
            self.urls.append(str(url))
            return answer(url)

        out = StringIO()
        with mock.patch.object(httpx.Client, "get", get), mock.patch.object(sync_indicator_prices.time, "sleep"):
            try:
                call_command("sync_indicator_prices", stdout=out, **options)
            except CommandError as error:
                return out.getvalue() + str(error)
        return out.getvalue()

    def progress(self):
        return SyncProgress.objects.get(task="indicator_prices", city=self.city)

    def test_pages_with_no_readable_figures_remove_nothing_and_fail_the_run(self):
        self.run_sync(self.full)
        stored = DistrictQuarterPrice.objects.count()
        self.assertEqual(stored, len(self.DISTRICTS) * len(UNIT_TYPES))
        output = self.run_sync(self.changed_shape, force=True)
        self.assertIn("بلا أرقام مقروءة", output)
        self.assertIn("بقيت الأرقام المخزَّنة", output)
        self.assertEqual(DistrictQuarterPrice.objects.count(), stored)

    def test_a_first_pull_that_reads_nothing_is_not_recorded_as_done(self):
        self.assertIn("بلا أرقام مقروءة", self.run_sync(self.changed_shape))
        self.assertIsNone(self.progress().last_full_scan_at)

    def test_a_page_that_lost_most_of_its_figures_keeps_the_stored_ones(self):
        self.run_sync(self.full)

        def one_kind_empty(url):
            chosen = self.asked(url)
            return self.changed_shape(url) if chosen and chosen[1] == UNIT_TYPES[0] else self.full(url)

        self.assertIn("1 صفحة رجعت بلا أرقام مقروءة", self.run_sync(one_kind_empty, force=True))
        self.assertEqual(DistrictQuarterPrice.objects.filter(unit_type=UNIT_TYPES[0]).count(), len(self.DISTRICTS))

    def test_a_refusal_is_not_tried_again_with_every_hourly_cycle(self):
        refuse = lambda url: httpx.Response(429, request=httpx.Request("GET", url))  # noqa: E731
        self.assertIn("HTTP 429", self.run_sync(refuse))
        asked_once = len(self.urls)
        wait_until = self.progress().checkpoint
        self.assertGreater(wait_until, timezone.now() + sync_indicator_prices.REFUSED_WAIT - timedelta(minutes=5))
        self.assertIn("المحاولة التالية بعد", self.run_sync(refuse))
        self.assertEqual(len(self.urls), asked_once)
        # Once the wait is over the city is asked again, and --force never waits.
        SyncProgress.objects.update(checkpoint=timezone.now() - timedelta(minutes=1))
        self.run_sync(refuse)
        self.assertEqual(len(self.urls), asked_once + 1)
        self.run_sync(refuse, force=True)
        self.assertEqual(len(self.urls), asked_once + 2)

    def test_a_site_that_does_not_answer_is_left_for_a_day_and_a_good_pull_clears_the_wait(self):
        def down(url):
            raise httpx.ConnectTimeout("slow", request=httpx.Request("GET", url))

        self.assertIn("لا تجيب", self.run_sync(down))
        wait = self.progress().checkpoint - timezone.now()
        self.assertTrue(timedelta(hours=23) < wait <= sync_indicator_prices.NO_ANSWER_WAIT)
        self.assertIn("اكتمل", self.run_sync(self.full, force=True))
        self.assertIsNone(self.progress().checkpoint)

    def test_a_pull_left_unfinished_waits_too(self):
        def one_page_down(url):
            chosen = self.asked(url)
            if chosen and chosen[1] == UNIT_TYPES[-1]:
                return httpx.Response(503, request=httpx.Request("GET", url))
            return self.full(url)

        self.assertIn("صفحات بلا إجابة: 1", self.run_sync(one_page_down))
        self.assertIsNotNone(self.progress().checkpoint)
        self.assertIsNone(self.progress().last_full_scan_at)


# ── ف-10, ف-11: the database's size ──────────────────────────────────────────

class MaintainDatabaseTests(TestCase):
    def run_command(self, **options):
        out = StringIO()
        with mock.patch.object(maintain_database.Command, "_run") as ran, \
                mock.patch.object(maintain_database, "manual_snapshots", return_value=[]):
            call_command("maintain_database", stdout=out, **options)
        return out.getvalue(), [call.args[0] for call in ran.call_args_list]

    def test_by_default_it_only_reports(self):
        listing = make_property("1")
        PropertyMatch.objects.update_or_create(request=make_request(), property=listing, defaults={"match_score": 10})
        output, ran = self.run_command()
        self.assertEqual(ran, [])
        self.assertIn("فارغ داخل الملف", output)
        self.assertIn("التوافقات المخزّنة: 1 | تحت حد الظهور (60) ولم تُرسل: 1", output)
        self.assertIn("لم يتغيّر شيء", output)

    def test_each_job_runs_only_when_asked_for(self):
        self.assertEqual(self.run_command(checkpoint=True)[1], ["PRAGMA wal_checkpoint(TRUNCATE)"])
        self.assertEqual(self.run_command(vacuum=True)[1], ["VACUUM"])
        self.assertEqual(self.run_command(checkpoint=True, vacuum=True)[1], ["PRAGMA wal_checkpoint(TRUNCATE)", "VACUUM"])

    def test_snapshots_taken_by_hand_are_listed_and_never_removed(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        for name in ("db-before-fix-2026-11-28.sqlite3", "db_before_merge", "db.sqlite3", "notes.txt"):
            (folder / name).write_bytes(b"x" * 10)
        old = time.time() - 40 * 86400
        os.utime(folder / "db_before_merge", (old, old))
        found = maintain_database.manual_snapshots([folder, folder / "missing"])
        self.assertEqual([(path.name, size, days) for path, size, days in found], [("db_before_merge", 10, 40), ("db-before-fix-2026-11-28.sqlite3", 10, 0)])
        self.assertEqual(len(list(folder.iterdir())), 4)

    def test_it_is_not_part_of_any_schedule(self):
        self.assertNotIn("maintain_database", sync_runner.ALL_COMMANDS.values())
