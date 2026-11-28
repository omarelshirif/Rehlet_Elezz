import base64
import json
import os
import tempfile
from datetime import timedelta
from io import StringIO
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import httpx
from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from listings import market_prices
from listings.api.serializers import PropertyMatchSerializer
from listings.management.commands import sync_indicator_prices
from listings.market_prices import district_key, district_name, market_for
from listings.models import (
    CityIndicator, Customer, DistrictDeal, DistrictQuarterPrice, DistrictRent, DistrictSupply, Property, PropertyMatch,
    PropertyRequest, SyncCity, SyncProgress,
)
from listings.rega import (
    DUPLEX, FLAT, FLOOR, LAND, UNIT_TYPES, VILLA, city_indicators, city_url, district_names, embedded_data,
    quarter_rows, was_rejected,
)


def chart_row(name, unit_type=VILLA, year=2026, number=3, deals=50, average=5000):
    """One district's quarter the way the page's price chart carries it."""
    return {
        "AvgMeterPrice": average, "DeedCount": deals, "AvgArea": 400.0, "TotalArea": deals * 400.0,
        "TotalRealEstatePrice": deals * 400.0 * average, "type_category": unit_type, "district_name": name,
        "city_name": "الرياض", "YearNumber": year, "QuarterNumber": number, "ChangeInMeterPrice": 1.5,
    }


def city_line(unit_type=VILLA, year=2026, number=3):
    """The city's own line on the same chart: no city beside its name."""
    return {
        "AvgMeterPrice": 4000, "DeedCount": 2000, "TotalArea": 9.0, "TotalRealEstatePrice": 9.0,
        "type_category": unit_type, "district_name": "الرياض", "YearNumber": year, "QuarterNumber": number,
        "ChangeInMeterPrice": -4.11,
    }


RENT_LINES = [
    {"label": "المؤشر العام", "data": [
        {"time_index": "2026 Q2", "value": 1.4, "change": 2.19}, {"time_index": "2026 Q3", "value": 1.41, "change": 0.71},
    ]},
    {"label": "مؤشر إيجار الشقق", "data": [{"time_index": "2026 Q3", "value": 1.34, "change": 0.75}]},
]
OTHER_LINES = [
    {"label": "مؤشر نسبة الايجار الى الدخل - المجمع", "data": [{"time_index": "2026_Q3", "value": 15.23, "change": -0.98}]},
    {"label": "معدل تغير أسعار الإيجارات السكنية", "data": [{"time_index": "2026_8", "value": -1.5}, {"time_index": "2026_9", "value": -2.69}]},
    {"label": "خط لا نعرفه", "data": [{"time_index": "2026_9", "value": 7}]},
]


def page(districts=(), rows=()):
    """A city's page: long, with its data pushed in pieces the way the site sends it."""
    data = json.dumps(
        {
            "messages": {"rentalIndicators": {"description": "الوصف"}},
            "index": {"city": "الرياض", "rentalIndicators": RENT_LINES},
            "more": [{"lineCharts": OTHER_LINES[:1]}, {"lineCharts": OTHER_LINES[1:]}],
            "districtFilter": {"options": [{"value": name, "label": name} for name in districts], "max": 3},
            "other": {"data": [{"district_name": "الياسمين", "DeedCount": 7, "YearNumber": 2026, "QuarterNumber": 3}]},
            "chart": {"data": list(rows) or [{"nothing": 1}], "yAxis": "AvgMeterPrice"},
        },
        ensure_ascii=False, separators=(",", ":"),
    )
    half = len(data) // 2
    pushed = "".join(f"<script>self.__next_f.push([1,{json.dumps(part)}])</script>" for part in (data[:half], data[half:]))
    return "<html><body>" + "<p>منصة المؤشرات العقارية</p>" * 100 + pushed + "</body></html>"


def asked(url):
    """What a request's `encodedParams` held: (districts, unit type), or None for the plain page."""
    packed = parse_qs(urlsplit(str(url)).query).get("encodedParams")
    if not packed:
        return None
    filters = json.loads(base64.b64decode(packed[0]).decode("utf-8"))
    return filters["avgMeterPriceDistrict"].split(","), filters["avgMeterPricePropertyType"]


def quarter(name="الياسمين", unit_type=VILLA, year=2026, number=3, deals=50, average=5000, city="الرياض", **more):
    fields = {"total_price": 0, "total_area": 0, "fetched_at": timezone.now(), **more}
    return DistrictQuarterPrice.objects.create(
        city=city, district=name, unit_type=unit_type, year=year, quarter=number, deals=deals,
        average_per_metre=average, **fields,
    )


def listing(price="1,500,000", area=300, purpose="للبيع", district_name="الياسمين", property_type="فيلا", **more):
    return Property.objects.create(
        title="عقار", property_type=property_type, purpose=purpose, city="الرياض", district=district_name,
        price_display=price, area=area, **more,
    )


def land(**fields):
    return listing(property_type="أرض سكنية", **fields)


