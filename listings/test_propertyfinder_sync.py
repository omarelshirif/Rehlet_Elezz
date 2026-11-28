import json
from datetime import timedelta
from io import StringIO
from unittest import mock
from urllib.parse import unquote

import httpx
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from listings import propertyfinder
from listings.management.commands import check_listings, sync_propertyfinder
from listings.models import Customer, Property, PropertyMatch, PropertyRequest, SyncCity, SyncProgress

RIYADH, JEDDAH = "الرياض", "جدة"


def listing(number, listed=None, city=RIYADH, **fields):
    return {
        "id": str(number), "property_type": "شقة", "offering_type": "للبيع", "is_available": True,
        "price": {"value": 1_190_000, "currency": "SAR", "period": "sell", "is_hidden": False},
        "title": "شقة ثلاث غرف", "description": "شقة جديدة قريبة من الخدمات", "amenity_names": ["كهرباء", "مياه"],
        "size": {"value": 104, "unit": "sqm"}, "bedrooms_value": 3, "bathrooms_value": 3, "rera": "7201224932",
        "listed_date": (listed or timezone.now()).isoformat(),
        "share_url": f"https://www.propertyfinder.sa/ar/plp/buy/apartment-for-sale-{number}.html",
        "location": {"name": "الندى", "type": "DISTRICT", "coordinates": {"lat": 24.81, "lon": 46.76}},
        "location_tree": [
            {"name": city, "type": "REGION"}, {"name": city, "type": "CITY"}, {"name": "الندى", "type": "DISTRICT"},
        ],
        "images": [{"small": "https://static.example/s.jpg", "medium": "https://static.example/m.jpg"}, {"medium": "/relative.jpg"}],
        "broker": {"name": "شركة اتحاد فيئ للعقارات", "phone": "+966110000000"}, "agent": {"name": "Sales Team"},
        "contact_options": [
            {"type": "email", "value": ""}, {"type": "phone", "value": "+966500000001", "link": "tel:+966500000001"},
            {"type": "whatsapp", "value": "+966500000002"},
        ],
        **fields,
    }


def page_html(properties, pages=1, place=RIYADH):
    entries = [{"listing_type": "property", "property": item} for item in properties]
    entries.insert(1, {"listing_type": "project_recommendation", "property": None})
    data = {"props": {"pageProps": {
        "location": {"name": place}, "searchResult": {"listings": entries, "meta": {"page_count": pages}},
    }}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(data, ensure_ascii=False)}</script></html>'


