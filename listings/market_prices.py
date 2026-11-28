"""How a listing's asking price sits against the deals really made in its district.

The figures are the Real Estate General Authority's (see rega.py): for one district and one
kind of unit, the average price of a square metre in each quarter and how many deals it rests
on. A listing is set beside its own kind in its own district over the newest four quarters,
and the note says how many deals that is and when. Only listings for sale are looked up, and
only the kinds of unit the Authority publishes a price per metre for.
"""
import statistics
import time
from collections import Counter

from .matcher import MONTHLY_RENT_CEILING, PER_METRE_CEILING, canonical_property_type, norm_text, purpose_group
from .models import CityIndicator, DistrictDeal, DistrictQuarterPrice, DistrictRent, DistrictSupply, Property
from .rega import DUPLEX, FLAT, FLOOR, LAND, VILLA

# Fewer deals than this say too little about a district.
MIN_DEALS = 10
# And fewer listings than this say too little about what a district is asking.
MIN_LISTINGS = 5
# Within this of the average an asking price is called close to it.
NEAR = 0.10
# The newest quarters a district is read over: a year of deals.
QUARTERS = 4
# A price per metre outside these is a slip in the listing (a price in thousands, a rent).
LOWEST_PER_METRE, HIGHEST_PER_METRE = 100, 100_000
# Further from the average than this either way and the listing's own figures are the odd ones.
WIDEST_RATIO = 5
CACHE_SECONDS = 600
# The word a district's name comes after in a listing ("حي الياسمين", "شارع حائل حي ظهرة لبن").
# "ضاحية" is no such word: ضاحية نمار and نمار are two districts.
DISTRICT_WORD = "حي"
# The side of a district, the way some listings write it: the way the Authority does.
SIDE_SPELLINGS = {
    "الغربيه": "الغربي", "الشرقيه": "الشرقي", "الشماليه": "الشمالي", "الجنوبيه": "الجنوبي", "الوسطي": "الاوسط",
}
# A whole name the way some listings write it: the way the Authority does.
OTHER_SPELLINGS = {"المغرزات": "مغرزات", "غبيره": "غبيرا", "مطار الملك خالد": "مطار الملك خالد الدولي"}
# Longer than this, or on more than one line, and a listing's "district" is a piece of its
# advert's text, not a name.
LONGEST_NAME = 50
# A listing's type, the way the matcher spells it: the Authority's kind of unit. A type that
# is more than one unit (فيلا مع شقة) or another use of land (أرض تجارية) has no figure.
UNIT_TYPE_OF = {
    "ارض": LAND, "ارض سكنيه": LAND, "فيلا": VILLA, "شقه": FLAT, "دور": FLOOR, "دوبلكس": DUPLEX,
}
# How the note names the deals it compares with.
KIND_LABELS = {LAND: "الأراضي السكنية", VILLA: "الفلل", FLAT: "الشقق", FLOOR: "الأدوار", DUPLEX: "الدوبلكس"}
# The kinds of home a rent is compared within, the way the Ejar network names them.
STUDIO = "استوديو"
RENT_UNIT_TYPE_OF = {"شقه": FLAT, "فيلا": VILLA, "دور": FLOOR, "دوبلكس": DUPLEX, "استوديو": STUDIO}
RENT_KIND_LABELS = {FLAT: "الشقق", VILLA: "الفلل", FLOOR: "الأدوار", DUPLEX: "الدوبلكس", STUDIO: "الاستوديوهات"}
# A year's rent outside these is a slip in the listing (a sale price, a nightly rate).
LOWEST_YEARLY_RENT, HIGHEST_YEARLY_RENT = 5_000, 5_000_000
QUARTER_NAMES = {1: "الأول", 2: "الثاني", 3: "الثالث", 4: "الرابع"}
MONTH_NAMES = (
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
)

_cache = {"at": 0.0, "table": None}
_asking_cache = {"at": 0.0, "table": None}
_contracts_cache = {"at": 0.0, "table": None}