class IndicatorsPageTests(TestCase):
    def test_the_plain_page_and_the_page_with_its_chart_set(self):
        self.assertEqual(city_url("الرياض"), "https://rei.rega.gov.sa/ar/cities/%D8%A7%D9%84%D8%B1%D9%8A%D8%A7%D8%B6")
        url = city_url("الرياض", ["الملقا", "ظهرة لبن"], VILLA)
        self.assertEqual(asked(url), (["الملقا", "ظهرة لبن"], VILLA))
        # Nothing but the one value the site's own controls set: its firewall turns the rest away.
        self.assertEqual(list(parse_qs(urlsplit(url).query)), ["encodedParams"])

    def test_the_districts_a_city_can_be_asked_about(self):
        self.assertEqual(district_names(embedded_data(page(["بدر", "النرجس", "بدر"]))), ["بدر", "النرجس"])
        self.assertEqual(district_names(embedded_data("<html>no data</html>")), [])

    def test_a_district_s_quarters_are_read_and_the_city_s_own_line_is_not(self):
        rows = quarter_rows(embedded_data(page(["الملقا"], [
            city_line(), chart_row("الملقا", deals=31, average=10651.08), chart_row("الملقا", number=2, deals=0),
            {"district_name": "الملقا", "city_name": "الرياض", "AvgMeterPrice": "?", "DeedCount": 3},
        ])))
        self.assertEqual(rows, [{
            "district": "الملقا", "unit_type": VILLA, "year": 2026, "quarter": 3, "deals": 31,
            "average": 10651.08, "total_price": 31 * 400.0 * 10651.08, "total_area": 31 * 400.0,
        }])

    def test_the_city_s_own_figures_come_out_of_the_same_page(self):
        points = city_indicators(embedded_data(page(["الملقا"], [city_line(), city_line(number=2), chart_row("الملقا")])), "الرياض")
        by_key = {(point["key"], point["period"]): point for point in points}
        self.assertEqual(by_key[("sale_metre:فيلا", "2026-Q3")], {
            "key": "sale_metre:فيلا", "label": "فيلا", "period": "2026-Q3", "value": 4000.0, "change": -4.11, "count": 2000,
        })
        self.assertEqual(by_key[("rental_index:المؤشر العام", "2026-Q2")]["value"], 1.4)
        self.assertEqual(by_key[("rent_to_income", "2026-Q3")]["change"], -0.98)
        self.assertEqual(by_key[("rental_increase", "2026-09")], {
            "key": "rental_increase", "label": "معدل تغير أسعار الإيجارات السكنية", "period": "2026-09",
            "value": -2.69, "change": None, "count": None,
        })
        # A district's row is not the city's, and a line with no known name is left out.
        self.assertEqual(sorted({point["key"] for point in points}), [
            "rent_to_income", "rental_increase", "rental_index:المؤشر العام", "rental_index:مؤشر إيجار الشقق", "sale_metre:فيلا",
        ])
        self.assertEqual(city_indicators(embedded_data(page(["الملقا"], [city_line()])), "جدة")[0]["key"], "rental_index:المؤشر العام")

    def test_the_firewall_s_answer_is_told_from_a_page(self):
        self.assertTrue(was_rejected("<html><head><title>Request Rejected</title></head><body>…</body></html>"))
        self.assertFalse(was_rejected(page(["بدر"])))


class DistrictNameTests(TestCase):
    def test_listing_and_authority_spellings_meet(self):
        self.assertEqual(district_key("حي الياسمين"), district_key("الياسمين"))
        self.assertEqual(district_key("إشبيلية"), district_key("اشبيليه"))
        # Two districts: the word is part of the first one's name.
        self.assertNotEqual(district_key("ضاحية نمار"), district_key("نمار"))
        self.assertNotEqual(district_key("الزهرة"), district_key("الزهراء"))
        self.assertEqual(district_key("حي"), "حي")

    def test_one_district_spelled_several_ways_is_one(self):
        for written, authority in (
            ("الصفا", "الصفاء"), ("الشفا", "الشفاء"), ("العريجاء الغربية", "العريجاء الغربي"),
            ("العريجاء الوسطى", "العريجاء الأوسط"), ("المغرزات", "مغرزات"), ("غبيرة", "غبيرا"),
            ("مطار الملك خالد", "مطار الملك خالد الدولي"),
        ):
            self.assertEqual(district_key(written), district_key(authority), written)

    def test_the_name_is_taken_out_of_what_a_listing_wraps_round_it(self):
        for written, name in (
            ("شارع حائل حي ظهرة لبن", "ظهرة لبن"), ("بدر حي بدر", "بدر"), ("حي النرجس", "النرجس"),
            ("ضاحيه نمار حي ضاحية نمار", "ضاحية نمار"), ("قرطبة شارع جبل بتران حي قرطبة", "قرطبة"),
            ("الخير صلبوخ حريملاء 6973784", "الخير صلبوخ حريملاء"), ("  الملقا ", "الملقا"),
        ):
            self.assertEqual(district_name(written), name, written)
        self.assertEqual(district_key("شارع حائل حي ظهرة لبن"), district_key("ظهرة لبن"))

    def test_a_piece_of_an_advert_s_text_is_no_district(self):
        for written in ("", None, "000 متر مربع\nالسوم 700", "125 متر الطبيعة ممتازة", "أرض " * 20):
            self.assertEqual((district_name(written), district_key(written)), ("", ""), written)


