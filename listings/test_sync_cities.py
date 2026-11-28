from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from listings import sync_city, sync_runner
from listings.management.commands import sync_ads, sync_ads_aqar, sync_dealapp_marketing as marketing, sync_requests
from listings.models import Property, PropertyRequest, SyncCity, SyncProgress
from listings.test_marketing_sync import entry, page
from listings.test_request_phones import request_item

RIYADH, JEDDAH, HOFUF = "الرياض", "جدة", "الهفوف"


def choose(*names):
    """Makes these the cities the syncs pull. The catalog itself comes from the migration."""
    SyncCity.objects.update(is_selected=False)
    SyncCity.objects.filter(name__in=names).update(is_selected=True)
    return [SyncCity.objects.get(name=name) for name in names]


class CityCatalogTests(TestCase):
    def test_riyadh_alone_is_chosen_to_begin_with_under_each_source_id(self):
        riyadh = SyncCity.objects.get(is_selected=True)
        self.assertEqual((riyadh.name, riyadh.dealapp_id, riyadh.aqar_id), (RIYADH, "6009d941950ada00061eeeab", 21))

    def test_every_city_of_both_sources_is_listed_once(self):
        self.assertEqual(SyncCity.objects.exclude(dealapp_id="").count(), 191)
        self.assertEqual(SyncCity.objects.filter(aqar_id__isnull=False).count(), 96)
        self.assertEqual(SyncCity.objects.count(), 195)

    def test_a_source_is_only_asked_for_the_cities_it_lists(self):
        choose(RIYADH, HOFUF, "ملهم")
        self.assertEqual([city.name for city in sync_city.selected_cities(sync_city.DEALAPP)], [RIYADH, "ملهم"])
        self.assertEqual([city.name for city in sync_city.selected_cities(sync_city.AQAR)], [RIYADH, HOFUF])


class SameCityTests(SimpleTestCase):
    def test_cities_are_compared_the_way_the_matcher_compares_them(self):
        self.assertTrue(sync_city.same_city("أبها ", "ابها"))
        self.assertTrue(sync_city.same_city("مكه المكرمه", "مكة المكرمة"))
        self.assertFalse(sync_city.same_city("جدة", "الرياض"))
        self.assertFalse(sync_city.same_city(None, "الرياض"))
        self.assertFalse(sync_city.same_city("", ""))