def district_name(value):
    """The district's own name out of what a listing gives as its district: without the street
    before it ("شارع حائل حي ظهرة لبن"), the word "حي" and a source's number after it
    ("الخير صلبوخ حريملاء 6973784"). "" when the value is no name at all."""
    text = str(value or "").strip()
    if not text or len(text) > LONGEST_NAME or "\n" in text or text[0].isdigit():
        return ""
    words = text.split()
    spelled = [norm_text(word) for word in words]
    # What comes after the last "حي" that has a name after it.
    marks = [at for at, word in enumerate(spelled[:-1]) if word == DISTRICT_WORD]
    if marks:
        words = words[marks[-1] + 1:]
    while len(words) > 1 and words[-1].isdigit():
        words = words[:-1]
    return " ".join(words)


def district_key(name):
    """A district's name the way both the listings and the Authority can be looked up by:
    the name alone (see district_name), in the matcher's letters, with the spellings listings
    differ on brought to one."""
    words = norm_text(district_name(name)).split()
    if not words:
        return ""
    words[-1] = SIDE_SPELLINGS.get(words[-1], words[-1])
    key = " ".join(words)
    # الصفا / الصفاء, الشفا / الشفاء: one district either way.
    if len(key) > 3 and key.endswith("ء"):
        key = key[:-1]
    return OTHER_SPELLINGS.get(key, key)


def forget():
    """Drop the remembered tables: after a sync, and between tests."""
    _cache["table"] = None
    _asking_cache["table"] = None
    _contracts_cache["table"] = None


def _table():
    """{(city, district key, unit type): (deals, average per metre, name, period)} over each
    city's newest QUARTERS quarters, a quarter's average weighing as much as its deals."""
    if _cache["table"] is not None and time.monotonic() - _cache["at"] < CACHE_SECONDS:
        return _cache["table"]
    rows = list(
        DistrictQuarterPrice.objects.filter(deals__gt=0, average_per_metre__gt=0)
        .values_list("city", "district", "unit_type", "year", "quarter", "deals", "average_per_metre")
    )
    newest = {}
    for city, _, _, year, quarter, _, _ in rows:
        newest[city] = max(newest.get(city, 0), year * 4 + quarter - 1)
    sums = {}
    for city, district, unit_type, year, quarter, deals, average in rows:
        if newest[city] - (year * 4 + quarter - 1) >= QUARTERS:
            continue
        kept = sums.setdefault((norm_text(city), district_key(district), unit_type), [0, 0.0, district, city])
        kept[0] += deals
        kept[1] += average * deals
    table = {}
    for key, (deals, weighed, district, city) in sums.items():
        table[key] = (deals, weighed / deals, district, _period(newest[city]))
    _cache.update(at=time.monotonic(), table=table)
    return table


def _period(newest):
    """The year of deals that ends with this quarter, in words."""
    year, quarter = divmod(newest, 4)
    return f"السنة المنتهية بالربع {QUARTER_NAMES[quarter + 1]} {year}"


def _without_far_ones(values):
    """Asking prices with the ones far from the rest dropped (Tukey's fences): a listing with
    a slip in its price or area must not move a district's average."""
    if len(values) < 4:
        return values
    low, _, high = statistics.quantiles(values, n=4)
    reach = (high - low) * 1.5
    return [value for value in values if low - reach <= value <= high + reach]


def yearly_rent(price, rent_period):
    """What a listing asks for a year, or None when its figures can't give one. A small rent
    is a month's whatever the listing calls it (see the matcher), and a night's rate is no
    rent to compare."""
    if not price or price <= 0 or rent_period == "daily":
        return None
    yearly = float(price) * 12 if rent_period == "monthly" or price < MONTHLY_RENT_CEILING else float(price)
    return yearly if LOWEST_YEARLY_RENT <= yearly <= HIGHEST_YEARLY_RENT else None