class MarketForTests(TestCase):
    def setUp(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)
        quarter()                                              # villas: 5,000 a metre over 50 deals

    def test_a_villa_above_its_district_s_villas(self):
        self.assertEqual(
            market_for(listing(price="1,800,000", area=300)),   # 6,000 a metre
            {"basis": "deals", "measure": "metre", "average": 5000, "asking": 6000, "difference": 20,
             "verdict": "above", "deals": 50, "period": "السنة المنتهية بالربع الثالث 2026",
             "district": "الياسمين", "kind": "الفلل"},
        )

    def test_below_and_close_to_the_average(self):
        self.assertEqual(market_for(listing(price="1,200,000", area=300))["verdict"], "below")
        near = market_for(listing(price="1,590,000", area=300))  # 5,300 a metre: 6% over
        self.assertEqual((near["verdict"], near["difference"]), ("near", 6))

    def test_each_kind_is_read_against_its_own(self):
        quarter(unit_type=LAND, average=3000)
        quarter(unit_type=FLAT, average=8000)
        quarter(unit_type=FLOOR, average=4000)
        quarter(unit_type=DUPLEX, average=7000)
        market_prices.forget()
        for kind, average, name in (
            ("أرض", 3000, "الأراضي السكنية"), ("ارض سكنية", 3000, "الأراضي السكنية"), ("شقة", 8000, "الشقق"),
            ("دور", 4000, "الأدوار"), ("دوبلكس", 7000, "الدوبلكس"), ("فيلا", 5000, "الفلل"),
        ):
            found = market_for(listing(price="1,500,000", area=300, property_type=kind))
            self.assertEqual((found["average"], found["kind"]), (average, name), kind)

    def test_a_type_the_authority_has_no_figure_for_says_nothing(self):
        quarter(unit_type=LAND)
        market_prices.forget()
        for kind in ("فيلا مع شقة", "أرض تجارية", "عمارة", "شقة دوبلكس", "استراحة", ""):
            self.assertIsNone(market_for(listing(property_type=kind)), kind)

    def test_the_newest_four_quarters_weigh_as_much_as_their_deals(self):
        quarter("الملقا", number=3, deals=30, average=6000)
        quarter("الملقا", number=2, deals=10, average=4000)
        quarter("الملقا", year=2025, number=4, deals=10, average=4000)
        quarter("الملقا", year=2025, number=3, deals=900, average=1000)   # a quarter too old
        market_prices.forget()
        found = market_for(listing(district_name="الملقا"))
        self.assertEqual((found["deals"], found["average"]), (50, 5200))

    def test_a_district_quiet_all_year_says_nothing(self):
        quarter("الملز", year=2025, number=2, deals=80)
        market_prices.forget()
        self.assertIsNone(market_for(listing(district_name="الملز")))

    def test_land_priced_by_the_metre_is_read_as_it_is(self):
        quarter(unit_type=LAND)
        market_prices.forget()
        self.assertEqual(market_for(land(price="4,000", area=900))["asking"], 4000)
        # Only land is priced that way.
        self.assertIsNone(market_for(listing(price="4,000", area=900)))

    def test_a_rent_is_not_read_against_sale_deals(self):
        # One listing for rent is not enough to compare it with, and the villas' deals are no rent.
        self.assertIsNone(market_for(listing(price="60,000", purpose="للإيجار")))

    def test_a_district_with_few_deals_or_none_says_nothing(self):
        quarter("الورود", deals=market_prices.MIN_DEALS - 1)
        market_prices.forget()
        self.assertIsNone(market_for(listing(district_name="الورود")))
        self.assertIsNone(market_for(listing(district_name="حي غير موجود")))
        self.assertIsNone(market_for(listing(district_name="")))

    def test_a_listing_with_figures_that_cannot_be_right_says_nothing(self):
        self.assertIsNone(market_for(listing(price="1,500,000", area=None)))
        self.assertIsNone(market_for(listing(price="على السوم", area=300)))
        self.assertIsNone(market_for(listing(price="150,000,000", area=300)))   # 500,000 a metre
        self.assertIsNone(market_for(listing(price="210,000", area=300)))       # 700 a metre: a seventh

    def test_the_word_before_a_district_s_name_is_not_part_of_it(self):
        self.assertEqual(market_for(listing(district_name="حي الياسمين"))["district"], "الياسمين")

    def test_a_listing_that_spells_its_district_another_way_is_still_compared(self):
        quarter("الصفاء")
        quarter("العريجاء الغربي")
        market_prices.forget()
        self.assertEqual(market_for(listing(district_name="الصفا"))["district"], "الصفاء")
        self.assertEqual(market_for(listing(district_name="حي العريجاء الغربية"))["district"], "العريجاء الغربي")
        self.assertEqual(market_for(listing(district_name="شارع التخصصي حي الصفا"))["district"], "الصفاء")