class CityChoiceApiTests(APITestCase):
    URL = "/api/employee/sync/cities/"

    def setUp(self):
        self.client.force_authenticate(User.objects.create_user(username="c1", password="pw12345678", is_staff=True))
        self.riyadh = SyncCity.objects.get(name=RIYADH)
        self.jeddah = SyncCity.objects.get(name=JEDDAH)

    def _put(self, ids):
        return self.client.put(self.URL, {"selected": ids}, format="json")

    def test_lists_every_city_with_the_sources_that_have_it(self):
        data = self.client.get(self.URL).data
        cities = {city["name"]: city for city in data["cities"]}
        self.assertEqual(len(cities), 195)
        self.assertEqual(data["cities"][0]["name"], RIYADH)
        self.assertEqual(cities[RIYADH], {
            "id": self.riyadh.id, "name": RIYADH, "is_selected": True, "dealapp": True, "aqar": True,
        })
        self.assertEqual((cities[HOFUF]["dealapp"], cities[HOFUF]["aqar"]), (False, True))
        self.assertEqual((cities["ملهم"]["dealapp"], cities["ملهم"]["aqar"]), (True, False))
        self.assertEqual(data["max_selected"], sync_city.MAX_SELECTED_CITIES)

    def test_the_choice_is_replaced_and_reported_on_the_panel(self):
        resp = self._put([self.jeddah.id])
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([city["name"] for city in resp.data["cities"] if city["is_selected"]], [JEDDAH])
        self.assertEqual(self.client.get("/api/employee/sync/status/").data["cities"], [JEDDAH])
        self._put([self.jeddah.id, self.riyadh.id])
        self.assertEqual(self.client.get("/api/employee/sync/status/").data["cities"], [RIYADH, JEDDAH])

    def test_a_bad_choice_changes_nothing(self):
        too_many = list(SyncCity.objects.values_list("id", flat=True)[:sync_city.MAX_SELECTED_CITIES + 1])
        for body in ([], [999999], too_many, ["x"], [True], None, [self.jeddah.id, 999999]):
            self.assertEqual(self._put(body).status_code, 400, body)
        self.assertEqual(self.client.put(self.URL, {}, format="json").status_code, 400)
        self.assertEqual(list(SyncCity.objects.filter(is_selected=True).values_list("name", flat=True)), [RIYADH])

    def test_the_choice_is_for_staff_only(self):
        self.client.force_authenticate(User.objects.create_user(username="c2", password="pw12345678"))
        self.assertEqual(self.client.get(self.URL).status_code, 403)
        self.assertEqual(self._put([self.jeddah.id]).status_code, 403)
        self.assertFalse(SyncCity.objects.get(name=JEDDAH).is_selected)

    def test_the_cities_url_is_not_taken_for_a_sync_task(self):
        self.assertEqual(self.client.post(self.URL).status_code, 405)

    def test_panel_reports_each_source_s_number_limit_and_use(self):
        from django.utils import timezone

        from listings.models import Customer, HarajContactPress, PropertyRequest

        def request(post, link="", **customer):
            return PropertyRequest.objects.create(
                customer=Customer.objects.create(**customer), external_id=post, link=link,
                purpose="للبيع", property_type="شقة", city="الرياض", district="x",
            )

        request("a" * 24, "https://dealapp.sa/ar/request-details/x", name="d1", phone="0500000001", phone_pulled_at=timezone.now())
        request("b" * 24, "https://dealapp.sa/ar/request-details/y", name="d2")
        request("haraj-1", name="h1", external_id="haraj-91")
        request("haraj-2", name="h2", external_id="haraj-92")
        HarajContactPress.objects.create(external_id="haraj-2", asked_at=timezone.now(), found=False)
        HarajContactPress.objects.create(external_id="haraj-3", asked_at=timezone.now(), found=True)
        with self.settings(DEALAPP_PHONE_DAILY_LIMIT=80, HARAJ_PHONE_DAILY_LIMIT=50):
            pulls = {pull["source"]: pull for pull in self.client.get("/api/employee/sync/status/").data["phone_pulls"]}
        self.assertEqual(
            [pulls["dealapp"][key] for key in ("limit", "used", "found", "waiting")], [80, 1, 1, 1],
        )
        self.assertEqual(
            [pulls["haraj"][key] for key in ("limit", "used", "found", "waiting")], [50, 2, 1, 1],
        )

    def test_panel_reports_the_scheduled_only_tasks_too(self):
        data = self.client.get("/api/employee/sync/status/").data
        self.assertEqual([task["task"] for task in data["automatic"]], ["check_listings", "backup_data", "haraj_phones", "dealapp_phones", "indicator_prices", "duplicates", "clean_images"])
        self.assertIn("last_finished_at", data["tasks"][0])


