"""The review of 28 November 2026, the matching engine and the market comparison: what each
fix changed, one class to an item of the report."""
import re
from datetime import datetime, timedelta, timezone as tz
from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command, get_commands
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from listings import districts, market_prices, matcher
from listings.market_prices import market_for
from listings.matcher import MIN_VISIBLE_SCORE, describe_match, match_fits, read_price, score_match, unmatchable_reason
from listings.models import (
    Customer, DistrictQuarterPrice, DistrictRent, Property, PropertyMatch, PropertyRequest, parse_price_value,
)
from listings.rega import FLAT, LAND, VILLA

NOW = datetime(2026, 11, 28, tzinfo=tz.utc)


def wanted(**fields):
    return {
        "id": 1, "city": "الرياض", "purpose": "للبيع", "district": "العارض", "property_type": "أرض",
        "min_price": None, "max_price": None, "area": "", "min_rooms": None, "min_bathrooms": None,
        "min_livings": None, "prefers_new": None, **fields,
    }


def offered(**fields):
    return {
        "id": 2, "city": "الرياض", "purpose": "للبيع", "district": "العارض", "property_type": "أرض",
        "price_display": "0", "area": None, "rent_period": "", "rooms": None, "bathrooms": None,
        "livings": None, "age": None, "listed_at": NOW - timedelta(days=1), "created_at": NOW, **fields,
    }


def make_request(**fields):
    customer = Customer.objects.create(name="عميل")
    defaults = dict(purpose="للبيع", property_type="فيلا", city="الرياض", district="الياسمين")
    return PropertyRequest.objects.create(customer=customer, **{**defaults, **fields})


def make_listing(price="1,500,000", area=300, **fields):
    defaults = dict(title="عقار", purpose="للبيع", property_type="فيلا", city="الرياض", district="الياسمين")
    return Property.objects.create(price_display=price, area=area, **{**defaults, **fields})


def quarter(name="الياسمين", unit_type=VILLA, deals=50, average=5000, city="الرياض"):
    return DistrictQuarterPrice.objects.create(
        city=city, district=name, unit_type=unit_type, year=2026, quarter=3, deals=deals,
        average_per_metre=average, fetched_at=timezone.now(),
    )


class LandByTheMetreTests(SimpleTestCase):
    """خ-1: 3,500 on a plot of 600 m² is 2,100,000, not a plot inside every budget."""

    def test_a_plot_priced_by_the_metre_is_compared_as_the_whole_plot(self):
        plot = offered(price_display="3,500", area=600)
        self.assertEqual(matcher._property_price(plot), 2_100_000)
        budget = wanted(max_price=1_000_000)
        self.assertEqual(match_fits(budget, plot)["price"], 0)
        self.assertLess(score_match(budget, plot, NOW), MIN_VISIBLE_SCORE)
        self.assertEqual(match_fits(wanted(max_price=2_200_000), plot)["price"], 1)

    def test_without_its_area_a_price_by_the_metre_is_not_compared(self):
        self.assertIsNone(match_fits(wanted(max_price=1_000_000), offered(price_display="3,500"))["price"])

    def test_only_land_for_sale_is_priced_that_way(self):
        self.assertEqual(matcher._property_price(offered(price_display="3,500", area=600, property_type="فيلا")), 3500)
        rented = offered(price_display="3,500", area=600, purpose="للإيجار")
        self.assertEqual(matcher._property_price(rented), 42_000)
        self.assertEqual(matcher._property_price(offered(price_display="2,100,000", area=600)), 2_100_000)

    def test_a_budget_by_the_metre_meets_a_price_by_the_metre(self):
        budget = wanted(min_price=3000, max_price=3000)
        fit = lambda price: match_fits(budget, offered(price_display=price, area=600))["price"]
        self.assertEqual((fit("3,000"), fit("3,500"), fit("1,800,000")), (1, 0, 1))

    def test_the_market_comparison_reads_it_by_the_same_rule(self):
        for price, is_land in ((3500, True), (3500, False), (25_000, True), (0, True)):
            by_the_metre = matcher.priced_by_the_metre(price, is_land)
            self.assertEqual(market_prices.per_metre(price, None, by_the_metre=is_land) is not None, by_the_metre)