class RentTests(TestCase):
    def setUp(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)

    def flats(self, *prices, **more):
        return [listing(price=price, area=120, purpose="للإيجار", property_type="شقة", **more) for price in prices]

    def test_a_year_s_rent_out_of_what_a_listing_asks(self):
        for price, period, yearly in (
            (48_000, "annual", 48_000), (4_000, "annual", 48_000), (4_000, "monthly", 48_000), (48_000, "", 48_000),
            (15_000, "monthly", 180_000), (400, "daily", None), (300, "", None), (9_000_000, "annual", None), (0, "", None),
        ):
            self.assertEqual(market_prices.yearly_rent(price, period), yearly, (price, period))

    def test_a_flat_for_rent_beside_the_flats_for_rent_in_its_district(self):
        self.flats("40,000", "40,000", "40,000", "40,000", "40,000")
        dear = self.flats("3,500", rent_period="monthly")[0]          # 42,000 a year
        self.flats("900,000")                                         # far from the rest
        listing(price="90,000", purpose="للإيجار", property_type="فيلا")
        listing(price="1,800,000", area=300, property_type="شقة")     # for sale
        market_prices.forget()
        # Beside the five others: the flat itself is no part of what it is measured by.
        self.assertEqual(market_for(dear), {
            "basis": "listings", "measure": "year", "average": 40000, "asking": 42000, "difference": 5,
            "verdict": "near", "deals": 5, "period": "", "district": "الياسمين", "kind": "الشقق بكل مساحاتها",
        })
        self.assertEqual(market_for(self.flats("60,000")[0])["verdict"], "above")
        market_prices.forget()
        self.assertEqual(market_for(self.flats("20,000")[0])["verdict"], "below")

    def test_too_few_to_compare_with_or_no_such_kind_says_nothing(self):
        few = self.flats("40,000", "41,000", "42,000")
        self.assertIsNone(market_for(few[0]))
        shop = listing(price="80,000", purpose="للإيجار", property_type="محل")
        self.assertIsNone(market_for(shop))
        self.assertIsNone(market_for(listing(price="700", purpose="للإيجار", property_type="شقة", rent_period="daily")))

    def test_rents_have_their_own_part_of_the_valuation_reference(self):
        self.flats("40,000", "40,000", "40,000", "40,000", "40,000", district_name="حي الملقا")
        self.flats("30,000", district_name="الصفا")
        listing(price="20,000", purpose="للإيجار", property_type="ستوديو", district_name="الصفاء")
        listing(price="1,800,000", area=300)                          # a villa for sale
        quarter("الصفاء")
        market_prices.forget()
        reference = market_prices.district_reference()
        rent = reference["rent"]
        self.assertEqual([kind["label"] for kind in rent["kinds"]], ["الشقق", "الفلل", "الأدوار", "الدوبلكس", "الاستوديوهات"])
        self.assertEqual([(row["district"], row["listings"]) for row in rent["districts"]], [("الملقا", 5), ("الصفاء", 2)])
        self.assertEqual(rent["districts"][0]["asking"], {FLAT: {"average": 40000, "listings": 5, "enough": True}})
        self.assertEqual(rent["districts"][1]["asking"], {
            FLAT: {"average": 30000, "listings": 1, "enough": False},
            market_prices.STUDIO: {"average": 20000, "listings": 1, "enough": False},
        })
        # Rents stay out of what the listings for sale ask.
        self.assertEqual([row["district"] for row in reference["districts"] if row["asking"]], ["الياسمين"])


def contracts(name="الياسمين", unit_type=FLAT, count=900, average=47400, city="الرياض"):
    return DistrictRent.objects.create(
        city=city, district=name, unit_type=unit_type, contracts=count, average_yearly=average,
        period_from="2025-11", period_to="2026-10", fetched_at=timezone.now(),
    )


class RentContractsTests(TestCase):
    def setUp(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)

    def flat(self, price="47,400", **more):
        return listing(price=price, area=120, purpose="للإيجار", property_type="شقة", **more)

    def test_a_rent_is_read_against_the_district_s_contracts_first(self):
        contracts()
        for price in ("30,000", "30,000", "30,000", "30,000", "30,000"):     # the listings ask far less
            self.flat(price)
        market_prices.forget()
        self.assertEqual(market_for(self.flat("60,000")), {
            "basis": "contracts", "measure": "year", "average": 47400, "asking": 60000, "difference": 27,
            "verdict": "above", "deals": 900, "period": "السنة المنتهية في أكتوبر 2026", "district": "الياسمين",
            "kind": "الشقق بكل مساحاتها",
        })
        self.assertEqual(market_for(self.flat("4,000", rent_period="monthly", district_name="حي الياسمين"))["verdict"], "near")

    def test_too_few_contracts_fall_back_on_the_listings(self):
        contracts(count=market_prices.MIN_DEALS - 1, average=90000)
        asked = [self.flat("40,000") for _ in range(6)]     # the one judged and five to judge it by
        market_prices.forget()
        self.assertEqual((market_for(asked[0])["basis"], market_for(asked[0])["average"]), ("listings", 40000))

    def test_contracts_and_listings_sit_side_by_side_in_the_reference(self):
        contracts("الصفاء", FLAT, 300, 35000)
        contracts("الصفاء", VILLA, 4, 120000)
        contracts("الملقا", FLAT, 17000, 50900)
        self.flat("30,000", district_name="الصفا")
        self.flat("28,000", district_name="حي بلا عقود")
        market_prices.forget()
        rent = market_prices.district_reference()["rent"]
        self.assertEqual((rent["period"], rent["updated_at"] is not None), ("السنة المنتهية في أكتوبر 2026", True))
        self.assertEqual([(row["district"], row["deals"], row["listings"]) for row in rent["districts"]], [
            ("الملقا", 17000, 0), ("الصفاء", 304, 1), ("بلا عقود", 0, 1),
        ])
        safa = rent["districts"][1]
        self.assertEqual(safa["figures"], {
            FLAT: {"average": 35000, "deals": 300, "enough": True, "change": None},
            VILLA: {"average": 120000, "deals": 4, "enough": False, "change": None},
        })
        self.assertEqual(safa["asking"], {FLAT: {"average": 30000, "listings": 1, "enough": False}})