def _listing_tables():
    """What the platform's own listings ask, district by district, for sale and for rent:
    {"sale" | "rent": {(city, district key): {"city", "district", "figures": {unit type:
    {"average", "listings", "enough"}}}}}. For sale `average` is SAR per square metre, for
    rent SAR for a year; both are across the listings still up and not hidden, the far ones
    left out, and `enough` is False under MIN_LISTINGS listings. One advert posted on two
    sources counts once (see duplicates.py). A district the listings spell in several ways is
    one row (see district_key), under the spelling most of them use."""
    if _asking_cache["table"] is not None and time.monotonic() - _asking_cache["at"] < CACHE_SECONDS:
        return _asking_cache["table"]
    rows = (
        Property.objects.filter(is_active=True, hidden_by_staff=False, price_value__gt=0, duplicate_of__isnull=True)
        .exclude(district="").exclude(district__isnull=True)
        .values_list("city", "district", "purpose", "property_type", "price_value", "area", "rent_period")
    )
    prices, spellings, cities = {"sale": {}, "rent": {}}, {}, {}
    for city, district, purpose, property_type, price, area, rent_period in rows.iterator():
        group = purpose_group(purpose)
        kind = canonical_property_type(property_type)
        if group == "sale":
            unit_type = UNIT_TYPE_OF.get(kind)
            asking = per_metre(price, area, by_the_metre=unit_type == LAND) if unit_type else None
        elif group == "rent":
            unit_type = RENT_UNIT_TYPE_OF.get(kind)
            asking = yearly_rent(price, rent_period) if unit_type else None
        else:
            continue
        name = district_name(district)
        if asking is None or not name:
            continue
        key = (norm_text(city), district_key(district))
        prices[group].setdefault(key, {}).setdefault(unit_type, []).append(asking)
        spellings.setdefault(key, Counter())[name] += 1
        cities.setdefault(key, city)
    tables = {}
    for group, by_district in prices.items():
        table = tables[group] = {}
        for key, by_unit in by_district.items():
            figures = {}
            for unit_type, values in by_unit.items():
                kept = _without_far_ones(values)
                figures[unit_type] = {
                    "average": round(sum(kept) / len(kept)),
                    "listings": len(kept),
                    "enough": len(kept) >= MIN_LISTINGS,
                }
            table[key] = {"city": cities[key], "district": spellings[key].most_common(1)[0][0], "figures": figures}
    _asking_cache.update(at=time.monotonic(), table=tables)
    return tables


def asking_table():
    """What the listings for sale ask for a square metre (see _listing_tables)."""
    return _listing_tables()["sale"]


def rent_table():
    """What the listings for rent ask for a year (see _listing_tables)."""
    return _listing_tables()["rent"]


def period_label(period):
    """"2026-Q3" -> "الربع الثالث 2026", "2026-09" -> "سبتمبر 2026"."""
    year, _, rest = str(period).partition("-")
    try:
        if rest.startswith("Q"):
            return f"الربع {QUARTER_NAMES[int(rest[1:])]} {year}"
        return f"{MONTH_NAMES[int(rest) - 1]} {year}"
    except (KeyError, IndexError, ValueError):
        return str(period)


def city_market():
    """The newest figure the Authority publishes about each city as a whole (see
    rega.city_indicators), for the valuation page:

    [{"city",
      "sale": [{"label", "average", "deals", "change", "period"}] by kind of unit,
      "rental_indices": [{"label", "value", "change", "period"}],
      "rent_to_income": {"value", "change", "period"} or None,
      "rental_increase": {"value", "change", "period"} or None}]

    `change` is in percent from the period before and may be None; `period` is in words."""
    newest = {}
    for row in CityIndicator.objects.values("city", "key", "label", "period", "value", "change", "count"):
        kept = newest.get((row["city"], row["key"]))
        if kept is None or row["period"] > kept["period"]:
            newest[(row["city"], row["key"])] = row
    cities = {}
    for (city, key), row in newest.items():
        market = cities.setdefault(city, {
            "city": city, "sale": {}, "rental_indices": [], "rent_to_income": None, "rental_increase": None,
        })
        point = {"value": row["value"], "change": row["change"], "period": period_label(row["period"])}
        kind, _, name = key.partition(":")
        if kind == "sale_metre":
            if name in KIND_LABELS:
                market["sale"][name] = {
                    "label": KIND_LABELS[name], "average": round(row["value"]), "deals": row["count"] or 0,
                    "change": row["change"], "period": point["period"],
                }
        elif kind == "rental_index":
            market["rental_indices"].append({"label": row["label"], **point})
        elif key in ("rent_to_income", "rental_increase"):
            market[key] = point
    for market in cities.values():
        market["sale"] = [market["sale"][unit_type] for unit_type in KIND_LABELS if unit_type in market["sale"]]
        # The general index first, then the kinds of unit.
        market["rental_indices"].sort(key=lambda index: ("العام" not in index["label"], index["label"]))
    return [cities[city] for city in sorted(cities)]


