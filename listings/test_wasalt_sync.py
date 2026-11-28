import json
from datetime import timedelta
from io import StringIO
from unittest import mock

import httpx
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from listings import wasalt
from listings.management.commands import check_listings, sync_wasalt
from listings.models import Customer, Property, PropertyMatch, PropertyRequest, SyncCity, SyncProgress
from listings.sync_city import WASALT, selected_cities

RIYADH, JEDDAH = "الرياض", "جدة"
RIYADH_ID, JEDDAH_ID = 273, 274
SALE_HOMES = ("sale", "residential")


def listing(number, updated=None, purpose="sale", city_id=RIYADH_ID, **info):
    stamp = (updated or timezone.now()).isoformat()
    return {
        "id": number, "updatedAt": stamp, "publishedAt": stamp, "createdAt": stamp, "floorSize": "377",
        "regaMojDesc": "حي حطين شمال الرياض", "location": {"lon": "46.6", "lat": "24.76"},
        "leadContactInfo": {"ownerName": "عبدالرحمن محمد الفهد"},
        "propertyOwner": {"managedBy": "مكتب الفهد للعقارات", "resEmployee": "", "regaAdvLicNo": "7100347568", "arUserRole": "شركة", "isOwnerProperty": False},
        "propertyFiles": {"images": ["a1.jpg", "b2.jpg"]},
        "attributes": [
            {"key": "noOfBedrooms", "value": 5}, {"key": "noOfBathrooms", "value": 6}, {"key": "completionYear", "value": 4},
        ],
        "propertyInfo": {
            "propertyFor": purpose, "propertySubType": "فيلا", "city": RIYADH, "cityId": city_id, "district": "حطين",
            "title": "فيلا 377 متر مربع", "slug": f"فيلا-377-متر-مربع-{number}", "salePrice": 4_800_000,
            "expectedRent": "", "rentFreq": "", "statusTypeSlug": "approved", **info,
        },
    }