class DistrictRentsImportTests(TestCase):
    def setUp(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)
        SyncCity.objects.update(is_selected=False)
        SyncCity.objects.update_or_create(name="الرياض", defaults={"is_selected": True})

    def bring_in(self, read):
        handle, path = tempfile.mkstemp(suffix=".json")
        self.addCleanup(os.remove, path)
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(read if isinstance(read, str) else json.dumps(read, ensure_ascii=False))
        output = StringIO()
        call_command("import_district_rents", path, stdout=output)
        return output.getvalue()

    def read(self, **more):
        return {
            "city": "الرياض", "period_from": "2025-11", "period_to": "2026-10",
            "districts": {
                "الملقا": [["شقة", 17000, 50900], ["فيلا", 483, 172700], ["محل", 10, 5], ["دور", 0, 0], ["شقة"]],
                "الياسمين": [["استوديو", 379, 26600]],
                "حي بلا أرقام": [],
            },
            **more,
        }

    def test_a_file_replaces_the_city_s_rents(self):
        contracts("حي قديم")
        output = self.bring_in(self.read())
        self.assertIn("أحياء: 2 | أرقام: 3 | متروك: 3", output)
        self.assertEqual(
            sorted(DistrictRent.objects.values_list("district", "unit_type", "contracts", "average_yearly", "period_to")),
            [("الملقا", "شقة", 17000, 50900.0, "2026-10"), ("الملقا", "فيلا", 483, 172700.0, "2026-10"),
             ("الياسمين", "استوديو", 379, 26600.0, "2026-10")],
        )
        flat = listing(price="60,000", area=120, purpose="للإيجار", property_type="شقة", district_name="الملقا")
        self.assertEqual(market_for(flat)["basis"], "contracts")

    def test_a_file_that_is_not_what_is_expected_changes_nothing(self):
        contracts("حي قديم")
        for read, said in (
            ("not json", "تعذرت قراءة الملف"), ({"city": "الرياض"}, "ليس بالشكل المتوقع"),
            (self.read(period_to="2026-13"), "ليس بالشكل المتوقع"), (self.read(city="جدة"), "ليست من المدن المختارة"),
            (self.read(districts={"الملقا": [["محل", 5, 5]]}), "لا توجد أرقام صالحة"),
        ):
            with self.assertRaisesMessage(CommandError, said):
                self.bring_in(read)
        self.assertEqual(list(DistrictRent.objects.values_list("district", flat=True)), ["حي قديم"])


