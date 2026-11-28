"""Tests for the second wave of fixes from the platform review of 2026-11-28
(docs/platform-review-2026-11-28.md): the API the pages were promised, and the seams the first
wave's five areas left between them. Each class names the items it covers."""
import asyncio
from datetime import datetime, timedelta, timezone as dt_timezone
from io import StringIO
from pathlib import Path
from unittest import mock

import httpx
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management import call_command
from django.db import connection
from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from Rehlet_Elezz.test_runner import NetworkBlocked
from listings import background, haraj_phones, matcher, source_keys, sync_runner, whatsapp_web
from listings.api import match_filters, views
from listings.customers import seeker_kind
from listings.management.commands import sync_haraj, sync_requests
from listings.management.commands.check_listings import Command as CheckCommand
from listings.management.commands.fill_customer_phones import customers_to_fill
from listings.models import (
    Customer, HarajContactPress, Inquiry, Property, PropertyImage, PropertyMatch, PropertyRequest, SyncCity,
    SyncState, parse_price_value,
)
from listings.phone_pulls import phone_pull_statuses
from listings.phones import pulled_today
from listings.test_haraj_sync import post as haraj_post
from listings.test_request_phones import reply, request_item
from listings.test_review_api import ARABIC, PublicCase, StaffCase, make_property, make_request
from listings.whatsapp_web import NotLinked, SendFailed, StillSending, TextOnlySent

SEND = "listings.api.views.send_now"
EMOJI = "[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]"
A_REQUEST = {
    "request_type": "إيجار", "property_category": "شقق وغرف", "property_type": "شقة", "city": "الرياض",
    "district": "الملقا", "customer_name": "زائر", "customer_phone": "0500000061",
}


def add_photo(listing, status=""):
    """A photo row with no file behind it; the listing's counts follow as they do for a real one."""
    return listing.images.create(image=f"properties/images/{status or 'new'}-{listing.pk}.jpg", clean_status=status)


def linked_to(holder_phone="0500000090", **fields):
    """A customer with no number of their own who is the same person as another account that has one."""
    holder = Customer.objects.create(name="صاحب الرقم", phone=holder_phone, external_id=f"holder-{holder_phone}")
    return Customer.objects.create(name="مرتبط", same_as=holder, **fields)


# ---------------------------------------------------------------------------
# Part A: the contracts the pages were built against
# ---------------------------------------------------------------------------

class EndedListingTests(PublicCase):
    """Contract 1 (ع-13)"""

    def test_an_ended_listing_says_where_and_what_it_was_and_nothing_else(self):
        owner = Customer.objects.create(name="Owner Name", phone="0511111111")
        prop = make_property(
            "ext-9", is_active=False, owner=owner, advertiser_name="Advertiser Co", advertiser_phone="0522222222",
            link="https://source.example/ad", commission=100,
        )
        response = self.client.get(f"/api/properties/{prop.id}/")
        self.assertEqual(response.status_code, 410)
        self.assertEqual(response.data, {
            "detail": "انتهى هذا الإعلان", "ended": True,
            "city": "الرياض", "district": "الملقا", "property_type": "شقة", "purpose": "للبيع",
        })

    def test_what_the_listing_never_said_is_an_empty_string(self):
        prop = Property.objects.create(title="بلا تفاصيل", is_active=False)
        data = self.client.get(f"/api/properties/{prop.id}/").data
        self.assertEqual((data["city"], data["district"], data["purpose"]), ("", "", ""))

    def test_a_listing_the_staff_deleted_and_one_that_never_was_stay_a_plain_404(self):
        hidden = make_property("1", hidden_by_staff=True)
        for pk in (hidden.id, 999999):
            response = self.client.get(f"/api/properties/{pk}/")
            self.assertEqual(response.status_code, 404, pk)
            self.assertNotIn("ended", response.data)

    def test_a_listing_still_up_is_answered_as_before(self):
        self.assertEqual(self.client.get(f"/api/properties/{make_property('1').id}/").status_code, 200)


class ShownPhotosTests(StaffCase):
    """Contract 2 (ق-8) and ج-20"""

    def setUp(self):
        super().setUp()
        self.prop = make_property("1", image_count=0)
        for status in ("", PropertyImage.CLEAN, PropertyImage.KEPT, PropertyImage.ADVERT, PropertyImage.UNREADABLE):
            add_photo(self.prop, status)
        self.client.force_authenticate(None)

    def _row(self):
        return self.client.get("/api/properties/?source=all").data["results"]

    def test_a_list_row_counts_the_photos_a_visitor_would_see(self):
        (row,) = self._row()
        self.assertEqual(row["photo_count"], 3)
        self.assertEqual(len(self.client.get(f"/api/properties/{self.prop.id}/").data["images"]), 3)
        # The count is the page's own, not the photos on file: those stay the staff's to know.
        self.assertNotIn("image_count", row)
        self.assertNotIn("advert_image_count", row)

    def test_a_photo_nobody_could_read_is_hidden_like_an_advert(self):
        self.prop.refresh_from_db()
        self.assertEqual((self.prop.image_count, self.prop.advert_image_count), (5, 2))
        shown = {image["id"] for image in self.client.get(f"/api/properties/{self.prop.id}/").data["images"]}
        unreadable = self.prop.images.get(clean_status=PropertyImage.UNREADABLE)
        self.assertNotIn(unreadable.id, shown)

    def test_a_listing_left_with_only_unread_photos_is_not_listed_until_staff_show_one(self):
        only = make_property("2", image_count=0)
        photo = add_photo(only, PropertyImage.UNREADABLE)
        self.assertEqual([row["id"] for row in self._row()], [self.prop.id])
        self.client.force_authenticate(self.staff)
        url = f"/api/employee/properties/{only.id}/images/{photo.id}/"
        self.assertEqual(self.client.patch(url, {"use_original": True}, format="json").status_code, 200)
        self.client.force_authenticate(None)
        rows = {row["id"]: row["photo_count"] for row in self._row()}
        self.assertEqual(rows, {self.prop.id: 3, only.id: 1})

    def test_removing_an_unread_photo_takes_it_off_the_count_of_hidden_ones(self):
        self.prop.images.get(clean_status=PropertyImage.UNREADABLE).delete()
        self.prop.refresh_from_db()
        self.assertEqual((self.prop.image_count, self.prop.advert_image_count), (4, 1))

    def test_the_photos_marked_unread_before_this_are_counted_by_the_data_fix(self):
        # As the rows stood before: the photo was marked, and the listing's count knew nothing of it.
        Property.objects.filter(pk=self.prop.pk).update(advert_image_count=1)
        out = StringIO()
        call_command("fix_reviewed_data", "--dry-run", stdout=out)
        self.prop.refresh_from_db()
        self.assertEqual(self.prop.advert_image_count, 1)
        call_command("fix_reviewed_data", stdout=out)
        self.prop.refresh_from_db()
        self.assertEqual(self.prop.advert_image_count, 2)
        self.assertIn("عقارات أُعيد عدّ صورها المخفية: 1", out.getvalue())

    def test_the_staff_still_reach_every_photo(self):
        self.client.force_authenticate(self.staff)
        data = self.client.get(f"/api/employee/properties/{self.prop.id}/").data
        self.assertEqual(len(data["editable_images"]), 5)
        self.assertEqual(len(data["images"]), 3)