def page_html(entries, pages=1):
    data = {"props": {"pageProps": {"searchResult": {"properties": entries, "totalPages": pages}}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(data, ensure_ascii=False)}</script></html>'


class WasaltReadingTests(SimpleTestCase):
    def test_fields_of_a_sale_listing(self):
        fields = wasalt.listing_fields(listing(6028514))
        self.assertEqual(
            (fields["property_type"], fields["purpose"], fields["district"], fields["price_display"], fields["rent_period"]),
            ("فيلا", "للبيع", "حطين", "4,800,000", ""),
        )
        self.assertEqual((fields["area"], fields["rooms"], fields["bathrooms"], fields["age"]), (377.0, 5, 6, "4 سنة"))
        self.assertEqual(fields["link"], "https://wasalt.sa/property/sale/فيلا-377-متر-مربع-6028514")
        self.assertEqual(
            (fields["license_number"], fields["advertiser_name"], fields["agent_name"], fields["advertiser_type"]),
            ("7100347568", "مكتب الفهد للعقارات", "عبدالرحمن محمد الفهد", "شركة"),
        )
        self.assertEqual(fields["location_url"], "https://www.google.com/maps?q=24.760000,46.600000")
        self.assertIn("حي حطين شمال الرياض", fields["description"])
        self.assertIsNotNone(fields["listed_at"])
        # The number is never read, even from a page that carries it.
        with_number = {**listing(1), "contactDetails": {"phoneNumber": "500000000", "phoneCountryCode": "+966"}}
        self.assertNotIn("500000000", json.dumps(wasalt.listing_fields(with_number), default=str))

    def test_a_rental_takes_the_period_the_advertiser_shows(self):
        monthly = {
            "monthly": {"default_freq": True, "amount": 2200, "freq": "monthly"},
            "yearly": {"default_freq": False, "amount": 26400, "freq": "yearly"},
        }
        self.assertEqual(wasalt.rent_price({"rentFreq": monthly, "expectedRent": 26400}), (2200, "monthly"))
        yearly = {"yearly": {"default_freq": True, "amount": 30000, "freq": "yearly"}}
        fields = wasalt.listing_fields(listing(2, purpose="rent", salePrice=None, expectedRent=30000, rentFreq=yearly))
        self.assertEqual((fields["purpose"], fields["price_display"], fields["rent_period"]), ("للإيجار", "30,000", "annual"))
        self.assertEqual(wasalt.rent_price({"rentFreq": "", "expectedRent": "45000"}), (45000, "annual"))
        self.assertEqual(wasalt.rent_price({"rentFreq": {"weekly": {"default_freq": True, "amount": 900, "freq": "weekly"}}}), (None, ""))

    def test_what_a_listing_does_not_say_is_left_empty_not_guessed(self):
        bare = listing(3, salePrice=None, district="حي الربوة - بقيق", city="بقيق")
        bare.update(floorSize="9007199254740991", attributes=[{"key": "noOfBedrooms", "value": "2 ،3"}], location={}, propertyOwner={})
        fields = wasalt.listing_fields(bare)
        self.assertEqual((fields["price_display"], fields["area"], fields["rooms"], fields["district"]), ("0", None, None, "الربوة"))
        self.assertNotIn("age", fields)
        self.assertNotIn("location_url", fields)
        self.assertEqual(wasalt.listing_fields(listing(4, attributes=None) | {"attributes": [{"key": "completionYear", "value": "جديد"}]})["age"], "جديد")
        for unclear in ({"propertySubType": ""}, {"propertyFor": "auction"}, {"statusTypeSlug": "sold"}):
            self.assertIsNone(wasalt.listing_fields(listing(5, **unclear)), unclear)

    def test_a_list_page_gives_its_listings_and_leaves_projects_out(self):
        project = {"id": 100585, "attributes": []}
        found, pages = wasalt.page_listings(page_html([listing(1), [project, project], project, listing(2)], pages=7))
        self.assertEqual(([item["id"] for item in found], pages), ([1, 2], 7))
        for not_a_list in ("", "<html>Just a moment...</html>", '<script id="__NEXT_DATA__">{"props": {}}</script>', '<script id="__NEXT_DATA__">{</script>'):
            self.assertIsNone(wasalt.page_listings(not_a_list))

    def test_photos_are_asked_for_at_the_size_the_site_shows(self):
        urls = wasalt.photo_urls({"id": 7, "propertyFiles": {"images": ["a1.jpg", "../x", None]}})
        self.assertEqual(urls, ["https://imagedelivery.net/1DNKFJPRaeUdy_j8F7HT3w/production/properties/7/images/a1.jpg/width=800,quality=60,format=auto"])

    def test_cities_are_found_in_the_site_list_under_either_spelling(self):
        self.assertEqual((wasalt.city_id(RIYADH), wasalt.city_id(JEDDAH), wasalt.city_id("جده")), (RIYADH_ID, JEDDAH_ID, JEDDAH_ID))
        self.assertIsNone(wasalt.city_id("مدينة ليست في القائمة"))


class WasaltSyncTests(TestCase):
    def setUp(self):
        self.riyadh = SyncCity.objects.get(name=RIYADH)

    def run_sync(self, lists, **options):
        """lists: {(city id, purpose, kind): [listings of page 1, listings of page 2, ...]}"""
        asked = []

        def fake_page(command, client, purpose, kind, page):
            asked.append((command.site_city, purpose, kind, page))
            pages = lists.get((command.site_city, purpose, kind), [])
            return (pages[page - 1] if page <= len(pages) else []), len(pages)

        out = StringIO()
        with mock.patch.object(sync_wasalt.Command, "_fetch_page", fake_page), \
                mock.patch.object(sync_wasalt.Command, "_download_photos") as photos, \
                mock.patch.object(sync_wasalt.time, "sleep"):
            call_command("sync_wasalt", stdout=out, **options)
        self.photos = photos
        return asked, out.getvalue()

    def test_listings_of_every_list_are_saved_under_the_chosen_city(self):
        rent = listing(2, purpose="rent", salePrice=None, expectedRent=60000, propertySubType="شقة")
        asked, output = self.run_sync({
            (RIYADH_ID, *SALE_HOMES): [[listing(1), listing(3, propertySubType=""), listing(4, city_id=JEDDAH_ID)]],
            (RIYADH_ID, "rent", "residential"): [[rent]],
        })
        self.assertEqual([entry[1:3] for entry in asked], list(sync_wasalt.LISTS))
        sale = Property.objects.get(external_id="wasalt-1")
        self.assertEqual(
            (sale.city, sale.district, sale.property_type, sale.purpose, sale.price_value, sale.license_number),
            (RIYADH, "حطين", "فيلا", "للبيع", 4_800_000, "7100347568"),
        )
        self.assertEqual((sale.listing_kind, sale.advertiser_phone, sale.title), (Property.AD, None, "فيلا للبيع في حطين"))
        self.assertIsNotNone(sale.source_checked_at)
        rented = Property.objects.get(external_id="wasalt-2")
        self.assertEqual((rented.purpose, rented.property_type, rented.price_value), ("للإيجار", "شقة", 60000))
        self.assertEqual(Property.objects.count(), 2)
        self.assertEqual(self.photos.call_count, 2)
        self.assertIn("إعلانات وصلت: جديد 2، محدّث 0، بلا نوع أو غرض واضح 1", output)
        self.assertIsNotNone(SyncProgress.objects.get(task="wasalt", city=self.riyadh).checkpoint)

    def test_a_saved_listing_enters_matching(self):
        request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="C", phone="0590000111"),
            purpose="للبيع", property_type="فيلا", request_type="شراء", city=RIYADH, district="حطين",
        )
        self.run_sync({(RIYADH_ID, *SALE_HOMES): [[listing(1)]]})
        self.assertTrue(PropertyMatch.objects.filter(request=request_obj, property__external_id="wasalt-1").exists())

    def test_reading_stops_at_what_the_last_run_already_saw(self):
        old = timezone.now() - timedelta(days=3)
        SyncProgress.objects.create(task="wasalt", city=self.riyadh, checkpoint=timezone.now() - timedelta(hours=2))
        # A promoted old listing among new ones doesn't end the reading; a page of mostly old ones does.
        pages = [[listing(1), listing(2, updated=old), listing(3)], [listing(4, updated=old), listing(5, updated=old), listing(6)], [listing(7)]]
        asked, _ = self.run_sync({(RIYADH_ID, *SALE_HOMES): pages})
        self.assertEqual([entry[3] for entry in asked if entry[1:3] == SALE_HOMES], [1, 2])
        self.assertEqual(set(Property.objects.values_list("external_id", flat=True)), {"wasalt-1", "wasalt-3", "wasalt-6"})

    def test_a_run_reads_a_set_number_of_pages_and_still_moves_on(self):
        pages = [[listing(number)] for number in range(1, 6)]
        with mock.patch.object(sync_wasalt, "MAX_PAGES", 2):
            asked, output = self.run_sync({(RIYADH_ID, *SALE_HOMES): pages})
        self.assertEqual([entry[3] for entry in asked if entry[1:3] == SALE_HOMES], [1, 2])
        self.assertIn("أقسام بلغت حد الصفحات (2) 1", output)
        self.assertIsNotNone(SyncProgress.objects.get(task="wasalt").checkpoint)

    def test_only_chosen_cities_the_site_lists_are_pulled_each_with_its_own_checkpoint(self):
        SyncCity.objects.filter(name=JEDDAH).update(is_selected=True)
        SyncCity.objects.create(name="مدينة ليست في القائمة", is_selected=True)
        self.assertEqual([city.name for city in selected_cities(WASALT)], [RIYADH, JEDDAH])
        asked, _ = self.run_sync({
            (RIYADH_ID, *SALE_HOMES): [[listing(1)]],
            (JEDDAH_ID, *SALE_HOMES): [[listing(2, city_id=JEDDAH_ID, city=JEDDAH)]],
        })
        self.assertEqual({entry[0] for entry in asked}, {RIYADH_ID, JEDDAH_ID})
        self.assertEqual(set(Property.objects.values_list("city", flat=True)), {RIYADH, JEDDAH})
        self.assertEqual(SyncProgress.objects.filter(task="wasalt", checkpoint__isnull=False).count(), 2)

    def test_an_employee_correction_survives_the_next_sync(self):
        self.run_sync({(RIYADH_ID, *SALE_HOMES): [[listing(1)]]})
        Property.objects.update(district="الملقا", staff_edited_fields=["district"])
        _, output = self.run_sync({(RIYADH_ID, *SALE_HOMES): [[listing(1)]]})
        self.assertEqual(Property.objects.get().district, "الملقا")
        self.assertIn("إعلانات وصلت: جديد 0، محدّث 1", output)

    def test_a_trial_run_takes_a_few_from_each_list_and_does_not_move_the_checkpoint(self):
        self.run_sync({
            (RIYADH_ID, *SALE_HOMES): [[listing(1), listing(2)]],
            (RIYADH_ID, "rent", "residential"): [[listing(3, purpose="rent"), listing(4, purpose="rent")]],
        }, limit=1)
        self.assertEqual(set(Property.objects.values_list("external_id", flat=True)), {"wasalt-1", "wasalt-3"})
        self.assertIsNone(SyncProgress.objects.get(task="wasalt").checkpoint)

    def test_a_refusal_stops_at_once_and_keeps_the_checkpoint(self):
        calls = []

        def refused(command, client, purpose, kind, page):
            calls.append(1)
            raise sync_wasalt.Refused("وصلت رفض الطلب (403)")

        with mock.patch.object(sync_wasalt.Command, "_fetch_page", refused), mock.patch.object(sync_wasalt.time, "sleep"), \
                self.assertRaisesMessage(CommandError, f"{RIYADH}: وصلت رفض الطلب (403)"):
            call_command("sync_wasalt", stdout=StringIO())
        self.assertEqual(len(calls), 1)
        self.assertIsNone(SyncProgress.objects.get(task="wasalt").checkpoint)

    def test_a_page_from_another_city_stops_the_run(self):
        with self.assertRaisesMessage(CommandError, "فلتر المدينة لا يعمل"):
            self.run_sync({(RIYADH_ID, *SALE_HOMES): [[listing(1, city_id=JEDDAH_ID)]]})
        self.assertFalse(Property.objects.exists())