class PriceFirstTests(SimpleTestCase):
    """سعر-أولًا: for a customer who named a budget, a listing whose price suits it comes
    before every listing whose price doesn't, whatever else fits."""

    BUDGET = dict(property_type="فيلا", max_price=1_000_000, area="300 م²", min_rooms=5)

    def score(self, request_fields, days_old=1, **listing_fields):
        listed = NOW - timedelta(days=days_old)
        return score_match(wanted(**request_fields), offered(property_type="فيلا", listed_at=listed, **listing_fields), NOW)

    def test_inside_the_budget_comes_first_whatever_else_fits_better_elsewhere(self):
        inside_wrong_rooms = self.score(self.BUDGET, price_display="900,000", area=300, rooms=3)
        over_but_perfect = self.score(self.BUDGET, price_display="1,100,000", area=300, rooms=5)
        unpriced_but_perfect = self.score(self.BUDGET, area=300, rooms=5)
        self.assertEqual((inside_wrong_rooms, over_but_perfect, unpriced_but_perfect), (90, 72, 69))
        # Below the minimum of a stated range is outside the budget too.
        ranged = {**self.BUDGET, "min_price": 800_000}
        self.assertEqual(self.score(ranged, price_display="700,000", area=300, rooms=5), 77)

    def test_inside_and_fitting_is_a_hundred_and_inside_with_the_wrong_rooms_is_not(self):
        self.assertEqual(self.score(self.BUDGET, price_display="900,000", area=300, rooms=5), 100)
        one_room_short = self.score(self.BUDGET, price_display="900,000", area=300, rooms=4)
        self.assertEqual(one_room_short, 95)

    def test_a_price_that_cannot_be_set_beside_the_budget_is_an_unknown_price(self):
        rent = {"purpose": "للإيجار", "max_price": 60_000, "area": "300 م²"}
        nightly = self.score(rent, purpose="للإيجار", price_display="800", rent_period="daily", area=300)
        self.assertEqual(nightly, 69)
        land = dict(property_type="أرض", max_price=2_000_000, min_rooms=None)
        by_the_metre = score_match(wanted(**land), offered(price_display="3,500"), NOW)
        self.assertEqual(by_the_metre, 69)

    def test_hidden_stays_hidden(self):
        far_over = self.score(self.BUDGET, price_display="1,200,000", area=300, rooms=5)
        self.assertLess(far_over, MIN_VISIBLE_SCORE)
        # Inside the budget, and everything else asked for is missing: 35 of 80, as before.
        asked_much = {**self.BUDGET, "min_bathrooms": 4, "min_livings": 3}
        dragged = self.score(asked_much, price_display="900,000", area=900, rooms=2, bathrooms=1, livings=1)
        self.assertEqual(dragged, 49)

    def test_a_request_with_no_budget_scores_as_it_did(self):
        no_budget = dict(property_type="فيلا", area="600 م²")
        by_age = [self.score(no_budget, days, area=600) for days in (3, 20, 45, 100, 300)]
        self.assertEqual(by_age, [100, 98, 95, 92, 90])
        self.assertEqual(self.score(no_budget, price_display="2,000,000", area=300, rooms=5), 10)
        nothing_named = [self.score({"property_type": "فيلا"}, days) for days in (3, 45, 300)]
        self.assertEqual(nothing_named, [75, 68, 60])
        # A rent budget too small to mean anything is no budget.
        slip = {"purpose": "للإيجار", "min_price": 45, "max_price": 45}
        self.assertEqual(self.score(slip, purpose="للإيجار", price_display="40,000"), 75)
        self.assertEqual(self.score({**slip, "area": "300 م²"}, purpose="للإيجار", area=300), 100)

    def test_the_bands_do_not_overlap_at_their_edges(self):
        edges = lambda gap: (matcher._in_price_band(60, gap), matcher._in_price_band(100, gap))
        self.assertEqual(edges(0.0), (80, 100))
        self.assertEqual(edges(0.10), (70, 79))
        self.assertEqual(edges(-0.30), (70, 79))
        self.assertEqual(edges(None), (60, 69))
        # With nothing to compare the highest a score gets is the ceiling of that case.
        top = matcher.UNCOMPARED_CEILING
        self.assertEqual((matcher._in_price_band(60, None, top), matcher._in_price_band(top, None, top)), (60, 69))

    def test_the_lowest_score_shown_in_each_band(self):
        # An old listing that gives 60 of what was asked for: the bottom of its band.
        inside = self.score(self.BUDGET, 300, price_display="900,000", area=375, rooms=3)
        outside = self.score(self.BUDGET, 300, price_display="1,100,000", area=300, rooms=5)
        unknown = self.score({**self.BUDGET, "min_bathrooms": 4, "min_livings": 3}, 300, area=300, rooms=4, bathrooms=1, livings=1)
        self.assertEqual((inside, outside, unknown), (80, 70, 60))


