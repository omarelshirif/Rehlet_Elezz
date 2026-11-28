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

# district_name and district_key are the matcher's: one rule for what a district is called,
# whoever asks. They are read from here too, as they always were.
from .matcher import (
    MONTHLY_RENT_CEILING, PER_METRE_CEILING, canonical_property_type, district_key, district_name, norm_text,
    priced_by_the_metre, purpose_group,
)
from .models import CityIndicator, DistrictDeal, DistrictQuarterPrice, DistrictRent, DistrictSupply, Property
from .rega import DUPLEX, FLAT, FLOOR, LAND, VILLA

# Fewer deals than this say too little about a district.
MIN_DEALS = 10
# And fewer listings than this say too little about what a district is asking.
MIN_LISTINGS = 5
# Within this of the average an asking price for a square metre is called close to it.
NEAR = 0.10
# A year's rent is for the whole home, and the average is across homes of every size: among
# the flats now up for rent, three rooms ask about a quarter more than two and two about two
# fifths more than one. So a rent is called close within a wider reach than a price per metre.
NEAR_RENT = 0.25
# (fewer deals, contracts or listings than this, how much wider "close" is): a small sample's
# average moves with every deal added to it, and ten deals can't carry "above the market" at 11%.
SMALL_SAMPLES = ((20, 0.10), (40, 0.05))
# The newest quarters a district is read over: a year of deals.
QUARTERS = 4
# A price per metre outside these is a slip in the listing (a price in thousands, a rent).
LOWEST_PER_METRE, HIGHEST_PER_METRE = 100, 100_000
# Further from the average than this either way and the listing's own figures are the odd ones.
WIDEST_RATIO = 5
CACHE_SECONDS = 600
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
_asking_cache = {"at": 0.0, "table": None, "values": None}
_contracts_cache = {"at": 0.0, "table": None}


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
        # In no order: the model's default one would sort every listing by a date with no index.
        .order_by()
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
    tables, counted = {}, {}
    for group, by_district in prices.items():
        table = tables[group] = {}
        for key, by_unit in by_district.items():
            figures = {}
            for unit_type, values in by_unit.items():
                kept = counted[(group, *key, unit_type)] = _without_far_ones(values)
                figures[unit_type] = {
                    "average": round(sum(kept) / len(kept)),
                    "listings": len(kept),
                    "enough": len(kept) >= MIN_LISTINGS,
                }
            table[key] = {"city": cities[key], "district": spellings[key].most_common(1)[0][0], "figures": figures}
    _asking_cache.update(at=time.monotonic(), table=tables, values=counted)
    return tables


def _asked_by_the_others(listing, group, unit_type, asking):
    """(average, listings, district) of what the listing's kind asks in its district with the
    listing itself left out, or None when fewer than MIN_LISTINGS others are up. A listing
    judged against an average it is part of pulls the average towards itself: with five
    listings it was a fifth of what it was measured by."""
    key = (norm_text(listing.city), district_key(listing.district))
    asked = _listing_tables()[group].get(key)
    values = _asking_cache["values"].get((group, *key, unit_type))
    if not asked or not values:
        return None
    total, count = sum(values), len(values)
    among_them = listing.is_active and not listing.hidden_by_staff and listing.duplicate_of_id is None
    if among_them and asking in values:
        total, count = total - asking, count - 1
    if count < MIN_LISTINGS:
        return None
    return total / count, count, asked["district"]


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
    if priced_by_the_metre(price, by_the_metre):
        asking = float(price)
    elif price < PER_METRE_CEILING:
        # Nothing sells whole for this little.
        return None
    elif area and area > 0:
        asking = price / float(area)
    else:
        return None
    return asking if LOWEST_PER_METRE <= asking <= HIGHEST_PER_METRE else None


def asking_per_metre(listing, by_the_metre=False):
    """The listing's price for one square metre, or None when its figures can't give one."""
    return per_metre(listing.price_value, listing.area, by_the_metre)


def near_reach(measure, count):
    """How far from the average an asking figure is still called close to it: wider for a
    year's rent than for a square metre, and wider the fewer deals the average rests on."""
    usual = NEAR_RENT if measure == "year" else NEAR
    return usual + next((wider for fewer_than, wider in SMALL_SAMPLES if count < fewer_than), 0)


def _note(basis, measure, asking, average, count, period, district, kind):
    ratio = asking / average
    if not 1 / WIDEST_RATIO <= ratio <= WIDEST_RATIO:
        return None
    close = abs(ratio - 1) <= near_reach(measure, count)
    return {
        "basis": basis, "measure": measure,
        "average": round(average),
        "asking": round(asking),
        "difference": round((ratio - 1) * 100),
        "verdict": "near" if close else "above" if ratio > 1 else "below",
        "deals": count,
        "period": period,
        "district": district,
        "kind": kind,
    }


def _rent_note(listing):
    """A listing for rent beside what its own kind rents for a year in its district: by the
    Ejar network's contracts where there are enough of them, else by the other listings now
    up. Neither average knows a home's size, and the note's `kind` says so."""
    unit_type = RENT_UNIT_TYPE_OF.get(canonical_property_type(listing.property_type))
    asking = yearly_rent(listing.price_value, listing.rent_period)
    if unit_type is None or asking is None:
        return None
    kind = f"{RENT_KIND_LABELS[unit_type]} بكل مساحاتها"
    contracts = contracts_table().get((norm_text(listing.city), district_key(listing.district)))
    figure = contracts["figures"].get(unit_type) if contracts else None
    if figure and figure["enough"]:
        return _note(
            "contracts", "year", asking, figure["average"], figure["deals"], contracts["period"],
            contracts["district"], kind,
        )
    others = _asked_by_the_others(listing, "rent", unit_type, asking)
    if others is None:
        return None
    average, count, district = others
    return _note("listings", "year", asking, average, count, "", district, kind)


def market_for(listing):
    """{"basis", "measure", "average", "asking", "difference", "verdict", "deals", "period",
    "district", "kind"} for a listing whose kind has enough to compare with in its district,
    else None. `difference` is the listing against the average in percent, and `verdict` is
    "above", "below" or "near" (see near_reach for how near).

    A listing for sale is read a square metre against a square metre (`measure` "metre"):
    against the Authority's deals where its district has enough of them (`basis` "deals",
    `deals` how many, `period` when), else against what the platform's other listings of its
    kind ask there (`basis` "listings", `deals` the listings, `period` empty): asking
    prices, not deals, and the note must say so.
    A listing for rent is read a year's rent against a year's rent (`measure` "year"):
    against the Ejar network's contracts where its district has enough of them (`basis`
    "contracts", `deals` the contracts, `period` their year), else against the platform's
    other listings for rent (`basis` "listings", `deals` the listings, `period` empty)."""
    if not listing.district:
        return None
    group = purpose_group(listing.purpose)
    if group == "rent":
        return _rent_note(listing)
    if group != "sale":
        return None
    unit_type = unit_type_of(listing)
    asking = asking_per_metre(listing, by_the_metre=unit_type == LAND) if unit_type else None
    if asking is None:
        return None
    found = _table().get((norm_text(listing.city), district_key(listing.district), unit_type))
    if found and found[0] >= MIN_DEALS:
        deals, average, district, period = found
        return _note("deals", "metre", asking, average, deals, period, district, KIND_LABELS[unit_type])
    others = _asked_by_the_others(listing, "sale", unit_type, asking)
    if others is None:
        return None
    average, count, district = others
    return _note("listings", "metre", asking, average, count, "", district, KIND_LABELS[unit_type])