class WasaltRequestTests(SimpleTestCase):
    def _fetch(self, handler, page=2):
        command = sync_wasalt.Command(stdout=StringIO(), stderr=StringIO())
        command.city, command.site_city = SyncCity(name=RIYADH), RIYADH_ID
        with httpx.Client(transport=httpx.MockTransport(handler)) as client, mock.patch.object(sync_wasalt.time, "sleep"):
            return command._fetch_page(client, "rent", "residential", page)

    def test_a_list_is_asked_for_newest_first_under_our_own_identity(self):
        seen = {}

        def handler(request):
            seen.update(agent=request.headers["user-agent"], path=request.url.path, query=dict(request.url.params))
            return httpx.Response(200, text=page_html([listing(1)], pages=9))

        found, pages = self._fetch(handler)
        self.assertEqual(([item["id"] for item in found], pages), ([1], 9))
        self.assertEqual((seen["agent"], seen["path"]), ("RehletElezzSync/1.0", "/rent/search"))
        self.assertEqual(seen["query"], {
            "type": "residential", "countryId": "1", "cityId": "273", "propertyFor": "rent", "sort": "publishedAt_desc", "page": "2",
        })
        self._fetch(handler, page=1)
        self.assertNotIn("page", seen["query"])

    def test_a_refusal_or_a_challenge_is_not_pushed_against(self):
        answers = (
            httpx.Response(401), httpx.Response(403), httpx.Response(429),
            httpx.Response(200, headers={"cf-mitigated": "challenge"}, text="<html>Just a moment...</html>"),
        )
        for answer in answers:
            calls = []

            def handler(request):
                calls.append(1)
                return answer

            with self.assertRaises(sync_wasalt.Refused):
                self._fetch(handler)
            self.assertEqual(len(calls), 1, answer.status_code)

    def test_a_passing_server_error_is_tried_again_and_a_page_without_a_list_is_named(self):
        answers = [httpx.Response(503), httpx.Response(200, text=page_html([]))]
        self.assertEqual(self._fetch(lambda request: answers.pop(0)), ([], 1))
        with self.assertRaisesMessage(sync_wasalt.Refused, "رد غير متوقع من وصلت"):
            self._fetch(lambda request: httpx.Response(200, text="<html></html>"))


