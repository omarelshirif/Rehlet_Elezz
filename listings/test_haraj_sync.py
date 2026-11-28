from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from listings import haraj, sync_runner
from listings.management.commands import sync_haraj
from listings.management.commands.check_listings import Command as CheckCommand
from listings.models import Customer, Property, PropertyMatch, PropertyRequest, SyncCity, SyncProgress

RIYADH, JEDDAH = "الرياض", "جدة"


def post(number, updated=None, **fields):
    stamp = int((updated or timezone.now()).timestamp())
    return {
        "id": number, "title": "للبيع شقة دور ارضي 980.000ر.س حي النرجس", "postDate": stamp, "updateDate": stamp,
        "authorUsername": "seller", "authorId": 77, "URL": f"11{number}/شقة/", "bodyTEXT": f"شقة 4 غرف {haraj.HIDDEN_NUMBER_NOTE}",
        "city": RIYADH, "geoNeighborhood": "حي النرجس", "tags": ["حراج العقار", "شقق للبيع", "شقق للبيع في حي النرجس في الرياض"],
        "imagesList": ["https://mimg6cdn.haraj.com.sa/a.jpg"], **fields,
    }


class HarajPostReadingTests(SimpleTestCase):
    def test_kind_and_purpose_come_from_a_tag_that_says_both(self):
        self.assertEqual(haraj.kind_and_purpose(["حراج العقار", "شقق للايجار"]), ("شقة", "للإيجار"))
        self.assertEqual(haraj.kind_and_purpose(["أراضي للبيع"]), ("أرض", "للبيع"))
        self.assertEqual(haraj.kind_and_purpose(["فلل للبيع في حي قرطبة في الرياض", "فلل للبيع"]), ("فيلا", "للبيع"))

    def test_a_post_whose_tags_do_not_say_what_it_is_is_not_guessed(self):
        for tags in ([], None, ["حراج العقار"], ["شقق للبيع في حي قرطبة في الرياض"], ["سيارات للبيع"], ["شقق"]):
            self.assertIsNone(haraj.kind_and_purpose(tags), tags)
        self.assertIsNone(haraj.listing_fields(post(1, tags=["حراج العقار"])))

    def test_a_price_is_read_only_when_stated_with_a_currency_or_a_unit(self):
        self.assertEqual(haraj.price_in("للبيع شقة 980.000ر.س حي النرجس"), 980_000)
        self.assertEqual(haraj.price_in("فيلا ب 85,000,000 ريال"), 85_000_000)
        self.assertEqual(haraj.price_in("دور للإيجار ٦٧٠ الف"), 670_000)
        self.assertEqual(haraj.price_in("أرض 1.2 مليون"), 1_200_000)
        for text in ("شقة 4 غرف مساحة 300 متر", "على شارع 20", "جوال 0500000000", "", None, "السعر 3 ريال"):
            self.assertIsNone(haraj.price_in(text), text)

    def test_fields_of_a_post(self):
        fields = haraj.listing_fields(post(193510927, title="للبيع شقة 150 متر 980.000ر.س"))
        self.assertEqual(
            (fields["property_type"], fields["purpose"], fields["district"], fields["price_display"], fields["area"], fields["rooms"]),
            ("شقة", "للبيع", "النرجس", "980,000", 150, 4),
        )
        self.assertEqual(fields["link"], "https://haraj.com.sa/11193510927/شقة/")
        self.assertEqual(fields["advertiser_name"], "seller")
        self.assertNotIn("رقم الجوال يظهر", fields["description"])
        self.assertEqual(haraj.listing_fields(post(1, title="شقة للبيع"))["price_display"], "0")

    def test_posts_asking_for_a_property_are_told_apart(self):
        self.assertTrue(haraj.is_request({"title": " مطلوب شقة للايجار"}))
        self.assertFalse(haraj.is_request({"title": "شقة للبيع مطلوب فيها 900 الف"}))