class AgedListingsTests(TestCase):
    """خ-4: the look for listings that passed a newness step writes nothing when none did,
    and is not taken on every pass."""

    def setUp(self):
        matcher._aged_check["at"] = None
        self.addCleanup(matcher._aged_check.update, at=None)

    def aged(self, days_listed, days_since_scored):
        now = timezone.now()
        listing = make_listing(external_id=f"aged-{days_listed}-{days_since_scored}")
        Property.objects.filter(pk=listing.pk).update(
            listed_at=now - timedelta(days=days_listed), matched_at=now - timedelta(days=days_since_scored),
        )
        return listing.pk

    def test_every_step_passed_since_the_last_score_requeues_and_nothing_else_does(self):
        passed = [self.aged(20, 10), self.aged(40, 15), self.aged(70, 12), self.aged(130, 20)]
        fresh = [self.aged(20, 2), self.aged(10, 5), self.aged(400, 100)]
        matcher.requeue_aged_listings(timezone.now())
        queued = set(Property.objects.filter(matched_at__isnull=True).values_list("pk", flat=True))
        self.assertEqual(queued, set(passed))
        self.assertFalse(queued & set(fresh))

    def test_nothing_is_written_when_no_listing_passed_a_step(self):
        self.aged(20, 2)
        with CaptureQueriesContext(connection) as queries:
            matcher.requeue_aged_listings(timezone.now())
        self.assertEqual(len(queries), 1)
        self.assertTrue(queries[0]["sql"].startswith("SELECT"))

    def test_the_pass_looks_once_in_a_while_not_every_minute(self):
        with mock.patch.object(matcher, "requeue_aged_listings") as look:
            matcher.run_pending_matches()
            matcher.run_pending_matches()
            self.assertEqual(look.call_count, 1)
            matcher._aged_check["at"] -= matcher.AGED_CHECK_EVERY
            matcher.run_pending_matches()
            self.assertEqual(look.call_count, 2)


class PriceReaderTests(SimpleTestCase):
    """خ-5: one reader for a listing's price, and what it reads is the whole amount."""

    def test_what_a_price_states(self):
        for text, amount in (
            ("1,300,000", 1_300_000), ("1,300,000 ريال", 1_300_000), ("١٬٣٠٠٬٠٠٠ ر.س", 1_300_000),
            ("٥٠٠,٠٠٠", 500_000), ("1300000.00", 1_300_000), ("1.5 مليون", 1_500_000), ("2 مليون ريال", 2_000_000),
            ("850 ألف", 850_000), ("1.1 مليون", 1_100_000),
        ):
            self.assertEqual(read_price(text), amount, text)

    def test_what_states_no_single_amount_is_not_guessed_at(self):
        for text in ("0", "", None, "سعر السوق", "على السوم", "12.5", "من 500 إلى 600 ألف", "500,000 قابل للتفاوض", "مليون"):
            self.assertIsNone(read_price(text), text)

    def test_it_agrees_with_the_stored_number_wherever_that_one_reads_anything(self):
        for text in ("1,300,000", "٥٠٠", "0", "", None, "سعر السوق", "12.5", "85000"):
            stored = parse_price_value(text)
            self.assertEqual(read_price(text), stored, text)

    def test_a_price_in_words_is_not_one_and_a_half_riyals(self):
        budget = wanted(max_price=1_000_000, property_type="فيلا")
        villa = offered(price_display="1.5 مليون", property_type="فيلا")
        self.assertEqual(match_fits(budget, villa)["price"], 0)
        self.assertLess(score_match(budget, villa, NOW), MIN_VISIBLE_SCORE)