class WasaltSourceCheckTests(TestCase):
    def _check(self, status):
        asked = []

        def handler(request):
            asked.append((request.method, request.headers["user-agent"], request.url.path))
            return httpx.Response(status)

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            return check_listings.Command()._check_wasalt(client, "wasalt-55"), asked

    def test_only_a_plain_not_found_ends_a_listing_and_only_its_status_is_asked_for(self):
        prop = Property.objects.create(title="t", external_id="wasalt-55", city=RIYADH, link="https://wasalt.sa/property/sale/x-55")
        result, asked = self._check(404)
        self.assertEqual((result, asked), (check_listings.ENDED, [("HEAD", "RehletElezzSync/1.0", "/property/sale/x-55")]))
        for status, expected in ((200, check_listings.LIVE), (410, check_listings.ENDED), (500, check_listings.UNKNOWN),
                                 (403, check_listings.STOP), (429, check_listings.STOP)):
            self.assertEqual(self._check(status)[0], expected, status)
        Property.objects.filter(pk=prop.pk).update(link="")
        self.assertEqual(self._check(404), (check_listings.UNKNOWN, []))

    def test_wasalt_listings_are_checked_as_wasalt_and_not_as_another_source(self):
        Property.objects.create(title="t", external_id="wasalt-55", city=RIYADH)
        command = check_listings.Command()
        self.assertEqual([external_id for _, external_id in command._batch("wasalt")], ["wasalt-55"])
        for source in ("aqar", "dealapp"):
            self.assertEqual(command._batch(source), [])