class RequestNumberTests(PublicCase):
    """Contract 3 (ط-10)"""

    def test_a_visitors_request_is_answered_with_its_number(self):
        response = self.client.post("/api/property-requests/", A_REQUEST, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["id"], PropertyRequest.objects.get().id)
        self.assertNotIn("customer_phone", response.data)

    def test_so_is_one_sent_while_signed_in(self):
        user = User.objects.create_user("visitor", password="pw12345678")
        self.client.force_authenticate(user)
        response = self.client.post("/api/me/requests/", A_REQUEST, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["id"], PropertyRequest.objects.get(submitted_by=user).id)

    def test_the_number_cannot_be_chosen_by_whoever_sends_it(self):
        response = self.client.post("/api/property-requests/", {**A_REQUEST, "id": 987654}, format="json")
        self.assertNotEqual(response.data["id"], 987654)


class MatchListByNewestTests(StaffCase):
    """Contract 4 (ت-8)"""

    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.first = make_request(phone="0500000071")
        self.second = make_request(phone="0500000072")
        PropertyRequest.objects.filter(pk=self.first.pk).update(
            latest_match_at=now - timedelta(days=3), owner_latest_match_at=now,
        )
        PropertyRequest.objects.filter(pk=self.second.pk).update(
            latest_match_at=now, owner_latest_match_at=now - timedelta(days=3),
        )

    def _order(self, query):
        response = self.client.get(f"/api/employee/matches/?{query}")
        self.assertEqual(response.status_code, 200, query)
        return [row["id"] for row in response.data["matches"]]

    def test_each_list_sorts_by_its_own_newest_match(self):
        self.assertEqual(self._order("sort=-latest"), [self.second.id, self.first.id])
        self.assertEqual(self._order("sort=latest"), [self.first.id, self.second.id])
        self.assertEqual(self._order("kind=owner&sort=-latest"), [self.first.id, self.second.id])
        self.assertEqual(self._order("kind=owner&sort=latest"), [self.second.id, self.first.id])


class RequestStateFieldsTests(StaffCase):
    """Contract 5 (ت-11, خ-8)"""

    def test_a_deleted_request_says_so_on_its_matches_page(self):
        item = make_request()
        self.assertEqual(self.client.delete(f"/api/employee/requests/{item.id}/").status_code, 204)
        shown = self.client.get(f"/api/employee/requests/{item.id}/matches/").data["property_request"]
        self.assertIs(shown["hidden_by_staff"], True)
        self.assertIs(shown["is_active"], False)

    def test_a_request_ended_at_its_source_says_when(self):
        item = make_request("a" * 24)
        ended = timezone.now() - timedelta(days=2)
        PropertyRequest.objects.filter(pk=item.pk).update(is_active=False, source_ended_at=ended)
        shown = self.client.get(f"/api/employee/requests/{item.id}/").data
        self.assertEqual((shown["hidden_by_staff"], shown["is_active"]), (False, False))
        self.assertEqual(datetime.fromisoformat(shown["source_ended_at"]), ended)

    def test_a_request_no_listing_can_ever_match_says_why(self):
        make_request(phone="0500000073", district="كل الأحياء")
        make_request(phone="0500000074", purpose="")
        fine = make_request(phone="0500000075")
        rows = {row["id"]: row for row in self.client.get("/api/employee/requests/").data["results"]}
        reasons = sorted(row["unmatchable_reason"] for row in rows.values() if row["unmatchable_reason"])
        self.assertEqual(reasons, ["«كل الأحياء» ليس اسم حي", "الغرض غير محدد"])
        self.assertIsNone(rows[fine.id]["unmatchable_reason"])
        self.assertIsNone(rows[fine.id]["source_ended_at"])

    def test_the_match_lists_carry_the_same_fields(self):
        item = make_request()
        make_property("1")
        row = self.client.get("/api/employee/matches/").data["matches"][0]
        self.assertEqual((row["id"], row["hidden_by_staff"], row["unmatchable_reason"]), (item.id, False, None))


