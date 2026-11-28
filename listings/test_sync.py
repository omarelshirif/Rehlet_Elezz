from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APITestCase

from listings import background, matcher, sync_runner
from listings.management.commands.sync_ads_aqar import Command as AqarCommand
from listings.models import Customer, Property, PropertyMatch, PropertyRequest, SyncCity, SyncProgress, SyncState


class MatcherRulesTests(SimpleTestCase):
    def test_purposes_group_buying_with_selling_listings(self):
        self.assertEqual(matcher.purpose_group("شراء"), matcher.purpose_group("للبيع"))
        self.assertEqual(matcher.purpose_group("إيجار"), matcher.purpose_group("للإيجار"))
        self.assertNotEqual(matcher.purpose_group("للبيع"), matcher.purpose_group("للإيجار"))

    def test_types(self):
        self.assertTrue(matcher.types_match("شقق وغرف", "شقة"))
        self.assertTrue(matcher.types_match("أراضي", "ارض سكنية"))
        self.assertTrue(matcher.types_match("فيلا", "فيلا مع شقتين"))
        self.assertTrue(matcher.types_match("عمارة", "عمارة سكنية"))
        self.assertFalse(matcher.types_match("شقة", "فيلا"))
        self.assertFalse(matcher.types_match("ارض زراعية", "ارض سكنية"))
        self.assertFalse(matcher.types_match("", "شقة"))

    def test_types_compare_whole_words(self):
        # "ارض" is also the end of "معارض".
        self.assertFalse(matcher.types_match("محلات ومعارض", "ارض سكنية"))
        self.assertTrue(matcher.types_match("محلات ومعارض", "محل تجاري"))
        self.assertTrue(matcher.types_match("أراضي", "أرض تجارية"))
        self.assertFalse(matcher.types_match("أراضي", "دور أرضي"))

    def test_districts_are_compared_whole_not_by_substring(self):
        self.assertEqual(
            matcher.request_district_keys("الملك فهد - حي النرجس - الإسكان"),
            {"الملك فهد", "النرجس", "الاسكان"},
        )
        self.assertEqual(matcher.district_key("حي الملقا"), "الملقا")
        self.assertNotIn("الملك", matcher.request_district_keys("الملك فهد"))


class AqarDistrictTests(SimpleTestCase):
    def test_district_stops_before_city_and_listing_id(self):
        command = AqarCommand()
        command.city = SyncCity(name="الرياض")
        extract = command.extract_district_from_uri
        self.assertEqual(extract("شقة-حي-النهضة-الرياض-منطقة-الرياض-6909335"), "النهضة")
        self.assertEqual(extract("فيلا-حي-الملك-فهد-مدينة-الرياض-1"), "الملك فهد")
        self.assertEqual(extract("شارع-فتحي-الرياض"), "")
        self.assertEqual(extract(""), "")

    def test_district_stops_before_a_city_of_several_words(self):
        command = AqarCommand()
        command.city = SyncCity(name="المدينة المنورة")
        self.assertEqual(command.extract_district_from_uri("شقة-حي-العزيزية-المدينة-المنورة-77"), "العزيزية")


class PendingMatchTests(TestCase):
    def setUp(self):
        customer = Customer.objects.create(name="Buyer", phone="0500000001")
        self.request_obj = PropertyRequest.objects.create(
            customer=customer, purpose="شراء", property_type="شقق وغرف",
            property_category="شقق وغرف", request_type="شراء",
            city="الرياض", district="النرجس - الملقا",
        )

    def _property(self, **overrides):
        fields = dict(
            title="t", city="الرياض", purpose="للبيع", property_type="شقة",
            district="حي الملقا", external_id="1",
        )
        fields.update(overrides)
        return Property.objects.create(**fields)

    def test_new_property_matches_immediately(self):
        prop = self._property()
        self.assertTrue(PropertyMatch.objects.filter(request=self.request_obj, property=prop).exists())

    def test_wrong_purpose_or_city_does_not_match(self):
        self._property(purpose="للإيجار", external_id="2")
        self._property(city="جدة", external_id="3")
        self._property(district="العليا", external_id="4")
        matcher.run_pending_matches()
        self.assertEqual(PropertyMatch.objects.count(), 0)

    def test_listing_gets_matched_once_its_district_arrives(self):
        # Aqar saves the listing first and fills the district later with update().
        prop = self._property(district="")
        self.assertEqual(PropertyMatch.objects.count(), 0)
        matcher.run_pending_matches()
        self.assertIsNone(Property.objects.get(pk=prop.pk).matched_at)

        Property.objects.filter(pk=prop.pk).update(district="الملقا", matched_at=None)
        matcher.run_pending_matches()
        self.assertTrue(PropertyMatch.objects.filter(property=prop).exists())
        self.assertIsNotNone(Property.objects.get(pk=prop.pk).matched_at)

    def test_failed_pass_leaves_rows_queued(self):
        prop = self._property()
        # Matched as it arrived, so it is queued again the way an edit queues it.
        Property.objects.update(matched_at=None)
        with mock.patch.object(matcher, "_match_rows", side_effect=RuntimeError("locked")):
            with self.assertRaises(RuntimeError):
                matcher.run_pending_matches()
        self.assertIsNone(Property.objects.get(pk=prop.pk).matched_at)

    def test_request_from_the_public_form_enters_matching(self):
        prop = self._property()
        PropertyMatch.objects.all().delete()
        resp = self.client.post("/api/property-requests/", {
            "request_type": "شراء", "property_category": "شقق وغرف", "property_type": "شقق وغرف",
            "region": "منطقة الرياض", "city": "الرياض", "district": "الملقا",
            "customer_name": "Visitor", "customer_phone": "0500000002",
        }, content_type="application/json")
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(PropertyMatch.objects.filter(property=prop, request__customer__phone="+966500000002").exists())

    def test_pending_pass_runs_until_nothing_is_left(self):
        self._property()
        background.run_matching_pass()
        self.assertEqual(matcher.run_pending_matches(), (0, 0))

    def test_only_edits_to_match_fields_requeue_a_row(self):
        prop = self._property()
        matcher.run_pending_matches()

        prop.title = "عنوان جديد"
        prop.save(update_fields=["title"])
        self.assertIsNotNone(Property.objects.get(pk=prop.pk).matched_at)

        prop.price_display = "100"
        prop.save(update_fields=["price_display"])
        self.assertIsNone(Property.objects.get(pk=prop.pk).matched_at)
        matcher.run_pending_matches()

        prop.district = "النرجس"
        prop.save(update_fields=["district"])
        self.assertIsNone(Property.objects.get(pk=prop.pk).matched_at)