class AreaUnitTests(SimpleTestCase):
    """خ-6: the 2 of "م2" is a unit, not the low end of a range."""

    def test_the_unit_is_no_second_area(self):
        for text, low_high in (
            ("500 م2", (500, 500)), ("500م2", (500, 500)), ("٥٠٠ م٢", (500, 500)), ("500 متر مربع", (500, 500)),
            ("500 m2", (500, 500)), ("100 - 200 م2", (100, 200)), ("200م2 - 300م2", (200, 300)),
            ("500 م²", (500, 500)), ("100 - 200 م²", (100, 200)), ("2 - 500", (2, 500)), ("", (None, None)),
        ):
            self.assertEqual(matcher._area_range({"area": text}), low_high, text)

    def test_a_listing_of_the_wanted_size_fits(self):
        self.assertEqual(match_fits(wanted(area="500 م2"), offered(area=500))["area"], 1)


class OneDistrictKeyTests(TestCase):
    """خ-7: one rule for what a district is called, whoever asks."""

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_the_market_comparison_and_the_matcher_read_the_same_key(self):
        self.assertIs(market_prices.district_key, matcher.district_key)
        self.assertIs(market_prices.district_name, matcher.district_name)

    def test_spellings_listings_and_requests_differ_on_are_one_district(self):
        for written, other in (
            ("حي الصفاء", "الصفا"), ("العريجاء الغربية", "العريجاء الغربي"), ("شارع حائل حي ظهرة لبن", "ظهرة لبن"),
            ("إشبيلية", "اشبيليه"), ("الخير 6973784", "الخير"),
        ):
            self.assertEqual(matcher.district_key(written), matcher.district_key(other), written)
        self.assertNotEqual(matcher.district_key("ضاحية نمار"), matcher.district_key("نمار"))
        self.assertEqual(
            matcher.request_district_keys("النرجس - حي الملقا، الصفاء"), {"النرجس", "الملقا", "الصفا"},
        )

    def test_a_listing_matches_a_request_that_spells_its_district_the_other_way(self):
        request_obj = make_request(district="الصفا - العريجاء الغربي")
        matched = [make_listing(district="حي الصفاء"), make_listing(district="العريجاء الغربية")]
        elsewhere = make_listing(district="الملقا")
        found = set(PropertyMatch.objects.filter(request=request_obj).values_list("property_id", flat=True))
        self.assertEqual(found, {listing.pk for listing in matched})
        self.assertNotIn(elsewhere.pk, found)

    def test_what_is_no_district_matches_nothing_and_is_no_spelling_of_anything(self):
        advert = "للبيع أرض تجارية على شارعين قريبة من الخدمات والسعر قابل للتفاوض مع المالك"
        other = "125 متر الطبيعة ممتازة"
        make_request(district=advert)
        make_listing(district=advert)
        make_listing(district=other)
        self.assertEqual(PropertyMatch.objects.count(), 0)
        self.assertEqual(districts.every_spelling_of([advert]), {advert})


class UnmatchableRequestTests(SimpleTestCase):
    """خ-8: a request no listing can ever match says why."""

    def test_a_request_that_can_match_has_no_reason(self):
        for district in ("العارض", "النرجس - الملقا", "كل الأحياء - الملقا", "شمال الرياض، حي الصفا", "شمال المطار"):
            self.assertIsNone(unmatchable_reason(wanted(district=district)), district)

    def test_each_thing_that_rules_a_request_out(self):
        for fields, reason in (
            ({"city": ""}, "المدينة غير محددة"),
            ({"purpose": ""}, "الغرض غير محدد"),
            ({"purpose": "استثمار"}, "الغرض «استثمار» ليس بيعًا ولا إيجارًا"),
            ({"property_type": ""}, "نوع العقار غير محدد"),
            ({"district": ""}, "الحي غير محدد"),
            ({"district": " - "}, "الحي غير محدد"),
            ({"district": "كل الأحياء"}, "«كل الأحياء» ليس اسم حي"),
            ({"district": "جميع أحياء الرياض"}, "«جميع أحياء الرياض» ليس اسم حي"),
            ({"district": "شمال الرياض"}, "«شمال الرياض» ليس اسم حي"),
            ({"district": "شمال شرق الرياض - غرب الرياض"}, "«شمال شرق الرياض» ليس اسم حي"),
            ({"district": "الرياض"}, "«الرياض» ليس اسم حي"),
            ({"district": "125 متر الطبيعة ممتازة"}, "«125 متر الطبيعة ممتازة» ليس اسم حي"),
        ):
            self.assertEqual(unmatchable_reason(wanted(**fields)), reason, fields)

    def test_whatever_the_matcher_leaves_out_gets_a_reason(self):
        for fields in ({"city": None}, {"purpose": "غير محدد"}, {"property_type": None}, {"district": None}, {"district": "،"}):
            row = wanted(**fields)
            self.assertEqual(matcher._request_keys(row), [])
            self.assertIsNotNone(unmatchable_reason(row), fields)