class CustomerListTests(StaffCase):
    """Contract 6 (س-5)"""

    def setUp(self):
        super().setUp()
        now = timezone.now()
        self.ahmad = Customer.objects.create(name="أحمد", phone="0500000081")
        self.ziyad = Customer.objects.create(name="زياد", phone="0500000082")
        self.quiet = Customer.objects.create(name="سلمان", phone="0500000083")
        for days in (9, 6):
            make_request(customer=self.ahmad, requested_at=now - timedelta(days=days), district=f"حي {days}")
        self.newest = now - timedelta(days=1)
        make_request(customer=self.ziyad, requested_at=self.newest)

    def _rows(self, query=""):
        response = self.client.get(f"/api/employee/customers/?{query}")
        self.assertEqual(response.status_code, 200, query)
        return response.data["results"]

    def _order(self, query):
        return [row["id"] for row in self._rows(query)]

    def test_a_row_says_when_the_customer_was_added_and_last_asked(self):
        rows = {row["id"]: row for row in self._rows()}
        self.assertIsNotNone(rows[self.ahmad.id]["created_at"])
        self.assertEqual(datetime.fromisoformat(rows[self.ziyad.id]["last_request_at"]), self.newest)
        self.assertIsNone(rows[self.quiet.id]["last_request_at"])
        self.assertEqual(rows[self.ahmad.id]["requests_count"], 2)

    def test_the_list_sorts_by_each_of_its_columns(self):
        a, z, q = self.ahmad.id, self.ziyad.id, self.quiet.id
        self.assertEqual(self._order("sort=name"), [a, z, q])
        self.assertEqual(self._order("sort=-name"), [q, z, a])
        self.assertEqual(self._order("sort=-requests"), [a, z, q])
        self.assertEqual(self._order("sort=requests"), [q, z, a])
        # A customer who never asked has no date, and goes last whichever way the rest are read.
        self.assertEqual(self._order("sort=-last_request"), [z, a, q])
        self.assertEqual(self._order("sort=last_request"), [a, z, q])
        self.assertEqual(self._order("sort=added"), [a, z, q])
        self.assertEqual(self._order("sort=-added"), [q, z, a])

    def test_unsorted_it_is_newest_first_as_before(self):
        newest_first = [self.quiet.id, self.ziyad.id, self.ahmad.id]
        self.assertEqual(self._order(""), newest_first)
        self.assertEqual(self._order("sort=nonsense"), newest_first)

    def test_sorting_keeps_the_filters_and_the_search(self):
        self.assertEqual(self._order("sort=name&count_min=1"), [self.ahmad.id, self.ziyad.id])
        self.assertEqual(self._order("sort=-name&q=زياد"), [self.ziyad.id])

    def test_the_list_costs_the_same_however_many_customers_it_shows(self):
        with CaptureQueriesContext(connection) as few:
            self._rows()
        for number in range(5):
            make_request(customer=linked_to(f"05000001{number:02d}", external_id=f"c-{number}"), district=f"حي {number}")
        with CaptureQueriesContext(connection) as more:
            self._rows()
        self.assertEqual(len(more), len(few))


class SchedulerStateTests(StaffCase):
    """Contract 7 (ز-5, ز-8)"""

    def setUp(self):
        super().setUp()
        background._waiting.clear()
        self.addCleanup(background._waiting.clear)
        self.addCleanup(setattr, background, "_queued", ())
        saved = dict(background._scheduler)
        self.addCleanup(background._scheduler.update, saved)

    def _status(self):
        return self.client.get("/api/employee/sync/status/").data

    def _scheduler(self, **state):
        background._scheduler.update(thread=mock.Mock(is_alive=lambda: True), in_pass=False, **state)
        return self._status()["scheduler"]

    def test_a_process_whose_scheduler_never_ran_says_it_is_not_alive(self):
        background._scheduler.update(thread=None, beat_at=None, next_cycle_at=None, match_at=None, match_ok=None)
        self.assertEqual(self._status()["scheduler"], {
            "alive": False, "next_cycle_at": None, "last_match_pass_at": None, "last_match_pass_ok": None,
        })

    def test_a_scheduler_that_ran_a_pass_lately_is_alive_and_says_what_comes_next(self):
        now = timezone.now()
        state = self._scheduler(
            beat_at=now - timedelta(minutes=1), next_cycle_at=now + timedelta(minutes=40), match_at=now, match_ok=True,
        )
        self.assertEqual((state["alive"], state["last_match_pass_ok"]), (True, True))
        self.assertEqual(state["next_cycle_at"], now + timedelta(minutes=40))
        self.assertEqual(state["last_match_pass_at"], now)

    def test_one_that_stopped_passing_is_not_alive_however_its_switch_is_set(self):
        self.assertIs(self._scheduler(beat_at=timezone.now() - timedelta(minutes=6))["alive"], False)
        self.assertIs(self._status()["background_enabled"], settings.BACKGROUND_SYNC_ENABLED)

    def test_a_long_pass_still_under_way_is_alive(self):
        background._scheduler.update(thread=mock.Mock(is_alive=lambda: True), in_pass=True, beat_at=timezone.now() - timedelta(minutes=20))
        self.assertIs(self._status()["scheduler"]["alive"], True)
        background._scheduler["thread"] = mock.Mock(is_alive=lambda: False)
        self.assertIs(self._status()["scheduler"]["alive"], False)

    def test_a_matching_pass_records_how_it_ended(self):
        with mock.patch.object(matcher, "run_pending_matches", side_effect=RuntimeError("locked")):
            with self.assertRaises(RuntimeError):
                background.run_matching_pass()
        failed = background.scheduler_status()
        self.assertEqual((failed["last_match_pass_ok"], failed["last_match_pass_at"] is not None), (False, True))
        background.run_matching_pass()
        self.assertIs(background.scheduler_status()["last_match_pass_ok"], True)

    def _waiting(self):
        data = self._status()
        return {row["task"] for row in (*data["tasks"], *data["automatic"]) if row["waiting"]}

    def test_nothing_waits_between_cycles(self):
        data = self._status()
        self.assertEqual({row["waiting"] for row in (*data["tasks"], *data["automatic"])}, {False})

    def test_a_long_task_behind_its_own_last_run_waits(self):
        background._waiting.add("check_listings")
        self.assertEqual(self._waiting(), {"check_listings"})

    def test_the_queues_tasks_wait_until_their_turn_comes(self):
        background._queued = ("haraj", "clean_images")
        self.assertEqual(self._waiting(), {"haraj", "clean_images"})

    def test_a_queue_that_has_not_started_keeps_all_its_tasks_waiting_but_the_one_running(self):
        background._waiting.add(background.QUEUE)
        SyncState.objects.create(task="ads", status=SyncState.RUNNING, last_started_at=timezone.now())
        waiting = self._waiting()
        self.assertEqual(waiting, set(sync_runner.ALL_COMMANDS) - set(background.LONG_TASKS) - {"ads"})

    def test_the_queue_says_which_tasks_it_has_not_reached(self):
        seen = []
        with mock.patch("listings.sync_runner.claim_task", return_value=True), \
                mock.patch("listings.sync_runner.run_claimed_task", side_effect=lambda task: seen.append((task, background._queued))):
            background._run_queue(["ads", "aqar", "haraj"])
        self.assertEqual(seen, [("ads", ("aqar", "haraj")), ("aqar", ("haraj",)), ("haraj", ())])
        self.assertEqual(background._queued, ())