class HarajSyncTests(TestCase):
    def setUp(self):
        self.riyadh = SyncCity.objects.get(name=RIYADH)

    def run_sync(self, pages, **options):
        """pages: {city name: [posts of page 1, posts of page 2, ...]}"""
        asked = []

        def fake_page(command, client, page):
            asked.append((command.city.name, page))
            city_pages = pages.get(command.city.name, [])
            return (city_pages[page - 1] if page <= len(city_pages) else []), page < len(city_pages)

        out = StringIO()
        with mock.patch.object(sync_haraj.Command, "_fetch_page", fake_page), \
                mock.patch.object(sync_haraj.Command, "_download_photos") as photos, \
                mock.patch.object(sync_haraj.time, "sleep"):
            call_command("sync_haraj", stdout=out, **options)
        self.photos = photos
        return asked, out.getvalue()

    def test_offers_are_saved_and_requests_and_unclear_posts_are_left_out(self):
        _, output = self.run_sync({RIYADH: [[
            post(1), post(2, title="مطلوب شقة للايجار"), post(3, tags=["حراج العقار"]), post(4, city="الدمام"),
        ]]})
        prop = Property.objects.get()
        self.assertEqual(
            (prop.external_id, prop.city, prop.district, prop.property_type, prop.purpose, prop.price_value),
            ("haraj-1", RIYADH, "النرجس", "شقة", "للبيع", 980_000),
        )
        self.assertEqual((prop.listing_kind, prop.advertiser_name, prop.link), (Property.AD, "seller", "https://haraj.com.sa/111/شقة/"))
        self.assertIsNotNone(prop.listed_at)
        self.photos.assert_called_once()
        self.assertIn("إعلانات حراج: جديد 1، محدّث 0، بلا نوع أو غرض واضح 1، طلبات «مطلوب» جديدة 1 ومحدّثة 0 (قابل للمطابقة 1)", output)

    def test_a_request_post_is_kept_as_a_customer_request_not_a_listing(self):
        wanted = post(
            5, title="مطلوب شقة للايجار ٤٠ الف", bodyTEXT="ابحث عن شقة 3 غرف وصالة", tags=["حراج العقار"],
            authorUsername="abu_fahad", authorId=901,
        )
        self.run_sync({RIYADH: [[wanted, post(6, title="مطلوب أرض", tags=["حراج العقار"], geoNeighborhood="", authorId=902)]]})
        self.assertFalse(Property.objects.exists())
        request_obj = PropertyRequest.objects.get(external_id="haraj-5")
        self.assertEqual(
            (request_obj.property_type, request_obj.purpose, request_obj.request_type, request_obj.city, request_obj.district),
            ("شقة", "للإيجار", "إيجار", RIYADH, "النرجس"),
        )
        self.assertEqual((request_obj.max_price, request_obj.min_rooms, request_obj.min_livings), (40_000, 3, 1))
        self.assertEqual((request_obj.region, request_obj.is_agency_request, request_obj.link), ("منطقة الرياض", False, "https://haraj.com.sa/115/شقة/"))
        self.assertIn("ابحث عن شقة", request_obj.customer_note)
        self.assertIsNotNone(request_obj.requested_at)
        customer = request_obj.customer
        self.assertEqual((customer.name, customer.external_id, customer.phone, customer.identity), ("abu_fahad", "haraj-901", None, Customer.SEEKER))
        # Nothing in the post says what kind or where: kept for the staff, with those left empty.
        unclear = PropertyRequest.objects.get(external_id="haraj-6")
        self.assertEqual((unclear.property_type, unclear.purpose, unclear.district, unclear.price_display), ("", "", "", "سعر السوق"))

    def test_a_request_matches_listings_and_a_second_post_joins_the_same_customer(self):
        Property.objects.create(
            title="t", external_id="1", city=RIYADH, purpose="للإيجار", property_type="شقة", district="النرجس", image_count=1,
        )
        first = post(5, title="مطلوب شقة للايجار", tags=["شقق للايجار"], authorId=901)
        _, output = self.run_sync({RIYADH: [[first, post(6, title="مطلوب فيلا للبيع", tags=["فلل للبيع"], authorId=901)]]})
        self.assertTrue(PropertyMatch.objects.filter(request__external_id="haraj-5", property__external_id="1").exists())
        self.assertEqual(Customer.objects.filter(external_id="haraj-901").count(), 1)
        self.assertEqual(Customer.objects.get(external_id="haraj-901").requests.count(), 2)
        self.assertIn("طلبات «مطلوب» جديدة 2 ومحدّثة 0 (قابل للمطابقة 2)", output)

    def test_a_request_is_for_the_districts_its_text_names_not_where_it_was_posted(self):
        for number, district in enumerate(("الغدير", "المروج", "السلام", "النرجس"), start=1):
            Property.objects.create(title="t", external_id=str(number), city=RIYADH, district=district)
        wanted = post(
            5, title="مطلوب شقه للايجار", geoNeighborhood="حي الزهراء", tags=["شقق للايجار"],
            bodyTEXT="السلام عليكم مطلوب شقة غرفتين في حي الغدير او المروج",
        )
        self.run_sync({RIYADH: [[wanted, post(6, title="مطلوب شقة للايجار", tags=["شقق للايجار"], bodyTEXT="السلام عليكم")]]})
        self.assertEqual(PropertyRequest.objects.get(external_id="haraj-5").district, "الغدير - المروج")
        # A post that names no district is kept under the one it was posted in.
        self.assertEqual(PropertyRequest.objects.get(external_id="haraj-6").district, "النرجس")

    def test_an_offer_that_only_mentions_the_word_is_still_a_listing(self):
        self.run_sync({RIYADH: [[post(1, title="شقة للبيع والمطلوب 900 الف", bodyTEXT="مطلوب فيها 900 الف")]]})
        self.assertEqual((Property.objects.count(), PropertyRequest.objects.count()), (1, 0))

    def test_a_request_nobody_has_seen_for_a_month_is_closed(self):
        customer = Customer.objects.create(name="C", external_id="haraj-1")
        PropertyRequest.objects.create(
            customer=customer, external_id="haraj-70", purpose="للبيع", property_type="شقة", city=RIYADH, district="x",
            source_checked_at=timezone.now() - sync_runner.LOOKBACK - timedelta(days=1),
        )
        self.run_sync({RIYADH: [[post(1)]]})
        self.assertFalse(PropertyRequest.objects.get(external_id="haraj-70").is_active)

    def test_a_saved_post_enters_matching(self):
        request_obj = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="C", phone="0590000111"),
            purpose="للبيع", property_type="شقة", request_type="شراء", city=RIYADH, district="النرجس",
        )
        self.run_sync({RIYADH: [[post(1)]]})
        self.assertTrue(PropertyMatch.objects.filter(request=request_obj, property__external_id="haraj-1").exists())

    def test_reading_stops_at_what_the_last_run_already_saw(self):
        old = timezone.now() - timedelta(days=3)
        SyncProgress.objects.create(task="haraj", city=self.riyadh, checkpoint=timezone.now() - timedelta(hours=2))
        asked, _ = self.run_sync({RIYADH: [[post(1), post(2, updated=old)], [post(3, updated=old)], [post(4, updated=old)]]})
        self.assertEqual(asked, [(RIYADH, 1), (RIYADH, 2)])
        self.assertEqual(list(Property.objects.values_list("external_id", flat=True)), ["haraj-1"])

    def test_every_chosen_city_is_asked_by_name_and_keeps_its_own_checkpoint(self):
        SyncCity.objects.filter(name=JEDDAH).update(is_selected=True)
        asked, _ = self.run_sync({RIYADH: [[post(1)]], JEDDAH: [[post(2, city=JEDDAH)]]})
        self.assertEqual(asked, [(RIYADH, 1), (JEDDAH, 1)])
        self.assertEqual(set(Property.objects.values_list("city", flat=True)), {RIYADH, JEDDAH})
        self.assertEqual(SyncProgress.objects.filter(task="haraj", checkpoint__isnull=False).count(), 2)

    def test_an_employee_correction_survives_the_next_sync(self):
        self.run_sync({RIYADH: [[post(1)]]})
        Property.objects.update(district="الملقا", staff_edited_fields=["district"])
        self.run_sync({RIYADH: [[post(1)]]})
        self.assertEqual(Property.objects.get().district, "الملقا")

    def test_a_trial_run_does_not_move_the_checkpoint(self):
        self.run_sync({RIYADH: [[post(1), post(2)]]}, limit=1)
        self.assertEqual(Property.objects.count(), 1)
        self.assertIsNone(SyncProgress.objects.get(task="haraj").checkpoint)

    def test_a_refusal_stops_at_once_and_keeps_the_checkpoint(self):
        def refused(command, client, page):
            raise sync_haraj.Refused("حراج رفض الطلب (403)")

        with mock.patch.object(sync_haraj.Command, "_fetch_page", refused), \
                self.assertRaisesMessage(CommandError, f"{RIYADH}: حراج رفض الطلب (403)"):
            call_command("sync_haraj", stdout=StringIO())
        self.assertIsNone(SyncProgress.objects.get(task="haraj").checkpoint)

    def test_a_post_nobody_has_seen_for_a_month_is_taken_out(self):
        long_ago = timezone.now() - sync_runner.LOOKBACK - timedelta(days=1)
        for external_id, city, seen in (("haraj-7", RIYADH, long_ago), ("haraj-8", RIYADH, timezone.now()), ("haraj-9", JEDDAH, long_ago)):
            Property.objects.create(title="t", external_id=external_id, city=city, source_checked_at=seen)
        _, output = self.run_sync({RIYADH: [[post(1)]]})
        self.assertEqual(set(Property.objects.filter(is_active=False).values_list("external_id", flat=True)), {"haraj-7"})
        self.assertIn("انتهى 1", output)

    def test_the_daily_source_check_leaves_haraj_posts_alone(self):
        Property.objects.create(title="t", external_id="haraj-193510927", city=RIYADH)
        for source in ("aqar", "dealapp"):
            self.assertEqual(CheckCommand()._batch(source), [])