class DistrictMarketImportTests(TestCase):
    def setUp(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)
        SyncCity.objects.update(is_selected=False)
        SyncCity.objects.update_or_create(name="الرياض", defaults={"is_selected": True})

    def bring_in(self, read):
        handle, path = tempfile.mkstemp(suffix=".json")
        self.addCleanup(os.remove, path)
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(json.dumps(read, ensure_ascii=False))
        output = StringIO()
        call_command("import_district_market", path, stdout=output)
        return output.getvalue()

    def test_supply_and_newest_deals_reach_the_district_s_row(self):
        quarter("الملقا")
        quarter("الياسمين")
        output = self.bring_in({
            "city": "الرياض",
            "supply": {"حي الملقا": [5950, "شقة"], "الصفا": [12, ""], "حي بلا عدد": ["?", "شقة"]},
            "deals": {"الملقا": [["فيلا", 8000000, 20000, 400], ["شقة", 0, 0, 0], ["فيلا", 5700000, 13600, 419.64]]
                      + [["دور", 1000000, 5000, 200]] * 12},
        })
        self.assertIn("معروض أحياء: 2 | صفقات: 10 | المحفوظ الآن: معروض 2 حي، صفقات 1 حي | متروك: 6", output)
        rows = {row["district"]: row for row in market_prices.district_reference()["districts"]}
        self.assertEqual(rows["الملقا"]["supply"], {"ads": 5950, "top": "شقة"})
        self.assertEqual(len(rows["الملقا"]["recent"]), 10)
        self.assertEqual(rows["الملقا"]["recent"][:2], [
            {"unit_type": "فيلا", "value": 8000000, "per_metre": 20000, "area": 400.0},
            {"unit_type": "فيلا", "value": 5700000, "per_metre": 13600, "area": 419.64},
        ])
        self.assertEqual((rows["الياسمين"]["supply"], rows["الياسمين"]["recent"]), (None, []))

    def test_a_listing_s_page_carries_what_was_read_about_its_district(self):
        self.bring_in({
            "city": "الرياض", "supply": {"الملقا": [5950, "شقة"], "الصفاء": [40, "فيلا"]},
            "deals": {"الملقا": [["شقة", 900000, 7500, 120], ["فيلا", 8000000, 20000, 400], ["شقة", 800000, 8000, 100], ["فيلا", 5700000, 13600, 419.64]]},
        })
        villa = listing(district_name="حي الملقا")
        found = market_prices.district_market_for(villa)
        self.assertEqual((found["district"], found["supply"]), ("الملقا", {"ads": 5950, "top": "شقة"}))
        # Its own kind first, each half in the service's order.
        self.assertEqual([(deal["unit_type"], deal["value"]) for deal in found["recent"]], [
            ("فيلا", 8000000), ("فيلا", 5700000), ("شقة", 900000), ("شقة", 800000),
        ])
        rented = listing(price="60,000", purpose="للإيجار", property_type="شقة", district_name="الملقا")
        self.assertEqual(market_prices.district_market_for(rented), {"district": "الملقا", "supply": {"ads": 5950, "top": "شقة"}, "recent": []})
        self.assertEqual(market_prices.district_market_for(listing(district_name="الصفا"))["supply"]["ads"], 40)
        self.assertIsNone(market_prices.district_market_for(listing(district_name="الياسمين")))
        self.assertIsNone(market_prices.district_market_for(listing(district_name="")))
        staff = User.objects.create_user("staff", password="pw12345678", is_staff=True)
        client = APIClient()
        client.force_authenticate(staff)
        self.assertEqual(client.get(f"/api/employee/properties/{villa.id}/").data["district_market"]["supply"]["ads"], 5950)
        self.assertNotIn("district_market", APIClient().get(f"/api/properties/{villa.id}/").data)

    def test_a_later_sitting_adds_to_what_earlier_ones_read(self):
        deal = ["فيلا", 8000000, 20000, 400]
        self.bring_in({"city": "الرياض", "supply": {"الملقا": [5950, "شقة"], "النرجس": [11970, "شقة"]}, "deals": {"الملقا": [deal, deal]}})
        output = self.bring_in({"city": "الرياض", "supply": {"الياسمين": [300, "فيلا"], "النرجس": [12000, "شقة"]}, "deals": {"الياسمين": [deal]}})
        self.assertIn("المحفوظ الآن: معروض 3 حي، صفقات 2 حي", output)
        # A district read again is replaced; one the file leaves out keeps what it had.
        self.assertEqual(
            sorted(DistrictSupply.objects.values_list("district", "active_ads")),
            [("الملقا", 5950), ("النرجس", 12000), ("الياسمين", 300)],
        )
        self.assertEqual(sorted(DistrictDeal.objects.values_list("district", "position")), [("الملقا", 0), ("الملقا", 1), ("الياسمين", 0)])
        # A file with one part leaves the other part alone.
        self.bring_in({"city": "الرياض", "supply": {"الملقا": [6000, "شقة"]}})
        self.assertEqual(DistrictDeal.objects.count(), 3)

    def test_a_file_that_is_not_what_is_expected_changes_nothing(self):
        self.bring_in({"city": "الرياض", "supply": {"الملقا": [5950, "شقة"]}})
        for read, said in (
            ({"city": "الرياض"}, "ليس بالشكل المتوقع"), ({"city": "جدة", "supply": {"الملقا": [1, ""]}}, "ليست من المدن المختارة"),
            ({"city": "الرياض", "supply": {"الملقا": ["?", ""]}}, "لا توجد أرقام صالحة"),
        ):
            with self.assertRaisesMessage(CommandError, said):
                self.bring_in(read)
        self.assertEqual(DistrictSupply.objects.get().active_ads, 5950)


class MarketOnEmployeePagesTests(APITestCase):
    def setUp(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)
        quarter(unit_type=LAND)
        self.listing = land(price="1,800,000", area=300)

    def test_the_employee_s_listing_page_carries_it(self):
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))
        data = self.client.get(f"/api/employee/properties/{self.listing.id}/").data
        self.assertEqual((data["market"]["verdict"], data["market"]["difference"]), ("above", 20))

    def test_a_match_carries_it(self):
        request = PropertyRequest.objects.create(
            customer=Customer.objects.create(name="عميل"), purpose="للبيع", property_type="أرض سكنية",
            city="الرياض", district="الياسمين",
        )
        # Saving the request may already have matched the two.
        match = PropertyMatch.objects.get_or_create(request=request, property=self.listing, defaults={"match_score": 90})[0]
        self.assertEqual(PropertyMatchSerializer(match).data["market"]["average"], 5000)

    def test_visitors_are_not_shown_it(self):
        self.assertNotIn("market", self.client.get(f"/api/properties/{self.listing.id}/").data)