class WhatsappLinkStatusTests(StaffCase):
    """Contract 8 (ج-19, ت-7)"""

    URL = "/api/employee/whatsapp/status/"

    def _status(self, state, checked_at=None):
        with mock.patch.dict(whatsapp_web._link, {"state": state, "checked_at": checked_at}), \
                mock.patch.object(whatsapp_web._window, "submit") as opened:
            response = self.client.get(self.URL)
        # Asking never opens the window or sends anything through it.
        opened.assert_not_called()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(sorted(response.data), ["detail", "linked"])
        return response.data

    def test_linked_not_linked_and_not_known_yet(self):
        when = timezone.now()
        linked = self._status(whatsapp_web.LINKED, when)
        self.assertIs(linked["linked"], True)
        self.assertIn(timezone.localtime(when).strftime("%H:%M"), linked["detail"])
        self.assertIs(self._status(whatsapp_web.NEEDS_SCAN, when)["linked"], False)
        unknown = self._status(whatsapp_web.UNKNOWN)
        self.assertIsNone(unknown["linked"])
        for answer in (linked, unknown):
            self.assertRegex(answer["detail"], ARABIC)

    def test_it_is_for_the_staff_alone(self):
        with self.assertLogs("django.request", "WARNING"):
            self.client.force_authenticate(User.objects.create_user("visitor", password="pw12345678"))
            self.assertEqual(self.client.get(self.URL).status_code, 403)
            self.client.force_authenticate(None)
            self.assertEqual(self.client.get(self.URL).status_code, 401)


class PartialAndLateSendTests(StaffCase):
    """Contract 9 (ت-4)"""

    def setUp(self):
        super().setUp()
        make_request()
        self.prop = make_property("1", image_count=0)
        self.photo = add_photo(self.prop, PropertyImage.CLEAN)
        self.match = PropertyMatch.objects.get()
        self.url = f"/api/employee/matches/{self.match.id}/send-whatsapp/"

    def _post(self, **body):
        return self.client.post(self.url, body, format="json")

    def _sent(self):
        self.match.refresh_from_db()
        return self.match.is_sent_to_customer

    def test_text_that_arrived_without_its_photos_is_recorded_as_sent(self):
        with mock.patch(SEND, side_effect=TextOnlySent("الرسالة خرجت لكن الصور لم تُلصق")):
            response = self._post(image_ids=[self.photo.id])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            "sent": True, "partial": True, "files": 0, "detail": "وصل نص الرسالة ولم تصل الصور",
        })
        self.assertTrue(self._sent())
        self.assertEqual(self.match.sent_by, self.staff)

    def test_the_photos_alone_follow_without_the_text_and_without_asking_to_send_again(self):
        first = timezone.now() - timedelta(minutes=5)
        PropertyMatch.objects.filter(pk=self.match.pk).update(is_sent_to_customer=True, sent_at=first)
        with mock.patch(SEND, return_value=1) as send:
            response = self._post(photos_only=True, image_ids=[self.photo.id])
        self.assertEqual((response.status_code, response.data), (200, {"sent": True, "files": 1}))
        phone, message, images, videos = send.call_args.args
        self.assertEqual((message, images, videos), ("", [self.photo], []))
        # The photos complete the first send: its moment stays the one on record.
        self.match.refresh_from_db()
        self.assertEqual(self.match.sent_at, first)

    def test_photos_alone_need_a_photo_of_this_listing(self):
        foreign = add_photo(make_property("2", image_count=0), PropertyImage.CLEAN)
        with mock.patch(SEND) as send:
            for body in ({}, {"image_ids": [foreign.id]}, {"video_ids": [999]}):
                response = self._post(photos_only=True, **body)
                self.assertEqual(response.status_code, 400, body)
                self.assertRegex(response.data["detail"], ARABIC)
        send.assert_not_called()

    def test_photos_alone_of_which_none_went_are_not_a_send(self):
        # The sender holds back an advert and a photo that could not be read, and says how many went.
        with mock.patch(SEND, return_value=0):
            response = self._post(photos_only=True, image_ids=[self.photo.id])
        self.assertEqual(response.status_code, 502)
        self.assertRegex(response.data["detail"], ARABIC)
        self.assertFalse(self._sent())

    def test_photos_alone_that_fail_say_so_and_change_nothing(self):
        with mock.patch(SEND, side_effect=SendFailed("السبب")):
            response = self._post(photos_only=True, image_ids=[self.photo.id])
        self.assertEqual((response.status_code, response.data["detail"]), (502, "السبب"))
        self.assertFalse(self._sent())

    def test_a_send_still_under_way_is_answered_as_pending_and_recorded_when_it_ends(self):
        with mock.patch(SEND, side_effect=StillSending("الإرسال أخذ وقتًا أطول من المتوقع")) as send:
            response = self._post()
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data, {"sent": False, "pending": True, "detail": "الإرسال أخذ وقتًا أطول من المتوقع"})
        self.assertFalse(self._sent())
        late = send.call_args.kwargs["on_late_result"]
        with mock.patch.object(views.connection, "close") as closed:
            late(None, SendFailed("لم تخرج"))
            self.assertFalse(self._sent())
            late(2, None)
        self.assertTrue(self._sent())
        self.assertEqual(self.match.sent_by, self.staff)
        # Called from the window's own thread: it leaves no database connection open behind it.
        self.assertEqual(closed.call_count, 2)

    def test_a_late_send_whose_photos_failed_is_recorded_too(self):
        with mock.patch(SEND, side_effect=StillSending("…")) as send:
            self._post()
        with mock.patch.object(views.connection, "close"):
            send.call_args.kwargs["on_late_result"](None, TextOnlySent("الصور لم تُرسل"))
        self.assertTrue(self._sent())

    def test_an_unlinked_window_is_still_told_apart(self):
        with mock.patch(SEND, side_effect=NotLinked("امسح الكود")):
            response = self._post()
        self.assertEqual(response.status_code, 409)
        self.assertNotIn("code", response.data)
        self.assertFalse(self._sent())