class TypeSynonymTests(SimpleTestCase):
    """خ-9: kinds written another way, and kinds no category knew."""

    def test_two_spellings_of_one_kind_are_that_kind(self):
        for first, second in (
            ("دبلكس", "دوبلكس"), ("استديو", "استوديو"), ("ستوديو", "استديو"), ("شقة دبلكس", "شقة دوبلكس"),
            ("شقة رووف", "شقة روف"),
        ):
            self.assertTrue(matcher.types_match(first, second), (first, second))

    def test_each_new_word_is_in_the_category_it_belongs_to(self):
        for label, kinds in (
            ("فلل وقصور", ("بيت", "بيت شعبي", "تاون هاوس", "تاونهاوس")),
            ("شقق وغرف", ("دبلكس", "استديو", "روف", "رووف", "ملحق", "ملحق علوي")),
        ):
            for kind in kinds:
                self.assertTrue(matcher.types_match(label, kind), (label, kind))
                self.assertEqual(matcher.type_category(matcher.norm_text(kind)), matcher.norm_text(label), kind)

    def test_a_category_takes_in_nothing_of_another(self):
        for label, kind in (
            ("شقق وغرف", "بيت"), ("شقق وغرف", "تاون هاوس"), ("فلل وقصور", "ملحق"), ("فلل وقصور", "روف"),
            ("أراضي", "بيت"), ("عمائر وأبراج", "دبلكس"),
        ):
            self.assertFalse(matcher.types_match(label, kind), (label, kind))

    def test_a_request_for_one_kind_is_still_for_that_kind_alone(self):
        for first, second in (("فيلا", "تاون هاوس"), ("فيلا", "بيت"), ("شقة", "ملحق"), ("شقة", "استديو")):
            self.assertFalse(matcher.types_match(first, second), (first, second))


class SavedScoresTests(TestCase):
    """خ-11: how many matches are new, without counting the whole table, and saved a slice
    at a time."""

    def setUp(self):
        matcher._aged_check["at"] = None
        self.request_obj = make_request(district="الملقا")
        self.listings = [make_listing(external_id=f"s{number}") for number in range(5)]   # another district

    def pairs(self, score):
        return {(self.request_obj.pk, listing.pk): score for listing in self.listings}

    def test_it_returns_the_new_matches_only(self):
        self.assertEqual(matcher._save_scores(self.pairs(70)), 5)
        self.assertEqual(matcher._save_scores(self.pairs(80)), 0)
        extra = make_listing(external_id="s-extra")
        self.assertEqual(matcher._save_scores({**self.pairs(90), (self.request_obj.pk, extra.pk): 90}), 1)
        self.assertEqual(set(PropertyMatch.objects.values_list("match_score", flat=True)), {90})
        self.assertEqual(matcher._save_scores({}), 0)

    def test_the_whole_table_is_never_counted(self):
        with CaptureQueriesContext(connection) as queries:
            matcher._save_scores(self.pairs(70))
        whole_table = re.compile(r'COUNT\(\*\).* FROM "listings_propertymatch"$')
        self.assertFalse([query["sql"] for query in queries if whole_table.search(query["sql"])])

    def test_it_is_saved_a_slice_at_a_time(self):
        with mock.patch.object(matcher, "SAVE_SLICE", 2):
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(matcher._save_scores(self.pairs(70), refresh=False), 5)
        self.assertEqual(len([query for query in queries if query["sql"].startswith("INSERT")]), 3)
        self.assertEqual(PropertyMatch.objects.count(), 5)

    def test_a_pass_brings_the_summaries_up_to_date_once(self):
        Property.objects.update(district="الملقا", matched_at=None, image_count=1)
        with mock.patch.object(matcher, "refresh_latest_match", wraps=matcher.refresh_latest_match) as refresh:
            # The five listings queued above; the request was matched as it arrived.
            self.assertEqual(matcher.run_pending_matches(), (5, 5))
        self.assertEqual(refresh.call_count, 1)
        self.request_obj.refresh_from_db()
        self.assertEqual(self.request_obj.visible_matches, 5)

    def test_rescoring_can_queue_every_open_request_again(self):
        closed = make_request(is_active=False)
        PropertyRequest.objects.update(matched_at=timezone.now())
        out = StringIO()
        call_command("rescore_matches", stdout=out)
        self.assertFalse(PropertyRequest.objects.filter(matched_at__isnull=True).exists())
        call_command("rescore_matches", "--rematch", stdout=out)
        queued = set(PropertyRequest.objects.filter(matched_at__isnull=True).values_list("pk", flat=True))
        self.assertEqual(queued, {self.request_obj.pk})
        self.assertNotIn(closed.pk, queued)
        self.assertIn("requests queued: 1", out.getvalue())