class ValuationReferenceTests(APITestCase):
    URL = "/api/employee/valuation/reference/"

    def setUp(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)
        quarter("الياسمين", VILLA, deals=30, average=6000)
        quarter("الياسمين", VILLA, number=2, deals=10, average=4000)
        quarter("الياسمين", VILLA, year=2025, number=3, deals=20, average=5000)      # the year before
        quarter("الياسمين", VILLA, year=2024, number=3, deals=500, average=1000)     # older than both
        quarter("الياسمين", LAND, deals=4, average=3000)
        quarter("الملقا", FLAT, deals=12, average=9000)
        quarter("الملقا", FLAT, year=2025, number=2, deals=3, average=7000)
        quarter("الملز", DUPLEX, year=2025, number=1, deals=40)                    # nothing this year

    def test_every_district_s_kinds_over_the_newest_year_beside_the_year_before(self):
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))
        data = self.client.get(self.URL).data
        self.assertEqual(data["cities"], [{
            "city": "الرياض", "period": "السنة المنتهية بالربع الثالث 2026",
            "previous_period": "السنة المنتهية بالربع الثالث 2025",
        }])
        self.assertEqual([kind["unit_type"] for kind in data["kinds"]], list(UNIT_TYPES))
        self.assertEqual(data["min_deals"], market_prices.MIN_DEALS)
        self.assertIsNotNone(data["updated_at"])
        # The busiest first; a district with nothing this year is not listed.
        self.assertEqual([row["district"] for row in data["districts"]], ["الياسمين", "الملقا"])
        yasmin, malqa = data["districts"]
        self.assertEqual((yasmin["deals"], yasmin["listings"], yasmin["asking"]), (44, 0, {}))
        self.assertEqual(yasmin["figures"][VILLA], {"average": 5500, "deals": 40, "enough": True, "change": 10})
        self.assertEqual(yasmin["figures"][LAND], {"average": 3000, "deals": 4, "enough": False, "change": None})
        # Too few deals the year before to say how far the average moved.
        self.assertEqual(malqa["figures"], {FLAT: {"average": 9000, "deals": 12, "enough": True, "change": None}})

    def test_what_the_platform_s_own_listings_ask_sits_beside_the_deals(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)
        for price in ("1,800,000", "2,100,000", "2,400,000", "2,100,000", "2,100,000"):   # 7,000 a metre on average
            listing(price=price, area=300, district_name="حي الياسمين")
        listing(price="2,100,000", area=300, district_name="شارع العليا حي الياسمين")
        listing(price="27,000,000", area=300)                           # 90,000 a metre: far from the rest
        listing(price="900,000", area=300, property_type="أرض")         # one piece of land: too few
        listing(price="60,000", area=300, purpose="للإيجار")
        listing(price="9,000,000", area=300, is_active=False)
        listing(price="9,000,000", area=300, hidden_by_staff=True)
        listing(price="على السوم", area=300)
        listing(price="3,000,000", area=300, property_type="عمارة")
        listing(price="1,500,000", area=150, property_type="شقة", district_name="حي بلا صفقات")
        listing(price="3,000,000", area=300, district_name="000 متر مربع\nالسوم على المتر")   # advert text, no district
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))
        data = self.client.get(self.URL).data
        self.assertEqual(data["min_listings"], market_prices.MIN_LISTINGS)
        # A district the Authority has nothing on comes last, under the listings' own spelling.
        self.assertEqual([row["district"] for row in data["districts"]], ["الياسمين", "الملقا", "بلا صفقات"])
        yasmin, malqa, other = data["districts"]
        self.assertEqual(yasmin["asking"], {
            VILLA: {"average": 7000, "listings": 6, "enough": True},
            LAND: {"average": 3000, "listings": 1, "enough": False},
        })
        self.assertEqual((yasmin["listings"], yasmin["deals"], yasmin["figures"][VILLA]["average"]), (7, 44, 5500))
        self.assertEqual((malqa["asking"], malqa["listings"]), ({}, 0))
        self.assertEqual(
            (other["city"], other["deals"], other["figures"], other["asking"]),
            ("الرياض", 0, {}, {FLAT: {"average": 10000, "listings": 1, "enough": False}}),
        )

    def test_only_employees_see_it(self):
        self.assertEqual(self.client.get(self.URL).status_code, 401)
        self.client.force_authenticate(User.objects.create_user("visitor", password="pw12345678"))
        self.assertEqual(self.client.get(self.URL).status_code, 403)

    def test_with_nothing_pulled_yet_it_is_empty(self):
        DistrictQuarterPrice.objects.all().delete()
        self.client.force_authenticate(User.objects.create_user("staff", password="pw12345678", is_staff=True))
        data = self.client.get(self.URL).data
        self.assertEqual((data["cities"], data["districts"], data["updated_at"], data["market"]), ([], [], None, []))