class ListingInquiriesTests(StaffCase):
    """Contract 10 (س-8)"""

    def setUp(self):
        super().setUp()
        self.prop = make_property("1")
        self.other = make_property("2")
        asker = Customer.objects.create(name="سائل", phone="0500000091")
        self.old = Inquiry.objects.create(customer=asker, property=self.prop, message="الأول")
        self.new = Inquiry.objects.create(customer=linked_to(), property=self.prop, message="الثاني", status="contacted")
        Inquiry.objects.filter(pk=self.old.pk).update(created_at=timezone.now() - timedelta(days=3))
        Inquiry.objects.create(customer=asker, property=self.other, message="عن عقار آخر")

    def _detail(self):
        response = self.client.get(f"/api/employee/properties/{self.prop.id}/")
        self.assertEqual(response.status_code, 200)
        return response.data

    def test_the_listings_page_carries_its_own_inquiries_newest_first(self):
        data = self._detail()
        self.assertEqual([row["id"] for row in data["inquiries"]], [self.new.id, self.old.id])
        self.assertEqual(data["inquiries_count"], 2)
        self.assertEqual(
            sorted(data["inquiries"][0]), ["created_at", "customer", "customer_name", "customer_phone", "id", "message", "status"],
        )
        newest, oldest = data["inquiries"]
        self.assertEqual((newest["message"], newest["status"], oldest["customer_name"]), ("الثاني", "contacted", "سائل"))
        # The number the customer is reached on, their own or the linked account's.
        self.assertEqual((newest["customer_phone"], oldest["customer_phone"]), ("+966500000090", "+966500000091"))

    def test_they_cost_no_more_queries_however_many_there_are(self):
        with CaptureQueriesContext(connection) as few:
            self._detail()
        for number in range(4):
            Inquiry.objects.create(customer=linked_to(f"05000002{number:02d}"), property=self.prop, message="سؤال")
        with CaptureQueriesContext(connection) as more:
            self._detail()
        self.assertEqual(len(more), len(few))

    def test_a_visitor_never_gets_them(self):
        self.client.force_authenticate(None)
        data = self.client.get(f"/api/properties/{self.prop.id}/").data
        self.assertNotIn("inquiries", data)
        self.assertNotIn("inquiries_count", data)


# ---------------------------------------------------------------------------
# Part B: the seams between the first wave's areas
# ---------------------------------------------------------------------------

class OnePriceReaderTests(PublicCase):
    """خ-5"""

    def test_the_lists_read_a_price_the_way_the_matching_does(self):
        for text, amount in (
            ("1,300,000", 1_300_000), ("1300000", 1_300_000), ("١٣٠٠٠٠٠", 1_300_000), ("1,300,000 ريال", 1_300_000),
            ("1.5 مليون", 1_500_000), ("850 ألف", 850_000),
            ("0", None), ("", None), (None, None), ("سعر السوق", None), ("12.5", None), ("من 500 إلى 700 ألف", None),
        ):
            self.assertEqual(parse_price_value(text), amount, text)
            self.assertEqual(parse_price_value(text), int(matcher.read_price(text) or 0) or None, text)

    def test_a_price_typed_in_words_can_be_filtered_and_sorted_by(self):
        make_property("1", title="بالكلمات", price_display="1.5 مليون")
        make_property("2", title="بالأرقام", price_display="900,000")
        make_property("3", title="بلا سعر", price_display="0")
        self.assertEqual(self.titles("min_price=1000000"), ["بالكلمات"])
        self.assertEqual(self.titles("sort=price"), ["بالأرقام", "بالكلمات", "بلا سعر"])


class MatchedOnArrivalTests(TestCase):
    """خ-2"""

    def setUp(self):
        matcher._aged_check["at"] = timezone.now()
        self.addCleanup(matcher._aged_check.update, at=None)

    def test_a_new_listing_and_a_new_request_are_matched_once_not_twice(self):
        request_obj = make_request()
        prop = make_property("1")
        self.assertTrue(PropertyMatch.objects.filter(request=request_obj, property=prop).exists())
        self.assertIsNotNone(Property.objects.get(pk=prop.pk).matched_at)
        self.assertIsNotNone(PropertyRequest.objects.get(pk=request_obj.pk).matched_at)
        with mock.patch.object(matcher, "_match_rows") as second_time:
            self.assertEqual(matcher.run_pending_matches(), (0, 0))
        second_time.assert_not_called()

    def test_a_row_that_cannot_be_matched_yet_stays_in_the_queue(self):
        no_district = make_property("1", district="")
        ended = make_property("2", is_active=False)
        vague = make_request(city="")
        for row in (no_district, ended, vague):
            self.assertIsNone(type(row).objects.get(pk=row.pk).matched_at, row)

    def test_an_edit_still_sends_a_row_back_to_the_queue(self):
        make_request()
        prop = make_property("1")
        prop.price_display = "450,000"
        prop.save(update_fields=["price_display"])
        self.assertIsNone(Property.objects.get(pk=prop.pk).matched_at)
        self.assertEqual(matcher.run_pending_matches()[0], 1)

    def test_a_first_match_that_fails_leaves_the_row_for_the_pass(self):
        make_request()
        with mock.patch.object(matcher, "_save_scores", side_effect=RuntimeError("locked")):
            with self.assertRaises(RuntimeError):
                make_property("1")
        self.assertIsNone(Property.objects.get(external_id="1").matched_at)
        self.assertEqual(matcher.run_pending_matches(), (1, 1))