class StaleCommandsTests(SimpleTestCase):
    """خ-13: the two commands that matched the slow way, or did nothing and said it worked."""

    def test_they_are_gone(self):
        self.assertFalse({"run_matcher", "orchestrate_all"} & set(get_commands()))


class MatchNotesTests(SimpleTestCase):
    """ت-3: "the area is 2712% larger" for a room matched to a listing carrying its
    building's area."""

    def notes(self, request_fields, listing_fields):
        request_obj = PropertyRequest(customer=Customer(name="عميل"), city="الرياض", purpose="للإيجار", **request_fields)
        listing = Property(city="الرياض", purpose="للإيجار", **listing_fields)
        return describe_match(request_obj, listing)

    def test_a_room_with_its_building_s_area_has_no_area_of_its_own(self):
        room = {"property_type": "غرفة", "area": "16 م²"}
        self.assertEqual(self.notes(room, {"property_type": "غرفة", "area": 450})[1], "المساحة غير محددة")
        self.assertEqual(self.notes(room, {"property_type": "غرفة سائق", "area": 450})[1], "المساحة غير محددة")
        self.assertEqual(self.notes(room, {"property_type": "غرفة", "area": 20})[1], "المساحة أكبر 25%")
        self.assertEqual(self.notes(room, {"property_type": "غرفة", "area": 16})[1], "المساحة مناسبة")
        fits = match_fits(
            wanted(property_type="غرفة", area="16 م²"), offered(property_type="غرفة", area=450),
        )
        self.assertIsNone(fits["area"])

    def test_a_difference_past_all_of_it_is_said_in_words(self):
        flat = {"property_type": "شقة", "area": "100 م²", "max_price": 20_000}
        notes = self.notes(flat, {"property_type": "شقة", "area": 450, "price_display": "90,000"})
        self.assertEqual(notes, ("أعلى من الميزانية بكثير", "المساحة أكبر بكثير"))
        notes = self.notes(flat, {"property_type": "شقة", "area": 200, "price_display": "24,000"})
        self.assertEqual(notes, ("أعلى من الميزانية 20%", "المساحة أكبر 100%"))
        notes = self.notes(flat, {"property_type": "شقة", "area": 10, "price_display": "0"})
        self.assertEqual(notes, ("السعر غير محدد", "المساحة أصغر 90%"))