class RequestsPerCityTests(TestCase):
    """handle() with the fetching replaced: which cities it pulls and where each one resumes."""

    def _run(self, failing=None, errors_in=None):
        seen = []

        async def fake_fetch(command, cutoff, limit=None):
            seen.append((command.city.name, cutoff))
            if command.city.name == failing:
                command.failure = "فشل في جلب الطلبات من ديل أب"
            if command.city.name == errors_in:
                command.item_errors["ValueError"] += 1
            return {"saved": 2, "updated": 1}

        out = StringIO()
        with mock.patch.object(sync_requests.Command, "TOKEN", "test-token"), \
                mock.patch.object(sync_requests.Command, "fetch_and_sync", fake_fetch):
            call_command("sync_requests", stdout=out)
        return seen, out.getvalue()

    def test_each_chosen_city_is_pulled_from_where_it_stopped(self):
        riyadh, jeddah = choose(RIYADH, JEDDAH)
        last_run = timezone.now() - timedelta(hours=2)
        SyncProgress.objects.create(task="requests", city=riyadh, checkpoint=last_run)
        started = timezone.now()
        seen, output = self._run()

        self.assertEqual([name for name, _ in seen], [RIYADH, JEDDAH])
        self.assertEqual(seen[0][1], last_run - sync_runner.OVERLAP)
        # A city added now has nothing synced yet, so it reaches back the full month.
        self.assertLess(abs(seen[1][1] - (started - sync_runner.LOOKBACK)), timedelta(seconds=30))
        for city in (riyadh, jeddah):
            self.assertGreaterEqual(SyncProgress.objects.get(task="requests", city=city).checkpoint, started)
        self.assertIn("اكتملت مزامنة 2 مدن! محفوظ: 4 | محدّث: 2", output)

    def test_a_failure_names_its_city_and_keeps_that_city_checkpoint(self):
        riyadh, jeddah = choose(RIYADH, JEDDAH)
        with self.assertRaisesMessage(CommandError, f"{JEDDAH}: فشل في جلب الطلبات من ديل أب"):
            self._run(failing=JEDDAH)
        self.assertIsNotNone(SyncProgress.objects.get(task="requests", city=riyadh).checkpoint)
        self.assertIsNone(SyncProgress.objects.get(task="requests", city=jeddah).checkpoint)

    def test_failed_requests_in_one_city_do_not_hold_back_another(self):
        riyadh, jeddah = choose(RIYADH, JEDDAH)
        _, output = self._run(errors_in=RIYADH)
        self.assertIn(f"{RIYADH}: فشل 1 طلب (ValueError: 1)", output)
        self.assertIsNone(SyncProgress.objects.get(task="requests", city=riyadh).checkpoint)
        self.assertIsNotNone(SyncProgress.objects.get(task="requests", city=jeddah).checkpoint)

    def test_nothing_is_asked_when_no_chosen_city_is_on_dealapp(self):
        choose(HOFUF)
        seen, output = self._run()
        self.assertEqual(seen, [])
        self.assertIn("لا توجد مدينة مختارة متاحة في ديل أب", output)


class AdsPerCityTests(TestCase):
    def test_each_chosen_city_is_pulled_and_keeps_its_own_checkpoint(self):
        riyadh, jeddah = choose(RIYADH, JEDDAH)
        seen = []

        async def fake_fetch(command, cutoff, oldest_created, limit=None):
            seen.append(command.city.dealapp_id)
            if command.city.name == JEDDAH:
                command.failure = "توكن ديل أب انتهت صلاحيته أو غير صحيح"
            return {"saved": 1, "updated": 0}

        with mock.patch.object(sync_ads.Command, "TOKEN", "test-token"), \
                mock.patch.object(sync_ads.Command, "fetch_and_sync_ads", fake_fetch), \
                self.assertRaisesMessage(CommandError, f"{JEDDAH}: توكن ديل أب"):
            call_command("sync_ads", stdout=StringIO())
        self.assertEqual(seen, [riyadh.dealapp_id, jeddah.dealapp_id])
        self.assertIsNotNone(SyncProgress.objects.get(task="ads", city=riyadh).checkpoint)
        self.assertIsNone(SyncProgress.objects.get(task="ads", city=jeddah).checkpoint)


class RequestsCityFieldsTests(TransactionTestCase):
    # The sync saves through the async ORM on another thread, outside a TestCase transaction,
    # and the catalog the migration loaded is gone after another such test, so it is made here.
    def test_requests_are_asked_for_and_saved_under_their_own_city(self):
        SyncCity.objects.all().delete()
        SyncCity.objects.create(name=RIYADH, dealapp_id="1" * 24, is_selected=True)
        SyncCity.objects.create(name=JEDDAH, dealapp_id="2" * 24, is_selected=True)
        asked = []

        async def fake_page(command, client, normal_page, serious_page, retry=0):
            asked.append(command.city.dealapp_id)
            own = request_item(len(asked), city={"name_ar": command.city.name}, createdAt=timezone.now().isoformat())
            # DealApp answering with another city's request: it must not be saved under this one.
            stray = request_item(len(asked) + 50, city={"name_ar": "الدمام"}, createdAt=timezone.now().isoformat())
            return {"hasNextNormalPage": False, "data": [own, stray]}

        with mock.patch.object(sync_requests.Command, "TOKEN", "test-token"), \
                mock.patch.object(sync_requests.Command, "safe_fetch", fake_page), \
                mock.patch.object(sync_requests, "human_delay", mock.AsyncMock()):
            call_command("sync_requests", no_phones=True, stdout=StringIO())

        self.assertEqual(asked, ["1" * 24, "2" * 24])
        self.assertEqual(
            sorted(PropertyRequest.objects.values_list("city", "region")),
            sorted([(RIYADH, "منطقة الرياض"), (JEDDAH, "")]),
        )