class PropertyFinderReadingTests(SimpleTestCase):
    def test_fields_of_a_sale_listing(self):
        fields = propertyfinder.listing_fields(listing(52524120))
        self.assertEqual(
            (fields["property_type"], fields["purpose"], fields["city"], fields["district"], fields["price_display"], fields["rent_period"]),
            ("شقة", "للبيع", RIYADH, "الندى", "1,190,000", ""),
        )
        self.assertEqual((fields["area"], fields["rooms"], fields["bathrooms"], fields["license_number"]), (104.0, 3, 3, "7201224932"))
        self.assertEqual((fields["advertiser_name"], fields["agent_name"]), ("شركة اتحاد فيئ للعقارات", "Sales Team"))
        self.assertEqual(fields["link"], "https://www.propertyfinder.sa/ar/plp/buy/apartment-for-sale-52524120.html")
        self.assertEqual(fields["location_url"], "https://www.google.com/maps?q=24.810000,46.760000")
        self.assertEqual((fields["description"], fields["features"]), ("شقة ثلاث غرف\nشقة جديدة قريبة من الخدمات", "كهرباء، مياه"))
        self.assertIsNotNone(fields["listed_at"])

    def test_the_number_kept_is_the_one_the_page_shows_as_its_call_link(self):
        self.assertEqual(propertyfinder.listing_fields(listing(1))["advertiser_phone"], "+966500000001")
        only_whatsapp = listing(2, contact_options=[{"type": "phone", "value": ""}, {"type": "whatsapp", "value": "+966500000002"}])
        self.assertEqual(propertyfinder.contact_number(only_whatsapp), "+966500000002")
        for options in (None, [], [{"type": "phone", "value": "اتصل بنا"}], [{"type": "email", "value": "a@b.sa"}]):
            self.assertNotIn("advertiser_phone", propertyfinder.listing_fields(listing(3, contact_options=options)), options)

    def test_a_rental_keeps_its_period_and_a_weekly_price_is_not_taken_for_a_yearly_one(self):
        rent = {"offering_type": "للايجار", "price": {"value": 75_000, "period": "yearly", "is_hidden": False}}
        fields = propertyfinder.listing_fields(listing(4, **rent))
        self.assertEqual((fields["purpose"], fields["price_display"], fields["rent_period"]), ("للإيجار", "75,000", "annual"))
        weekly = propertyfinder.listing_fields(listing(5, offering_type="تجاري للايجار", price={"value": 900, "period": "weekly"}))
        self.assertEqual((weekly["purpose"], weekly["price_display"], weekly["rent_period"]), ("للإيجار", "0", ""))
        hidden = propertyfinder.listing_fields(listing(6, price={"value": 5_000_000, "period": "sell", "is_hidden": True}))
        self.assertEqual(hidden["price_display"], "0")

    def test_kinds_are_written_as_the_platform_writes_them_and_unclear_listings_are_left_out(self):
        for theirs, ours in (("طابق كامل", "دور"), ("عمارة بالكامل", "عمارة"), ("فيلا", "فيلا"), ("أرض", "أرض")):
            self.assertEqual(propertyfinder.listing_fields(listing(7, property_type=theirs))["property_type"], ours)
        for unclear in ({"property_type": ""}, {"offering_type": "مشروع"}, {"is_available": False}):
            self.assertIsNone(propertyfinder.listing_fields(listing(8, **unclear)), unclear)
        bare = propertyfinder.listing_fields(listing(9, size=None, bedrooms_value=None, location={}, amenity_names=[], rera=""))
        self.assertEqual((bare["area"], bare["rooms"], bare["features"], bare["license_number"], bare["district"]), (None, None, None, None, "الندى"))
        self.assertNotIn("location_url", bare)

    def test_a_list_page_gives_its_listings_pages_and_place_and_leaves_projects_out(self):
        found, pages, place = propertyfinder.page_listings(page_html([listing(1), listing(2)], pages=50))
        self.assertEqual(([item["id"] for item in found], pages, place), (["1", "2"], 50, RIYADH))
        for not_a_list in ("", "<html>Access denied</html>", '<script id="__NEXT_DATA__">{"props": {}}</script>'):
            self.assertIsNone(propertyfinder.page_listings(not_a_list))

    def test_a_list_is_addressed_by_city_with_only_a_page_number(self):
        self.assertEqual(unquote(propertyfinder.list_url("sale", RIYADH)), "https://www.propertyfinder.sa/ar/للبيع/الرياض/عقارات-للبيع.html")
        self.assertEqual(
            unquote(propertyfinder.list_url("rent", "مكة المكرمة", 3)),
            "https://www.propertyfinder.sa/ar/للايجار/مكة-المكرمة/عقارات-للايجار.html?page=3",
        )
        # Nothing robots.txt forbids: no search address and no sorting or filtering query.
        for url in (propertyfinder.list_url("sale", RIYADH, 2), propertyfinder.list_url("rent", RIYADH)):
            self.assertNotRegex(url, r"search|ob=|[?&](c|l|city|category)=|&")
        self.assertEqual(propertyfinder.photo_urls(listing(1)), ["https://static.example/m.jpg"])