class SyncRunnerTests(TestCase):
    def test_task_cannot_be_claimed_twice(self):
        self.assertTrue(sync_runner.claim_task("ads"))
        self.assertFalse(sync_runner.claim_task("ads"))
        self.assertTrue(sync_runner.claim_task("aqar"))

    def test_run_that_died_long_ago_can_be_claimed_again(self):
        SyncState.objects.create(
            task="ads", status=SyncState.RUNNING,
            last_started_at=timezone.now() - sync_runner.STALE_RUN - timedelta(minutes=1),
        )
        self.assertTrue(sync_runner.claim_task("ads"))

    def _run(self, task, side_effect=None):
        self.assertTrue(sync_runner.claim_task(task))
        with mock.patch.object(sync_runner, "call_command", side_effect=side_effect), \
                mock.patch("django.db.connection.close"):
            sync_runner.run_claimed_task(task)
        return SyncState.objects.get(task=task)

    def test_success_and_failure_release_the_claim(self):
        self.assertEqual(self._run("ads").status, SyncState.SUCCESS)
        failed = self._run("ads", side_effect=RuntimeError("boom"))
        self.assertEqual(failed.status, SyncState.FAILED)
        self.assertIn("boom", failed.last_message)
        self.assertTrue(sync_runner.claim_task("ads"))

    def test_first_run_reaches_back_a_month_then_only_new_items(self):
        now = timezone.now()
        state = SyncProgress(task="ads")
        self.assertEqual(sync_runner.recent_cutoff(state, now), now - sync_runner.LOOKBACK)
        state.checkpoint = now - timedelta(hours=2)
        self.assertEqual(sync_runner.recent_cutoff(state, now), state.checkpoint - sync_runner.OVERLAP)

    def test_interrupted_runs_are_reset_at_startup(self):
        SyncState.objects.create(task="ads", status=SyncState.RUNNING, last_started_at=timezone.now())
        sync_runner.reset_interrupted_tasks()
        self.assertEqual(SyncState.objects.get(task="ads").status, SyncState.FAILED)

    def test_parse_api_datetime(self):
        self.assertIsNotNone(sync_runner.parse_api_datetime("2026-10-26T13:12:24.529Z").tzinfo)
        self.assertIsNone(sync_runner.parse_api_datetime(None))
        self.assertIsNone(sync_runner.parse_api_datetime("not a date"))


class SchedulerStartupTests(SimpleTestCase):
    def _should_start(self, argv, run_main=None, enabled=True):
        env = {"RUN_MAIN": run_main} if run_main else {}
        with mock.patch("sys.argv", argv), mock.patch.dict("os.environ", env, clear=False), \
                self.settings(BACKGROUND_SYNC_ENABLED=enabled):
            return background._should_start()

    def test_starts_only_in_the_serving_process(self):
        self.assertTrue(self._should_start(["manage.py", "runserver"], run_main="true"))
        self.assertTrue(self._should_start(["gunicorn", "app.wsgi"]))
        self.assertFalse(self._should_start(["manage.py", "migrate"]))
        self.assertFalse(self._should_start(["manage.py", "runserver"], run_main="true", enabled=False))


class SyncApiTests(APITestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username="staff9", password="pw12345678", is_staff=True)
        self.client.force_authenticate(self.staff)

    def test_every_source_is_reported_and_startable(self):
        resp = self.client.get("/api/employee/sync/status/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([t["task"] for t in resp.data["tasks"]], ["ads", "requests", "aqar", "marketing", "haraj", "wasalt", "propertyfinder"])
        self.assertEqual(sync_runner.TASK_COMMANDS["aqar"], "sync_ads_aqar")

    def test_task_running_in_the_background_is_refused(self):
        sync_runner.claim_task("aqar")
        resp = self.client.post("/api/employee/sync/aqar/")
        self.assertEqual(resp.status_code, 409)

    def test_unknown_task_is_rejected(self):
        self.assertEqual(self.client.post("/api/employee/sync/nope/").status_code, 400)

    def test_status_requires_staff(self):
        self.client.force_authenticate(User.objects.create_user(username="plain", password="pw12345678"))
        self.assertEqual(self.client.get("/api/employee/sync/status/").status_code, 403)