class IndicatorPricesSyncTests(TestCase):
    DISTRICTS = ["الياسمين", "الملقا"]

    def setUp(self):
        market_prices.forget()
        self.addCleanup(market_prices.forget)
        SyncCity.objects.update(is_selected=False)
        self.city = SyncCity.objects.update_or_create(name="الرياض", defaults={"is_selected": True})[0]
        self.urls = []

    def answer(self, url):
        """The site: every asked district has one quarter of every kind of unit."""
        request = httpx.Request("GET", url)
        chosen = asked(url)
        if chosen is None:
            return httpx.Response(200, text=page(self.DISTRICTS), request=request)
        districts, unit_type = chosen
        rows = [city_line(unit_type)] + [chart_row(name, unit_type, deals=20 + len(name)) for name in districts]
        return httpx.Response(200, text=page(self.DISTRICTS, rows), request=request)

    def run_sync(self, answer=None, **options):
        def get(client, url):
            self.urls.append(str(url))
            return (answer or self.answer)(url)

        output = StringIO()
        with mock.patch.object(httpx.Client, "get", get), mock.patch.object(sync_indicator_prices.time, "sleep"):
            call_command("sync_indicator_prices", stdout=output, **options)
        return output.getvalue()

    def test_a_city_is_pulled_for_every_kind_of_unit(self):
        output = self.run_sync()
        self.assertIn("اكتمل", output)
        self.assertIn("أحياء: 2 من 2", output)
        # The city's own figures were in the same pages: one line for each kind of unit, and the rest.
        self.assertEqual(
            sorted(CityIndicator.objects.filter(period="2026-Q3").values_list("key", flat=True)),
            sorted([f"sale_metre:{unit}" for unit in UNIT_TYPES] + ["rent_to_income", "rental_index:المؤشر العام", "rental_index:مؤشر إيجار الشقق"]),
        )
        market = market_prices.city_market()[0]
        self.assertEqual((market["city"], [kind["label"] for kind in market["sale"]]), ("الرياض", ["الأراضي السكنية", "الفلل", "الشقق", "الأدوار", "الدوبلكس"]))
        self.assertEqual(market["sale"][1], {"label": "الفلل", "average": 4000, "deals": 2000, "change": -4.11, "period": "الربع الثالث 2026"})
        self.assertEqual(market["rental_indices"][0], {"label": "المؤشر العام", "value": 1.41, "change": 0.71, "period": "الربع الثالث 2026"})
        self.assertEqual(market["rent_to_income"], {"value": 15.23, "change": -0.98, "period": "الربع الثالث 2026"})
        self.assertEqual(market["rental_increase"], {"value": -2.69, "change": None, "period": "سبتمبر 2026"})
        # The plain page for the districts, then one page for each kind of unit.
        self.assertEqual([asked(url) for url in self.urls], [None] + [(self.DISTRICTS, unit) for unit in UNIT_TYPES])
        self.assertEqual(DistrictQuarterPrice.objects.count(), len(self.DISTRICTS) * len(UNIT_TYPES))
        row = DistrictQuarterPrice.objects.get(district="الملقا", unit_type=FLAT)
        self.assertEqual(
            (row.city, row.year, row.quarter, row.deals, row.average_per_metre), ("الرياض", 2026, 3, 26, 5000),
        )
        self.assertIsNotNone(SyncProgress.objects.get(task="indicator_prices", city=self.city).last_full_scan_at)
        self.assertEqual(market_for(listing(price="1,800,000", area=300))["verdict"], "above")

    def test_a_city_pulled_lately_is_left_alone(self):
        self.run_sync()
        asked_first = len(self.urls)
        self.assertIn("محدّثة منذ", self.run_sync())
        self.assertEqual(len(self.urls), asked_first)
        self.run_sync(force=True)
        self.assertEqual(len(self.urls), asked_first * 2)
        SyncProgress.objects.update(last_full_scan_at=timezone.now() - sync_indicator_prices.FRESH_FOR - timedelta(days=1))
        self.run_sync()
        self.assertEqual(len(self.urls), asked_first * 3)

    def test_a_pull_replaces_the_old_figures_and_forgets_dropped_districts(self):
        old = timezone.now() - timedelta(days=90)
        quarter("الياسمين", deals=1, average=1, fetched_at=old)
        quarter("حي لم يعد منشورًا", fetched_at=old)
        self.run_sync()
        self.assertEqual(DistrictQuarterPrice.objects.get(district="الياسمين", unit_type=VILLA).deals, 28)
        self.assertFalse(DistrictQuarterPrice.objects.filter(district="حي لم يعد منشورًا").exists())

    def test_a_refusal_ends_the_run_at_once(self):
        with self.assertRaisesMessage(CommandError, "HTTP 429"):
            self.run_sync(lambda url: httpx.Response(429, request=httpx.Request("GET", url)))
        self.assertEqual(len(self.urls), 1)
        self.assertIsNone(SyncProgress.objects.get(task="indicator_prices").last_full_scan_at)

    def test_the_firewall_s_page_is_a_refusal_too(self):
        def answer(url):
            if asked(url) is None:
                return self.answer(url)
            return httpx.Response(200, text="<html><title>Request Rejected</title></html>", request=httpx.Request("GET", url))

        with self.assertRaisesMessage(CommandError, "جدار الحماية"):
            self.run_sync(answer)
        self.assertEqual(len(self.urls), 2)
        self.assertEqual(DistrictQuarterPrice.objects.count(), 0)

    def test_a_site_that_does_not_answer_ends_the_run_and_is_asked_again_next_time(self):
        def answer(url):
            raise httpx.ConnectTimeout("slow", request=httpx.Request("GET", url))

        with self.assertRaisesMessage(CommandError, "لا تجيب"):
            self.run_sync(answer)
        self.assertEqual(len(self.urls), sync_indicator_prices.TRIES)
        self.assertIsNone(SyncProgress.objects.get(task="indicator_prices").last_full_scan_at)

    def test_one_page_without_an_answer_leaves_the_city_to_be_pulled_again(self):
        def answer(url):
            chosen = asked(url)
            if chosen and chosen[1] == FLOOR:
                return httpx.Response(503, request=httpx.Request("GET", url))
            return self.answer(url)

        self.assertIn("صفحات بلا إجابة: 1", self.run_sync(answer))
        self.assertEqual(DistrictQuarterPrice.objects.filter(unit_type=FLOOR).count(), 0)
        self.assertEqual(DistrictQuarterPrice.objects.filter(unit_type=DUPLEX).count(), 2)
        self.assertIsNone(SyncProgress.objects.get(task="indicator_prices").last_full_scan_at)

    def test_a_city_the_platform_has_no_page_for_is_passed_over(self):
        output = self.run_sync(lambda url: httpx.Response(404, request=httpx.Request("GET", url)))
        self.assertIn("لا صفحة لها", output)
        self.assertEqual(len(self.urls), 1)

    def test_nothing_is_asked_when_no_city_is_chosen(self):
        SyncCity.objects.update(is_selected=False)
        self.assertIn("لا توجد مدينة مختارة", self.run_sync())
        self.assertEqual(self.urls, [])