class PropertyFinderSyncTests(TestCase):
    def setUp(self):
        self.riyadh = SyncCity.objects.get(name=RIYADH)

    def run_sync(self, lists, **options):
        """lists: {(city name, purpose): [listings of page 1, listings of page 2, ...]}"""
        asked = []

        def fake_page(command, client, purpose, page):
            asked.append((command.city.name, purpose, page))
            if (command.city.name, purpose) not in lists and command.city.name not in {city for city, _ in lists}:
                raise sync_propertyfinder.NotListed()
            pages = lists.get((command.city.name, purpose), [])
            return (pages[page - 1] if page <= len(pages) else []), len(pages)

        out = StringIO()
        with mock.patch.object(sync_propertyfinder.Command, "_fetch_page", fake_page), \
                mock.patch.object(sync_propertyfinder.Command, "_download_photos") as photos, \
                mock.patch.object(sync_propertyfinder.time, "sleep"):
            call_command("sync_propertyfinder", stdout=out, **options)
        self.photos = photos
        return asked, out.getvalue()

    def test_both_lists_are_saved_under_the_chosen_city_with_the_shown_number(self):
        rent = listing(2, offering_type="للايجار", price={"value": 84_000, "period": "yearly"}, property_type="طابق كامل")
        asked, output = self.run_sync({
            (RIYADH, "sale"): [[listing(1), listing(3, property_type=""), listing(4, city=JEDDAH)]],
            (RIYADH, "rent"): [[rent]],
        })
        self.assertEqual(asked, [(RIYADH, "sale", 1), (RIYADH, "rent", 1)])
        sale = Property.objects.get(external_id="pf-1")
        self.assertEqual(
            (sale.city, sale.district, sale.property_type, sale.purpose, sale.price_value, sale.license_number, sale.advertiser_phone),
            (RIYADH, "الندى", "شقة", "للبيع", 1_190_000, "7201224932", "+966500000001"),
        )
        self.assertEqual((sale.listing_kind, sale.title), (Property.AD, "شقة للبيع في الندى"))
        rented = Property.objects.get(external_id="pf-2")
        self.assertEqual((rented.purpose, rented.property_type, rented.price_value, rented.rent_period), ("للإيجار", "دور", 84_000, "annual"))
        self.assertEqual(Property.objects.count(), 2)
        self.assertEqual(self.photos.call_count, 2)
        self.assertIn("إعلانات بروبرتي فايندر: جديد 2، محدّث 0، بلا نوع أو غرض واضح 1", output)

    def test_a_saved_listing_enters_matching(self):
        request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="C", phone="0590000111"),
            purpose="للبيع", property_type="شقة", request_type="شراء", city=RIYADH, district="الندى",
        )
        self.run_sync({(RIYADH, "sale"): [[listing(1)]]})
        self.assertTrue(PropertyMatch.objects.filter(request=request_obj, property__external_id="pf-1").exists())

    def test_the_first_run_reads_each_list_to_its_end_and_records_the_full_reading(self):
        old = timezone.now() - timedelta(days=200)
        asked, output = self.run_sync({(RIYADH, "sale"): [[listing(1)], [listing(2, listed=old)], [listing(3, listed=old)]]})
        self.assertEqual([page for _, purpose, page in asked if purpose == "sale"], [1, 2, 3])
        self.assertEqual(Property.objects.count(), 3)
        self.assertIn("مراجعة كاملة", output)
        progress = SyncProgress.objects.get(task="propertyfinder", city=self.riyadh)
        self.assertIsNotNone(progress.checkpoint)
        self.assertIsNotNone(progress.last_full_scan_at)

    def test_between_full_readings_a_run_stops_at_what_the_last_one_saw(self):
        now, old = timezone.now(), timezone.now() - timedelta(days=9)
        SyncProgress.objects.create(task="propertyfinder", city=self.riyadh, checkpoint=now - timedelta(hours=2), last_full_scan_at=now - timedelta(hours=2))
        # Promoted old listings open the first page; a page of mostly old ones ends the reading.
        pages = [[listing(1, listed=old), listing(2), listing(3)], [listing(4, listed=old), listing(5, listed=old), listing(6)], [listing(7)]]
        asked, output = self.run_sync({(RIYADH, "sale"): pages})
        self.assertEqual([page for _, purpose, page in asked if purpose == "sale"], [1, 2])
        self.assertEqual(set(Property.objects.values_list("external_id", flat=True)), {"pf-2", "pf-3", "pf-6"})
        self.assertNotIn("مراجعة كاملة", output)

    def test_a_full_reading_takes_out_what_it_has_not_seen_for_days(self):
        long_ago = timezone.now() - sync_propertyfinder.ENDED_AFTER - timedelta(hours=1)
        for external_id, city, seen in (("pf-7", RIYADH, long_ago), ("pf-8", RIYADH, timezone.now()), ("pf-9", JEDDAH, long_ago), ("wasalt-7", RIYADH, long_ago)):
            Property.objects.create(title="t", external_id=external_id, city=city, source_checked_at=seen)
        _, output = self.run_sync({(RIYADH, "sale"): [[listing(1)]]})
        self.assertEqual(set(Property.objects.filter(is_active=False).values_list("external_id", flat=True)), {"pf-7"})
        self.assertIn("انتهى 1", output)

    def test_nothing_is_taken_out_when_a_list_was_cut_short_or_the_run_only_looked_for_new_ones(self):
        long_ago = timezone.now() - sync_propertyfinder.ENDED_AFTER - timedelta(hours=1)
        Property.objects.create(title="t", external_id="pf-7", city=RIYADH, source_checked_at=long_ago)
        with mock.patch.object(sync_propertyfinder, "MAX_FULL_PAGES", 1):
            _, output = self.run_sync({(RIYADH, "sale"): [[listing(1)], [listing(2)]]})
        self.assertTrue(Property.objects.get(external_id="pf-7").is_active)
        self.assertIn("قوائم بلغت حد الصفحات 1", output)
        self.run_sync({(RIYADH, "sale"): [[listing(1)]]})  # Within a day of the full reading.
        self.assertTrue(Property.objects.get(external_id="pf-7").is_active)

    def test_a_city_the_site_does_not_list_is_skipped_without_failing(self):
        SyncCity.objects.filter(name=JEDDAH).update(is_selected=True)
        asked, output = self.run_sync({(RIYADH, "sale"): [[listing(1)]]})
        self.assertIn((JEDDAH, "sale", 1), asked)
        self.assertIn("مدن غير موجودة في الموقع 1", output)
        self.assertIsNone(SyncProgress.objects.get(task="propertyfinder", city__name=JEDDAH).checkpoint)
        self.assertIsNotNone(SyncProgress.objects.get(task="propertyfinder", city=self.riyadh).checkpoint)

    def test_an_employee_correction_survives_the_next_sync(self):
        self.run_sync({(RIYADH, "sale"): [[listing(1)]]})
        Property.objects.update(district="الملقا", staff_edited_fields=["district"])
        self.run_sync({(RIYADH, "sale"): [[listing(1)]]})
        self.assertEqual(Property.objects.get().district, "الملقا")

    def test_a_trial_run_takes_a_few_from_each_list_and_does_not_move_the_progress(self):
        rent = {"offering_type": "للايجار", "price": {"value": 84_000, "period": "yearly"}}
        self.run_sync({
            (RIYADH, "sale"): [[listing(1), listing(2)]], (RIYADH, "rent"): [[listing(3, **rent), listing(4, **rent)]],
        }, limit=1)
        self.assertEqual(set(Property.objects.values_list("external_id", flat=True)), {"pf-1", "pf-3"})
        progress = SyncProgress.objects.get(task="propertyfinder")
        self.assertEqual((progress.checkpoint, progress.last_full_scan_at), (None, None))

    def test_a_refusal_stops_at_once_and_keeps_the_progress(self):
        calls = []

        def refused(command, client, purpose, page):
            calls.append(1)
            raise sync_propertyfinder.Refused("بروبرتي فايندر رفض الطلب (403)")

        with mock.patch.object(sync_propertyfinder.Command, "_fetch_page", refused), mock.patch.object(sync_propertyfinder.time, "sleep"), \
                self.assertRaisesMessage(CommandError, f"{RIYADH}: بروبرتي فايندر رفض الطلب (403)"):
            call_command("sync_propertyfinder", stdout=StringIO())
        self.assertEqual(len(calls), 1)
        self.assertIsNone(SyncProgress.objects.get(task="propertyfinder").last_full_scan_at)

    def test_the_daily_source_check_never_asks_about_these_listings(self):
        Property.objects.create(title="t", external_id="pf-52524120", city=RIYADH, link="https://www.propertyfinder.sa/ar/plp/buy/x-52524120.html")
        for source in check_listings.Command.SOURCES:
            self.assertEqual(check_listings.Command()._batch(source), [], source)