class PulledNumberOfAnotherAccountTests(StaffCase):
    """ج-16: the button's ask counts against the day's limit when its number can't be kept."""

    def setUp(self):
        super().setUp()
        Customer.objects.create(name="سعد", phone="0500000095", external_id="dealapp-holder")
        self.customer = Customer.objects.create(name="عميل", external_id="dealapp-asker")

    def _pull(self, external_id, source):
        item = make_request(external_id, customer=self.customer)
        with mock.patch(f"listings.api.views.{source}", return_value=("+966500000095", "")):
            response = self.client.post(f"/api/employee/requests/{item.id}/pull-phone/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["same_as"]["name"], "سعد")
        item.refresh_from_db()
        return item

    def test_dealapps_ask_is_one_of_the_days_and_is_not_repeated(self):
        item = self._pull("a" * 24, "pull_request_phone")
        self.assertIsNotNone(item.phone_asked_at)
        self.assertEqual(list(pulled_today()), [self.customer])
        self.assertEqual(customers_to_fill(), [])

    def test_harajs_press_is_counted_where_it_is_made(self):
        item = self._pull("haraj-77", "pull_post_phone")
        self.assertIsNone(item.phone_asked_at)


class CustomerKindFromRequestTests(PublicCase):
    """س-1: a new customer's kind is what their request says."""

    def test_asking_to_rent_makes_a_tenant_and_asking_to_buy_a_buyer(self):
        for purpose, kind in (("للإيجار", "tenant"), ("إيجار", "tenant"), ("للبيع", "buyer"), ("شراء", "buyer")):
            self.assertEqual(seeker_kind(purpose), {"customer_type": kind}, purpose)
        for unsaid in ("", None, "استثمار"):
            self.assertEqual(seeker_kind(unsaid), {}, unsaid)

    def test_the_public_form_writes_it(self):
        self.client.post("/api/property-requests/", A_REQUEST, format="json")
        self.client.post("/api/property-requests/", {**A_REQUEST, "request_type": "شراء", "customer_phone": "0500000062"}, format="json")
        kinds = dict(Customer.objects.values_list("phone", "customer_type"))
        self.assertEqual(kinds, {"+966500000061": "tenant", "+966500000062": "buyer"})

    def test_a_customer_already_on_file_keeps_the_kind_they_have(self):
        Customer.objects.create(name="مالك", phone="0500000061", customer_type="owner")
        self.assertEqual(self.client.post("/api/property-requests/", A_REQUEST, format="json").status_code, 201)
        self.assertEqual(Customer.objects.get().customer_type, "owner")

    def test_the_staffs_form_writes_it_too(self):
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))
        response = self.client.post("/api/employee/requests/", {
            "customer_name": "مستأجر", "customer_phone": "0500000063", "purpose": "إيجار", "property_type": "شقة",
            "city": "الرياض", "district": "الملقا",
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Customer.objects.get().customer_type, "tenant")

    def test_harajs_sync_writes_it(self):
        def page(command, client, number):
            return [
                haraj_post(1, title="مطلوب شقة للايجار", authorId=5),
                haraj_post(2, title="مطلوب فيلا للبيع", tags=["حراج العقار", "فلل للبيع"], authorId=6),
            ], False

        with mock.patch.object(sync_haraj.Command, "_fetch_page", page), mock.patch.object(sync_haraj.time, "sleep"):
            call_command("sync_haraj", stdout=StringIO())
        kinds = dict(Customer.objects.values_list("external_id", "customer_type"))
        self.assertEqual(kinds, {"haraj-5": "tenant", "haraj-6": "buyer"})


class DealappRequestSyncTests(TransactionTestCase):
    """س-1 and س-10 in the requests sync, which saves through the async ORM on another thread."""

    def _sync(self, items, replies=()):
        command = sync_requests.Command()
        command.stdout = StringIO()
        command.city = SyncCity(name="الرياض", dealapp_id="a" * 24)
        command.item_errors, command.failure = mock.MagicMock(), None
        self.asked = mock.AsyncMock(side_effect=list(replies))
        with mock.patch.object(sync_requests.Command, "safe_fetch", mock.AsyncMock(return_value={"hasNextNormalPage": False, "data": items})), \
                mock.patch.object(httpx.AsyncClient, "patch", self.asked), \
                mock.patch.object(sync_requests, "human_delay", mock.AsyncMock()):
            asyncio.run(command.fetch_and_sync(cutoff=datetime(2020, 1, 1, tzinfo=dt_timezone.utc)))
        return command

    def test_a_new_customer_is_a_tenant_when_the_request_is_to_rent(self):
        self._sync([request_item(1, purpose="RENT"), request_item(2), request_item(3, purpose="")], [reply(200, "0")] * 3)
        kinds = dict(Customer.objects.values_list("external_id", "customer_type"))
        self.assertEqual(kinds, {f"{101:024x}": "tenant", f"{102:024x}": "buyer", f"{103:024x}": "buyer"})

    def test_a_customer_reached_through_another_account_is_not_asked_about_again(self):
        linked_to(external_id=f"{101:024x}")
        command = self._sync([request_item(1), request_item(2)], [reply(200, "0562354842")])
        # Only the second customer, who has no number anywhere, cost one of the day's asks.
        self.assertEqual(self.asked.call_count, 1)
        self.assertEqual(command.phones_pulled, 1)
        self.assertIsNone(Customer.objects.get(external_id=f"{101:024x}").phone)


class LinkedCustomerIsNotAskedAgainTests(TestCase):
    """س-10: whoever asks a source for a number reads "can this customer be reached"."""

    def setUp(self):
        self.linked = linked_to(external_id="linked-1")
        self.unknown = Customer.objects.create(name="بلا رقم", external_id="unknown-1")

    def _request(self, customer, external_id, **fields):
        return make_request(external_id, customer=customer, link="https://dealapp.sa/ar/request-details/x", **fields)

    def test_harajs_hourly_pass_skips_them(self):
        self._request(self.linked, "haraj-1")
        wanted = self._request(self.unknown, "haraj-2")
        self.assertEqual([row.pk for _, row in haraj_phones.waiting_posts(5)], [wanted.pk])

    def test_dealapps_pass_skips_them(self):
        self._request(self.linked, f"{1:024x}")
        self._request(self.unknown, f"{2:024x}")
        self.assertEqual(customers_to_fill(), [(self.unknown.pk, f"{2:024x}")])

    def test_the_sync_page_counts_them_as_reached_not_as_waiting(self):
        self._request(self.linked, f"{1:024x}")
        self._request(self.unknown, f"{2:024x}")
        self._request(self.linked, "haraj-1", district="النرجس")
        self._request(self.unknown, "haraj-2", district="النرجس")
        Customer.objects.update(phone_pulled_at=timezone.now())
        dealapp, haraj = phone_pull_statuses()
        self.assertEqual((dealapp["waiting"], haraj["waiting"]), (1, 1))
        # Asked about three accounts today: the holder's and the linked one's gave a number.
        self.assertEqual((dealapp["used"], dealapp["found"]), (3, 2))
        self.assertEqual(HarajContactPress.objects.count(), 0)

    def test_the_daily_check_treats_their_matches_as_ones_that_can_be_sent(self):
        command = CheckCommand()
        command.stdout = StringIO()
        command.SOURCES = {"aqar": {"model": Property, "regex": r"^[0-9]+$", "batch": 3, "delay": 0}}
        old = timezone.now() - timedelta(days=9)
        plain = [make_property(str(9000001 + i), district="العليا", source_checked_at=old) for i in range(3)]
        wanted = make_property("9000009", source_checked_at=timezone.now() - timedelta(days=2))
        make_request(customer=self.linked, max_price=500000)
        batch = [pk for pk, _ in command._batch("aqar")]
        self.assertEqual(batch, [wanted.pk, plain[0].pk, plain[1].pk])


class SearchByShownNumberTests(StaffCase):
    """س-10: a row shows the number its customer is reached on, so a search for that number finds it."""

    def setUp(self):
        super().setUp()
        self.customer = linked_to()
        self.item = make_request(customer=self.customer)
        self.prop = make_property("1")
        self.inquiry = Inquiry.objects.create(customer=self.customer, property=self.prop, message="سؤال")
        make_request(phone="0500000055", district="النرجس")

    def _found(self, path, key="results"):
        return [row["id"] for row in self.client.get(f"/api/employee/{path}").data[key]]

    def test_the_linked_accounts_number_finds_the_customer_and_what_is_theirs(self):
        for typed in ("0500000090", "+966500000090", "500000090"):
            self.assertEqual(self._found(f"requests/?q={typed}"), [self.item.id], typed)
        self.assertEqual(self._found("inquiries/?q=0500000090"), [self.inquiry.id])
        self.assertEqual(self._found("matches/?q=0500000090", "matches"), [self.item.id])
        # Both accounts: the one that holds the number and the one reached on it.
        self.assertEqual(sorted(self._found("customers/?q=0500000090")), sorted([self.customer.id, self.customer.same_as_id]))


class LinkedCustomerListCostTests(StaffCase):
    """س-10: the linked account's number is loaded with each list, not once for every row of it."""

    def _cost(self, path):
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.client.get(path).status_code, 200, path)
        return len(queries)

    def test_a_page_of_linked_customers_costs_what_a_page_of_one_does(self):
        prop = make_property("1")
        first = make_request(customer=linked_to("0500000301", external_id="linked-1"))
        Inquiry.objects.create(customer=first.customer, property=prop, message="سؤال")
        paths = (
            "/api/employee/requests/", "/api/employee/matches/", "/api/employee/inquiries/",
            f"/api/employee/properties/{prop.id}/matches/",
        )
        before = {path: self._cost(path) for path in paths}
        for number in range(2, 6):
            customer = linked_to(f"050000030{number}", external_id=f"linked-{number}")
            make_request(customer=customer)
            Inquiry.objects.create(customer=customer, property=prop, message="سؤال")
        self.assertEqual({path: self._cost(path) for path in paths}, before)
        self.assertEqual(self.client.get("/api/employee/requests/").data["results"][0]["customer"]["phone"], "+966500000305")