def contracts_table():
    """What the Ejar network's contracts say homes rent for, district by district:
    {(city, district key): {"city", "district", "period", "updated_at", "figures": {unit
    type: {"average", "deals", "enough", "change"}}}}. `average` is SAR for a year, `deals`
    the contracts it rests on, `enough` False under MIN_DEALS of them and `change` always
    None (one year is all that is read); `period` is that year in words."""
    if _contracts_cache["table"] is not None and time.monotonic() - _contracts_cache["at"] < CACHE_SECONDS:
        return _contracts_cache["table"]
    table = {}
    for row in DistrictRent.objects.filter(contracts__gt=0, average_yearly__gt=0):
        if row.unit_type not in RENT_KIND_LABELS:
            continue
        kept = table.setdefault((norm_text(row.city), district_key(row.district)), {
            "city": row.city, "district": row.district, "updated_at": row.fetched_at,
            "period": f"السنة المنتهية في {period_label(row.period_to)}", "figures": {},
        })
        kept["figures"][row.unit_type] = {
            "average": round(row.average_yearly), "deals": row.contracts,
            "enough": row.contracts >= MIN_DEALS, "change": None,
        }
    _contracts_cache.update(at=time.monotonic(), table=table)
    return table


def district_extras():
    """What was read by hand about each district from the Authority's services behind a
    login: {(city, district key): {"district", "supply": {"ads", "top"} or None, "recent":
    [{"unit_type", "value", "per_metre", "area"}]}}. `supply` is the licensed adverts now up in the district
    and the kind of unit most advertised; `recent` its newest recorded sale deals, newest
    first. Small tables, read fresh each time the reference is asked for."""
    extras = {}

    def of(row):
        return extras.setdefault(
            (norm_text(row.city), district_key(row.district)), {"district": row.district, "supply": None, "recent": []},
        )

    for row in DistrictSupply.objects.all():
        of(row)["supply"] = {"ads": row.active_ads, "top": row.top_unit_type}
    for row in DistrictDeal.objects.order_by("district", "position"):
        of(row)["recent"].append({
            "unit_type": row.unit_type, "value": round(row.value), "per_metre": round(row.per_metre), "area": row.area,
        })
    return extras


def district_market_for(listing):
    """{"district", "supply", "recent"} for the listing's district out of district_extras, or
    None when nothing was read about it. A listing for sale gets the district's newest deals,
    the ones of its own kind of unit first; a listing for rent gets none, they are sales."""
    if not listing.district:
        return None
    read = district_extras().get((norm_text(listing.city), district_key(listing.district)))
    if not read:
        return None
    recent = []
    if purpose_group(listing.purpose) == "sale":
        own = unit_type_of(listing)
        # A stable sort: the service's newest-first order holds within each half.
        recent = sorted(read["recent"], key=lambda deal: deal["unit_type"] != own)
    if not read["supply"] and not recent:
        return None
    return {"district": read["district"], "supply": read["supply"], "recent": recent}