class PropertyFinderRequestTests(SimpleTestCase):
    def _command(self):
        command = sync_propertyfinder.Command(stdout=StringIO(), stderr=StringIO())
        command.city = SyncCity(name=RIYADH)
        return command

    def _fetch(self, handler, page=2):
        with httpx.Client(transport=httpx.MockTransport(handler)) as client, mock.patch.object(sync_propertyfinder.time, "sleep"):
            return self._command()._fetch_page(client, "rent", page)

    def test_a_list_page_is_asked_for_under_our_own_identity(self):
        seen = {}

        def handler(request):
            seen.update(agent=request.headers["user-agent"], url=unquote(str(request.url)))
            return httpx.Response(200, text=page_html([listing(1)], pages=26))

        found, pages = self._fetch(handler)
        self.assertEqual(([item["id"] for item in found], pages), (["1"], 26))
        self.assertEqual(seen, {"agent": "RehletElezzSync/1.0", "url": "https://www.propertyfinder.sa/ar/للايجار/الرياض/عقارات-للايجار.html?page=2"})

    def test_a_refusal_or_a_challenge_is_not_pushed_against(self):
        for answer in (httpx.Response(401), httpx.Response(403), httpx.Response(429), httpx.Response(200, headers={"cf-mitigated": "challenge"})):
            calls = []

            def handler(request):
                calls.append(1)
                return answer

            with self.assertRaises(sync_propertyfinder.Refused):
                self._fetch(handler)
            self.assertEqual(len(calls), 1, answer.status_code)

    def test_a_city_the_site_has_no_list_for_is_told_apart_from_a_refusal(self):
        for answer in (httpx.Response(404), httpx.Response(301, headers={"location": "/ar"}), httpx.Response(200, text=page_html([listing(1)], place="جدة"))):
            with self.assertRaises(sync_propertyfinder.NotListed):
                self._fetch(lambda request: answer)

    def test_a_passing_server_error_is_tried_again_and_a_page_without_a_list_is_named(self):
        answers = [httpx.Response(503), httpx.Response(200, text=page_html([]))]
        self.assertEqual(self._fetch(lambda request: answers.pop(0)), ([], 1))
        with self.assertRaisesMessage(sync_propertyfinder.Refused, "رد غير متوقع من بروبرتي فايندر"):
            self._fetch(lambda request: httpx.Response(200, text="<html></html>"))

    def test_photos_that_refuse_us_are_left_alone_after_the_first(self):
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(403)

        item = listing(1, images=[{"medium": "https://static.example/a.jpg"}, {"medium": "https://static.example/b.jpg"}])
        with httpx.Client(transport=httpx.MockTransport(handler)) as client, mock.patch.object(sync_propertyfinder.time, "sleep"):
            self._command()._download_photos(client, None, item)
        self.assertEqual(len(calls), 1)