class TestBaseTests(SimpleTestCase):
    """ف-2: what every test runs on, whatever this PC's own files say."""

    def test_photos_go_to_a_folder_of_their_own_not_the_live_one(self):
        live = Path(settings.BASE_DIR) / "media"
        media = Path(settings.MEDIA_ROOT)
        self.assertNotEqual(media.resolve(), live.resolve())
        self.assertNotIn(live.resolve(), media.resolve().parents)
        self.assertTrue(media.is_dir())

    def test_no_request_leaves_the_pc(self):
        with self.assertRaises(NetworkBlocked):
            httpx.get("https://sa.aqar.fm/")
        with self.assertRaises(NetworkBlocked):
            with httpx.Client() as client:
                client.post("https://api.dealapp.sa/production/ad", json={})

        async def ask():
            async with httpx.AsyncClient() as client:
                await client.get("https://graphql.haraj.com.sa/")

        with self.assertRaises(NetworkBlocked):
            asyncio.run(ask())

    def test_a_stand_in_for_the_source_still_answers(self):
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"ok": True}))
        with httpx.Client(transport=transport) as client:
            self.assertEqual(client.get("https://sa.aqar.fm/").json(), {"ok": True})

    def test_no_browser_window_opens(self):
        from playwright.sync_api import sync_playwright

        with self.assertRaises(NetworkBlocked):
            sync_playwright()

    def test_the_settings_know_the_tests_are_running(self):
        self.assertIs(settings.TESTING, True)
        self.assertEqual(settings.COUNT_CACHE_SECONDS, 0)
        self.assertIsNone(sync_runner.RUN_LOG_FOLDER)
        self.assertFalse(whatsapp_web.log.handlers)
        self.assertFalse(haraj_phones.log.handlers)