class HarajRequestTests(SimpleTestCase):
    def _fetch(self, handler):
        import httpx

        command = sync_haraj.Command(stdout=StringIO(), stderr=StringIO())
        command.city = SyncCity(name=RIYADH)
        with httpx.Client(transport=httpx.MockTransport(handler)) as client, mock.patch.object(sync_haraj.time, "sleep"):
            return command._fetch_page(client, 2)

    def test_the_city_is_asked_for_by_name_under_our_own_identity(self):
        import httpx
        import json

        seen = {}

        def handler(request):
            seen.update(agent=request.headers["user-agent"], origin=request.headers.get("origin"), body=json.loads(request.content))
            return httpx.Response(200, json={"data": {"posts": {"items": [{"id": 1}], "pageInfo": {"hasNextPage": True}}}})

        self.assertEqual(self._fetch(handler), ([{"id": 1}], True))
        self.assertEqual(seen["body"]["variables"], {"page": 2, "tag": "حراج العقار", "city": RIYADH})
        self.assertEqual((seen["agent"], seen["origin"]), ("RehletElezzSync/1.0", None))

    def test_a_refusal_is_not_pushed_against(self):
        import httpx

        for status in (403, 429):
            calls = []

            def handler(request):
                calls.append(1)
                return httpx.Response(status)

            with self.assertRaises(sync_haraj.Refused):
                self._fetch(handler)
            self.assertEqual(len(calls), 1, status)

    def test_a_passing_server_error_is_tried_again_and_an_empty_answer_is_named(self):
        import httpx

        answers = [httpx.Response(503), httpx.Response(200, json={"data": {"posts": {"items": [], "pageInfo": {}}}})]
        self.assertEqual(self._fetch(lambda request: answers.pop(0)), ([], False))
        with self.assertRaisesMessage(sync_haraj.Refused, "رد غير متوقع من حراج"):
            self._fetch(lambda request: httpx.Response(200, json={"data": None}))