@override_settings(DEALAPP_TOKEN="test-token")
class MarketingPerCityTests(TestCase):
    def _run(self, owners_by_city):
        cities = {city.dealapp_id: city.name for city in SyncCity.objects.filter(is_selected=True)}

        def fake_get(command, client, endpoint, params):
            rows = owners_by_city[cities[params["city"]]] if endpoint == "marketing-requests" else []
            return page(rows if params["page"] == 1 else [])

        with mock.patch.object(marketing.Command, "_get", fake_get), \
                mock.patch.object(marketing.Command, "_download_photos"), \
                mock.patch.object(marketing.time, "sleep"):
            call_command("sync_dealapp_marketing", stdout=StringIO())

    def test_reading_one_city_to_the_end_only_takes_out_that_city_listings(self):
        choose(RIYADH, JEDDAH)
        jeddah = {"name_ar": JEDDAH}
        jeddah_rows = [entry("e" * 24, Property.OWNER, city=jeddah), entry("f" * 24, Property.OWNER, city=jeddah)]
        self._run({RIYADH: [entry("a" * 24, Property.OWNER), entry("d" * 24, Property.OWNER)], JEDDAH: jeddah_rows})
        self.assertEqual(Property.objects.get(external_id="e" * 24).city, JEDDAH)

        SyncProgress.objects.filter(task="marketing").update(last_full_scan_at=timezone.now() - timedelta(days=2))
        self._run({RIYADH: [entry("a" * 24, Property.OWNER)], JEDDAH: jeddah_rows})
        active = set(Property.objects.filter(is_active=True).values_list("external_id", flat=True))
        self.assertEqual(active, {"a" * 24, "e" * 24, "f" * 24})
        self.assertEqual(SyncProgress.objects.filter(task="marketing", checkpoint__isnull=False).count(), 2)


class AqarPerCityTests(TransactionTestCase):
    def setUp(self):
        SyncCity.objects.all().delete()
        self.riyadh = SyncCity.objects.create(name=RIYADH, aqar_id=21, is_selected=True)
        self.jeddah = SyncCity.objects.create(name=JEDDAH, aqar_id=66, is_selected=True)

    def _run(self, site_cities):
        windows = []

        async def fake_cities(command, client):
            command._city_map = site_cities

        async def fake_window(command, client, start, end):
            windows.append(command._target_city_id)
            return True

        with mock.patch.object(sync_ads_aqar.Command, "_load_cities", fake_cities), \
                mock.patch.object(sync_ads_aqar.Command, "_sync_window", fake_window), \
                mock.patch.object(sync_ads_aqar, "delay_between_pages", mock.AsyncMock()):
            call_command("sync_ads_aqar", stdout=StringIO())
        return windows

    def test_new_listings_come_first_for_every_city_then_each_city_scan(self):
        windows = self._run({21: RIYADH, 66: JEDDAH, 18: "الدمام"})
        # One window of new listings per city, then thirty daily windows of each city's scan.
        self.assertEqual(windows[:2], [21, 66])
        self.assertEqual((windows.count(21), windows.count(66)), (31, 31))
        for city in (self.riyadh, self.jeddah):
            progress = SyncProgress.objects.get(task="aqar", city=city)
            self.assertIsNotNone(progress.checkpoint)
            self.assertIsNotNone(progress.last_full_scan_at)
            self.assertIsNone(progress.full_scan_cursor)

    def test_the_city_whose_scan_is_older_goes_first(self):
        SyncProgress.objects.create(task="aqar", city=self.riyadh, last_full_scan_at=timezone.now() - timedelta(days=2))
        windows = self._run({21: RIYADH, 66: JEDDAH})
        self.assertEqual(windows[2], 66)

    def test_a_city_the_site_no_longer_lists_stops_the_run_instead_of_pulling_everything(self):
        with self.assertRaisesMessage(CommandError, f"تعذر تحديد معرّف مدينة {JEDDAH} من الموقع"):
            self._run({21: RIYADH})