class PlainResultLineTests(TestCase):
    """ز-4: a run's last line is what the sync page shows an employee as its result."""

    def assertPlain(self, line):
        self.assertRegex(line, ARABIC)
        self.assertNotRegex(line, EMOJI)
        for word in ("الديجانجو", "الضخمة", "|"):
            self.assertNotIn(word, line)

    def test_a_result_line_names_what_was_pulled_and_every_number(self):
        line = sync_runner.result_line("إعلانات ديل أب", "جديد 7", "محدّث 66", "", 0, None, "فشل 2")
        self.assertEqual(line, "إعلانات ديل أب: جديد 7، محدّث 66، فشل 2")
        self.assertEqual(sync_runner.result_line("لا شيء"), "لا شيء")

    def test_the_failed_items_are_a_part_of_it_only_when_there_are_some(self):
        from collections import Counter

        self.assertEqual(sync_runner.failed_part(Counter()), "")
        self.assertEqual(sync_runner.failed_part(Counter({"HTTP 429": 2, "ValueError": 1})), "فشل 3 (HTTP 429: 2، ValueError: 1)")

    def _last_message(self, task):
        self.assertTrue(sync_runner.claim_task(task))
        with mock.patch("django.db.connection.close"):
            sync_runner.run_claimed_task(task)
        state = SyncState.objects.get(task=task)
        self.assertEqual(state.status, SyncState.SUCCESS, state.last_message)
        return state.last_message

    def test_the_panel_keeps_a_plain_line_for_the_duplicates_pass(self):
        make_property("1", license_number="7200000001")
        make_property("wasalt-1", license_number="7200000001")
        message = self._last_message("duplicates")
        self.assertPlain(message)
        self.assertEqual(message, "الإعلانات المكررة بين المصادر: المخفي منها 1، جديد 1، عاد إلى الظهور 0")

    def test_the_haraj_sync_ends_with_a_plain_line(self):
        with mock.patch.object(sync_haraj.Command, "_fetch_page", lambda *args: ([haraj_post(1)], False)), \
                mock.patch.object(sync_haraj.Command, "_download_photos"), mock.patch.object(sync_haraj.time, "sleep"):
            message = self._last_message("haraj")
        self.assertPlain(message)
        self.assertEqual(message, "إعلانات حراج: جديد 1، محدّث 0")

    def test_the_ads_sync_ends_with_one_line_for_every_city(self):
        async def two_new(command, **kwargs):
            return {"saved": 2, "updated": 1}

        from listings.management.commands import sync_ads

        SyncCity.objects.filter(name__in=("الرياض", "جدة")).update(is_selected=True)
        out = StringIO()
        with mock.patch.object(sync_ads.Command, "TOKEN", "test-token"), \
                mock.patch.object(sync_ads.Command, "fetch_and_sync_ads", two_new):
            call_command("sync_ads", stdout=out)
        last = out.getvalue().strip().splitlines()[-1]
        self.assertPlain(last)
        self.assertEqual(last, "إعلانات ديل أب: جديد 4، محدّث 2")

    def test_the_daily_check_ends_with_one_line_for_all_its_sources(self):
        def chain(source):
            def run(command, problems):
                command.checked_notes[source] = f"{command.LABELS[source]} فُحص 3 وانتهى 1"
            return run

        out = StringIO()
        with mock.patch.object(CheckCommand, "_aqar_and_wasalt", chain("aqar")), \
                mock.patch.object(CheckCommand, "_dealapp", chain("dealapp_requests")), \
                mock.patch("listings.management.commands.check_listings.connection"):
            call_command("check_listings", stdout=out)
        last = out.getvalue().strip().splitlines()[-1]
        self.assertPlain(last)
        self.assertEqual(last, "فحص الإعلانات عند مصادرها: عقار فُحص 3 وانتهى 1، طلبات ديل أب فُحص 3 وانتهى 1")


class OneRuleEachTests(TestCase):
    """What two of the first wave's areas had each written their own way."""

    def test_a_requests_districts_are_split_the_way_the_matcher_splits_them(self):
        for text in ("الملقا - الياسمين", "الملقا-الياسمين", "الملقا، الياسمين", "  الملقا ,الياسمين  ", "الملقا", "", None):
            self.assertEqual(match_filters.districts_in(text), matcher.request_district_names(text), text)
        self.assertEqual(match_filters.districts_in("الملقا-الياسمين"), ["الملقا", "الياسمين"])

    def test_what_the_site_shows_is_one_rule_for_the_list_the_count_and_the_matches(self):
        shown = make_property("1")
        hidden = [
            make_property("2", is_active=False), make_property("3", image_count=0),
            make_property("4", duplicate_of=shown),
        ]
        listed = set(Property.objects.filter(matcher.shown_to_visitors_q()).values_list("pk", flat=True))
        self.assertEqual(listed, {shown.pk})
        item = make_request()
        PropertyMatch.objects.bulk_create(
            [PropertyMatch(request=item, property=prop, match_score=90) for prop in hidden], ignore_conflicts=True,
        )
        PropertyMatch.objects.filter(request=item).update(match_score=90)
        visible = set(PropertyMatch.objects.filter(matcher.visible_match_q()).values_list("property_id", flat=True))
        self.assertEqual(visible, {shown.pk})

    def test_a_key_nothing_reads_says_so_itself(self):
        needed = {row["source"]: row["needed"] for row in source_keys.all_statuses()}
        self.assertEqual(needed, {"dealapp": True, "haraj": False})


class VisitorEndpointsStillAnswerTests(PublicCase):
    """د-12: the staff-only default must not have closed what a visitor or a signed-in visitor uses."""

    def setUp(self):
        super().setUp()
        self.prop = make_property("1")
        self.user = User.objects.create_user("visitor", password="Strong-Pass-2026!")

    def test_every_page_of_a_signed_in_visitors_account_answers_them(self):
        self.client.force_authenticate(self.user)

        def post(path, body):
            return self.client.post(f"/api/me/{path}", body, format="json").status_code

        self.assertEqual(post("favorites/", {"property": self.prop.id}), 201)
        self.assertEqual(post("requests/", A_REQUEST), 201)
        self.assertEqual(post("inquiries/", {
            "property": self.prop.id, "message": "؟", "customer_name": "زائر", "customer_phone": "0500000061",
        }), 201)
        mine = PropertyRequest.objects.get(submitted_by=self.user)
        for path in ("", "favorites/", "favorites/ids/", "requests/", f"requests/{mine.id}/", f"requests/{mine.id}/matches/", "inquiries/"):
            self.assertEqual(self.client.get(f"/api/me/{path}").status_code, 200, path)
        self.assertEqual(self.client.delete(f"/api/me/favorites/{self.prop.id}/").status_code, 204)
        self.assertEqual(self.client.delete(f"/api/me/requests/{mine.id}/").status_code, 204)
        self.assertEqual(post("password/", {"current_password": "Strong-Pass-2026!", "new_password": "Another-Pass-2027!"}), 204)

    def test_nobody_reaches_them_without_signing_in(self):
        with self.assertLogs("django.request", "WARNING"):
            for path in ("", "favorites/", "favorites/ids/", "requests/", "inquiries/"):
                self.assertEqual(self.client.get(f"/api/me/{path}").status_code, 401, path)

    def test_no_staff_endpoint_answers_a_visitor_signed_in_or_not(self):
        from listings.api import urls as api_urls

        staff_paths = [
            str(pattern.pattern).replace("<int:pk>", "1").replace("<int:image_pk>", "1").replace("<int:video_pk>", "1")
            .replace("<str:source>", "dealapp").replace("<str:task_type>", "ads")
            for pattern in api_urls.urlpatterns if str(pattern.pattern).startswith("employee/")
        ]
        self.assertGreater(len(staff_paths), 25)
        # Each refusal is logged; the lines are held here instead of filling the test run's output.
        with self.assertLogs("django.request", "WARNING"):
            for user, refused in ((None, 401), (self.user, 403)):
                self.client.force_authenticate(user)
                for path in staff_paths:
                    for method in (self.client.get, self.client.post):
                        self.assertEqual(method(f"/api/{path}").status_code, refused, (path, method.__name__))