def district_reference():
    """What the valuation page shows, district by district and kind of unit by kind of unit:
    the Authority's average price per metre over the city's newest QUARTERS quarters, with
    its deals and how far it moved from the QUARTERS before them, and beside it what the
    platform's own listings ask (see asking_table).

    {"cities": [{"city", "period", "previous_period"}], "kinds": [{"unit_type", "label"}],
     "updated_at", "min_deals", "min_listings",
     "districts": [{"city", "district", "deals", "listings",
                    "figures": {unit type: {"average", "deals", "enough", "change"}},
                    "asking": {unit type: {"average", "listings", "enough"}},
                    "supply", "recent" (see district_extras)}],
     "rent": {"kinds": [{"unit_type", "label"}], "period", "updated_at",
              "districts": [the same rows for a year's rent: `figures` from the Ejar
              network's contracts (see contracts_table), `asking` from the listings]},
     "market": the cities as a whole (see city_market)},
    the district with the most deals first, and for rent the one with the most listings. In
    `figures`, `enough` is False under MIN_DEALS deals, and `change` is in percent and None
    unless both years have enough deals. A district is named the Authority's way when it has
    figures from it."""
    rows = list(
        DistrictQuarterPrice.objects.filter(deals__gt=0, average_per_metre__gt=0)
        .values_list("city", "district", "unit_type", "year", "quarter", "deals", "average_per_metre", "fetched_at")
    )
    newest, updated_at = {}, None
    for city, _, _, year, quarter, _, _, fetched_at in rows:
        newest[city] = max(newest.get(city, 0), year * 4 + quarter - 1)
        updated_at = fetched_at if updated_at is None else max(updated_at, fetched_at)
    # {(city, district): {unit type: [[deals, weighed] this year, [deals, weighed] the year before]}}
    sums = {}
    for city, district, unit_type, year, quarter, deals, average, _ in rows:
        age = newest[city] - (year * 4 + quarter - 1)
        if age >= 2 * QUARTERS or unit_type not in KIND_LABELS:
            continue
        years = sums.setdefault((city, district), {}).setdefault(unit_type, [[0, 0.0], [0, 0.0]])
        years[age // QUARTERS][0] += deals
        years[age // QUARTERS][1] += average * deals
    districts = {}
    for (city, district), by_unit in sums.items():
        figures = {}
        for unit_type, ((deals, weighed), (before_deals, before_weighed)) in by_unit.items():
            if not deals:
                continue
            average = weighed / deals
            both = deals >= MIN_DEALS and before_deals >= MIN_DEALS
            figures[unit_type] = {
                "average": round(average),
                "deals": deals,
                "enough": deals >= MIN_DEALS,
                "change": round((average / (before_weighed / before_deals) - 1) * 100) if both else None,
            }
        if figures:
            districts[(norm_text(city), district_key(district))] = {
                "city": city, "district": district, "figures": figures, "asking": {}, "listings": 0,
                "deals": sum(figure["deals"] for figure in figures.values()),
            }
    for key, asked in asking_table().items():
        row = districts.setdefault(key, {
            "city": asked["city"], "district": asked["district"], "figures": {}, "asking": {}, "listings": 0, "deals": 0,
        })
        row["asking"] = asked["figures"]
        row["listings"] = sum(figure["listings"] for figure in asked["figures"].values())
    extras = district_extras()
    for key, row in districts.items():
        read = extras.get(key, {})
        row["supply"] = read.get("supply")
        row["recent"] = read.get("recent", [])
    rents, rents_updated, rent_period = {}, None, None
    for key, contracts in contracts_table().items():
        rents[key] = {
            "city": contracts["city"], "district": contracts["district"], "figures": contracts["figures"],
            "asking": {}, "listings": 0, "deals": sum(figure["deals"] for figure in contracts["figures"].values()),
        }
        rents_updated = contracts["updated_at"] if rents_updated is None else max(rents_updated, contracts["updated_at"])
        rent_period = contracts["period"]
    for key, asked in rent_table().items():
        row = rents.setdefault(key, {
            "city": asked["city"],
            # Under the name the sale rows carry, so one district reads the same in both.
            "district": districts[key]["district"] if key in districts else asked["district"],
            "figures": {}, "asking": {}, "listings": 0, "deals": 0,
        })
        row["asking"] = asked["figures"]
        row["listings"] = sum(figure["listings"] for figure in asked["figures"].values())
    return {
        "market": city_market(),
        "rent": {
            "kinds": [{"unit_type": unit_type, "label": label} for unit_type, label in RENT_KIND_LABELS.items()],
            "period": rent_period,
            "updated_at": rents_updated,
            "districts": sorted(rents.values(), key=lambda row: (-row["deals"], -row["listings"], row["district"])),
        },
        "cities": [
            {"city": city, "period": _period(index), "previous_period": _period(index - QUARTERS)}
            for city, index in sorted(newest.items())
        ],
        "kinds": [{"unit_type": unit_type, "label": label} for unit_type, label in KIND_LABELS.items()],
        "updated_at": updated_at,
        "min_deals": MIN_DEALS,
        "min_listings": MIN_LISTINGS,
        "districts": sorted(districts.values(), key=lambda row: (-row["deals"], -row["listings"], row["district"])),
    }


def unit_type_of(listing):
    """The Authority's kind of unit for the listing's type, or None when it publishes none."""
    return UNIT_TYPE_OF.get(canonical_property_type(listing.property_type))


def per_metre(price, area, by_the_metre=False):
    """A price for one square metre, or None when the figures can't give one.
    `by_the_metre`: a small price is already for one metre, the way land is often priced."""
    if not price or price <= 0:
        return None
    if price < PER_METRE_CEILING:
        # Nothing sells whole for this little.
        if not by_the_metre:
            return None
        asking = float(price)
    elif area and area > 0:
        asking = price / float(area)
    else:
        return None
    return asking if LOWEST_PER_METRE <= asking <= HIGHEST_PER_METRE else None


def asking_per_metre(listing, by_the_metre=False):
    """The listing's price for one square metre, or None when its figures can't give one."""
    return per_metre(listing.price_value, listing.area, by_the_metre)


def _verdict(ratio):
    return "near" if abs(ratio - 1) <= NEAR else "above" if ratio > 1 else "below"


def _rent_note(listing):
    """A listing for rent beside what its own kind rents for a year in its district: by the
    Ejar network's contracts where there are enough of them, else by the listings now up."""
    unit_type = RENT_UNIT_TYPE_OF.get(canonical_property_type(listing.property_type))
    if unit_type is None:
        return None
    key = (norm_text(listing.city), district_key(listing.district))
    contracts = contracts_table().get(key)
    figure = contracts["figures"].get(unit_type) if contracts else None
    if figure and figure["enough"]:
        basis, average, count, period, district = "contracts", figure["average"], figure["deals"], contracts["period"], contracts["district"]
    else:
        asked = rent_table().get(key)
        figure = asked["figures"].get(unit_type) if asked else None
        if not figure or not figure["enough"]:
            return None
        basis, average, count, period, district = "listings", figure["average"], figure["listings"], "", asked["district"]
    asking = yearly_rent(listing.price_value, listing.rent_period)
    if asking is None:
        return None
    ratio = asking / average
    if not 1 / WIDEST_RATIO <= ratio <= WIDEST_RATIO:
        return None
    return {
        "basis": basis, "measure": "year",
        "average": average,
        "asking": round(asking),
        "difference": round((ratio - 1) * 100),
        "verdict": _verdict(ratio),
        "deals": count,
        "period": period,
        "district": district,
        "kind": RENT_KIND_LABELS[unit_type],
    }


def market_for(listing):
    """{"basis", "measure", "average", "asking", "difference", "verdict", "deals", "period",
    "district", "kind"} for a listing whose kind has enough to compare with in its district,
    else None. `difference` is the listing against the average in percent, and `verdict` is
    "above", "below" or "near".

    A listing for sale is read against the Authority's deals (`basis` "deals"), a square
    metre against a square metre (`measure` "metre"); `deals` is how many and `period` when.
    A listing for rent is read a year's rent against a year's rent (`measure` "year"):
    against the Ejar network's contracts where its district has enough of them (`basis`
    "contracts", `deals` the contracts, `period` their year), else against the platform's
    own listings for rent (`basis` "listings", `deals` the listings, `period` empty)."""
    if not listing.district:
        return None
    group = purpose_group(listing.purpose)
    if group == "rent":
        return _rent_note(listing)
    if group != "sale":
        return None
    unit_type = unit_type_of(listing)
    if unit_type is None:
        return None
    found = _table().get((norm_text(listing.city), district_key(listing.district), unit_type))
    if not found or found[0] < MIN_DEALS:
        return None
    deals, average, district, period = found
    asking = asking_per_metre(listing, by_the_metre=unit_type == LAND)
    if asking is None:
        return None
    ratio = asking / average
    if not 1 / WIDEST_RATIO <= ratio <= WIDEST_RATIO:
        return None
    return {
        "basis": "deals", "measure": "metre",
        "average": round(average),
        "asking": round(asking),
        "difference": round((ratio - 1) * 100),
        "verdict": _verdict(ratio),
        "deals": deals,
        "period": period,
        "district": district,
        "kind": KIND_LABELS[unit_type],
    }