class MarketNoteTests(TestCase):
    def setUp(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)

    def flats(self, *prices, **fields):
        return [make_listing(price, 120, purpose="للإيجار", property_type="شقة", **fields) for price in prices]

    def contracts(self, count=900, average=40_000, city="الرياض"):
        return DistrictRent.objects.create(
            city=city, district="الياسمين", unit_type=FLAT, contracts=count, average_yearly=average,
            period_from="2025-11", period_to="2026-10", fetched_at=timezone.now(),
        )

    def test_close_reaches_further_the_fewer_deals_there_are(self):
        """سق-3: ten deals can't carry "above the market" at 11%."""
        self.assertEqual(
            [round(market_prices.near_reach("metre", deals), 2) for deals in (10, 19, 20, 39, 40, 500)],
            [0.20, 0.20, 0.15, 0.15, 0.10, 0.10],
        )
        quarter(deals=12)                                     # 5,000 a metre
        quarter("الملقا", deals=25)
        quarter("النرجس", deals=60)
        verdicts = lambda price: [
            market_for(make_listing(price, district=district))["verdict"] for district in ("الياسمين", "الملقا", "النرجس")
        ]
        self.assertEqual(verdicts("1,680,000"), ["near", "near", "above"])    # 12% over
        self.assertEqual(verdicts("1,770,000"), ["near", "above", "above"])   # 18% over
        self.assertEqual(verdicts("1,830,000"), ["above", "above", "above"])  # 22% over
        self.assertEqual(verdicts("1,230,000"), ["near", "below", "below"])   # 18% under

    def test_a_listing_is_not_part_of_the_average_it_is_judged_by(self):
        """سق-4: with five listings the one judged was a fifth of its own measure."""
        self.flats("38,000", "39,000", "40,000", "41,000", "42,000")
        dear = self.flats("46,000")[0]
        market_prices.forget()
        note = market_for(dear)
        self.assertEqual((note["average"], note["deals"], note["difference"]), (40_000, 5, 15))
        # The table the valuation page shows still counts every listing.
        figure = market_prices.rent_table()[("الرياض", "الياسمين")]["figures"][FLAT]
        self.assertEqual((figure["average"], figure["listings"]), (41_000, 6))

    def test_five_listings_with_the_judged_one_among_them_are_four_to_judge_by(self):
        one, *_ = self.flats("40,000", "40,000", "40,000", "40,000", "40,000")
        market_prices.forget()
        self.assertIsNone(market_for(one))
        # One that is not among them (it ended) is judged by all five.
        ended = self.flats("40,000", is_active=False)[0]
        self.assertEqual(market_for(ended)["deals"], 5)

    def test_a_rent_says_its_average_is_across_every_size_and_is_close_within_a_wider_reach(self):
        """تق-1: a large flat was "111% above" the average of all the district's flats."""
        self.contracts()
        note = market_for(self.flats("48,000")[0])            # 20% over the contracts' average
        self.assertEqual((note["verdict"], note["difference"], note["kind"]), ("near", 20, "الشقق بكل مساحاتها"))
        self.assertEqual(market_for(self.flats("52,000")[0])["verdict"], "above")
        self.assertEqual(market_for(self.flats("29,000")[0])["verdict"], "below")
        # A price per metre is still close within a tenth.
        quarter()
        self.assertEqual(market_for(make_listing("1,800,000"))["verdict"], "above")

    def test_one_name_in_two_cities_is_two_districts(self):
        """تق-5: every figure is looked up by the city and the district together."""
        quarter(average=5000)
        quarter(average=2000, city="جدة")
        self.contracts(average=40_000)
        self.contracts(average=20_000, city="جدة")
        riyadh, jeddah = make_listing("1,500,000"), make_listing("1,500,000", city="جدة")
        self.assertEqual((market_for(riyadh)["average"], market_for(jeddah)["average"]), (5000, 2000))
        rented = self.flats("30,000", "30,000", city="جدة")[0]
        self.assertEqual(market_for(rented)["average"], 20_000)
        self.assertIsNone(market_for(make_listing("1,500,000", city="الدمام")))
        reference = market_prices.district_reference()
        named = lambda rows: sorted((row["city"], row["district"]) for row in rows if row["deals"])
        self.assertEqual(named(reference["districts"]), [("الرياض", "الياسمين"), ("جدة", "الياسمين")])
        self.assertEqual(named(reference["rent"]["districts"]), [("الرياض", "الياسمين"), ("جدة", "الياسمين")])

    def test_a_sale_with_no_deals_to_read_against_is_read_against_what_the_others_ask(self):
        """تق-10: a rent fell back on the listings and a sale got no note at all."""
        for _ in range(5):
            make_listing("1,500,000")                         # 5,000 a metre asked
        dear = make_listing("2,400,000")                      # 8,000 a metre
        market_prices.forget()
        self.assertEqual(market_for(dear), {
            "basis": "listings", "measure": "metre", "average": 5000, "asking": 8000, "difference": 60,
            "verdict": "above", "deals": 5, "period": "", "district": "الياسمين", "kind": "الفلل",
        })

    def test_the_authority_s_deals_come_first_and_too_few_listings_say_nothing(self):
        for _ in range(6):
            make_listing("1,500,000")
            make_listing("900,000", property_type="أرض سكنية", district="الملقا")
        few = [make_listing("1,500,000", district="النرجس") for _ in range(5)]
        quarter(deals=market_prices.MIN_DEALS - 1, average=9000)   # too few: the listings are read
        quarter("الملقا", unit_type=LAND, deals=50, average=4000)
        market_prices.forget()
        self.assertEqual(market_for(Property.objects.filter(district="الياسمين").first())["basis"], "listings")
        land = market_for(Property.objects.filter(district="الملقا").first())
        self.assertEqual((land["basis"], land["average"]), ("deals", 4000))
        self.assertIsNone(market_for(few[0]))
