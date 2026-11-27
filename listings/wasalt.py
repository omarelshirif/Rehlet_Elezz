"""Reading Wasalt's listings into what a Property row stores.

Wasalt's list pages carry their listings as data inside the page, each already saying its
kind, purpose, price, district and licence, so nothing here is read out of free text.
wasalt_cities.json is the site's own city list (name and id) as its pages gave it when the
sync was built; a chosen city is pulled only when that list has it.

The advertiser's number is not read: Wasalt shows it only after the visitor gives their own.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from .maps import map_link
from .matcher import norm_text
from .sync_runner import source_datetime

SITE = "https://wasalt.sa/"
EXTERNAL_ID_PREFIX = "wasalt-"
# Said plainly, as the other syncs do, instead of posing as a browser.
USER_AGENT = "RehletElezzSync/1.0"

PURPOSES = {"sale": "للبيع", "rent": "للإيجار"}
RENT_PERIODS = {"yearly": "annual", "monthly": "monthly", "daily": "daily"}
LIVE_STATUS = "approved"
# The size the site's own listing page shows its photos at.
PHOTO_URL = "https://imagedelivery.net/1DNKFJPRaeUdy_j8F7HT3w/production/properties/{listing}/images/{name}/width=800,quality=60,format=auto"
PHOTO_NAME = re.compile(r"[\w.-]+")
PAGE_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
# What the area column can hold; a few listings carry a nonsense size.
MAX_AREA = 10_000_000


@lru_cache(maxsize=1)
def _city_ids():
    rows = json.loads((Path(__file__).parent / "wasalt_cities.json").read_text(encoding="utf-8"))
    ids = {}
    # The file lists the busiest cities first, so of two with one name the busier is kept.
    for row in rows:
        ids.setdefault(norm_text(row["name"]), row["id"])
    return ids


def city_id(name):
    """Wasalt's id for a city, compared the way the matcher compares cities; None when it lists none."""
    return _city_ids().get(norm_text(name))


def page_listings(html):
    """(listings, pages in the whole list) from a list page, or None when the page carries no list.
    Developers' projects sit among the listings as nested lists and are left out."""
    found = PAGE_DATA.search(html or "")
    if not found:
        return None
    try:
        data = json.loads(found.group(1))
        result = data["props"]["pageProps"]["searchResult"]
        entries = result["properties"]
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(entries, list):
        return None
    listings = [
        entry for entry in entries
        if isinstance(entry, dict) and entry.get("id") and isinstance(entry.get("propertyInfo"), dict)
    ]
    return listings, _whole(result.get("totalPages")) or 0


def updated_at(item):
    """When the listing last changed, which is what the newest-first list is ordered by."""
    return next(filter(None, (source_datetime(item.get(key)) for key in ("updatedAt", "publishedAt", "createdAt"))), None)


def site_city_id(item):
    return _whole((item.get("propertyInfo") or {}).get("cityId"))


def listing_link(item) -> str:
    info = item.get("propertyInfo") or {}
    # The site finds a listing by the number that ends its address, whatever words come before.
    words = info.get("slug") or "x-{}".format(item.get("id"))
    return f"{SITE}property/{info.get('propertyFor')}/{words}"


def photo_urls(item):
    names = (item.get("propertyFiles") or {}).get("images") or []
    return [
        PHOTO_URL.format(listing=item["id"], name=name)
        for name in names if isinstance(name, str) and PHOTO_NAME.fullmatch(name)
    ]


def rent_price(info):
    """(amount, period) of a rental: the period the advertiser chose to show, else the yearly rent."""
    periods = info.get("rentFreq") if isinstance(info.get("rentFreq"), dict) else {}
    shown = next((entry for entry in periods.values() if isinstance(entry, dict) and entry.get("default_freq")), None)
    for entry in (shown, periods.get("yearly")):
        if isinstance(entry, dict) and entry.get("freq") in RENT_PERIODS and _whole(entry.get("amount")):
            return _whole(entry["amount"]), RENT_PERIODS[entry["freq"]]
    amount = _whole(info.get("expectedRent"))
    return (amount, "annual") if amount else (None, "")


def listing_fields(item):
    """What a Property row stores for a listing, or None when it doesn't say what it is or isn't up."""
    info = item.get("propertyInfo") or {}
    purpose = PURPOSES.get(info.get("propertyFor"))
    kind = " ".join(str(info.get("propertySubType") or "").split())
    if not purpose or not kind or info.get("statusTypeSlug") not in (None, LIVE_STATUS):
        return None

    if info.get("propertyFor") == "rent":
        price, rent_period = rent_price(info)
    else:
        price, rent_period = _whole(info.get("salePrice")), ""
    details = {entry.get("key"): entry.get("value") for entry in item.get("attributes") or [] if isinstance(entry, dict)}
    owner = item.get("propertyOwner") or {}
    contact_name = _text((item.get("leadContactInfo") or {}).get("ownerName"))
    title = _text(info.get("title"))
    city = _text(info.get("city"))

    fields = {
        "title": "",  # Property.save() builds it from type, purpose and district.
        "property_type": kind,
        "purpose": purpose,
        "city": city,
        "district": _district(info.get("district"), city),
        "price_display": f"{price:,}" if price else "0",
        "rent_period": rent_period,
        "area": _area(item.get("floorSize")),
        "rooms": _count(details.get("noOfBedrooms")),
        "bathrooms": _count(details.get("noOfBathrooms")),
        "livings": _count(details.get("noOfLivingrooms")),
        "description": "\n".join(filter(None, (title, _text(item.get("regaMojDesc"))))),
        "link": listing_link(item),
        "license_number": _text(owner.get("regaAdvLicNo")) or None,
        "is_active": True,
        "source_ended_at": None,
    }
    age = _age(details.get("completionYear"))
    if age:
        fields["age"] = age
    advertiser = _text(owner.get("managedBy")) or contact_name
    if advertiser:
        fields["advertiser_name"] = advertiser[:255]
    person = _text(owner.get("resEmployee")) or contact_name
    if person:
        fields["agent_name"] = person[:200]
    role = "مالك" if owner.get("isOwnerProperty") else _text(owner.get("arUserRole"))
    if role:
        fields["advertiser_type"] = role[:100]
    point = item.get("location") or {}
    location = map_link(point.get("lat"), point.get("lon"))
    if location:
        fields["location_url"] = location
    listed = source_datetime(item.get("publishedAt")) or source_datetime(item.get("createdAt"))
    if listed:
        fields["listed_at"] = listed
    return fields


def _text(value) -> str:
    return " ".join(str(value or "").split())


def _whole(value):
    """A positive whole number from what the site sends as a number or as text, else None."""
    if isinstance(value, bool):
        return None
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _count(value):
    """Rooms as a number. Projects write ranges ("2 ،3") here; those are not a count."""
    number = _whole(value) if isinstance(value, (int, float)) or str(value).strip().isdigit() else None
    return number if number is not None and number < 1000 else None


def _area(value):
    try:
        area = round(float(value), 2)
    except (TypeError, ValueError):
        return None
    return area if 0 < area < MAX_AREA else None


def _age(value) -> str:
    """ "جديد" or "8 سنة": the building's age the way the matcher reads it."""
    years = _whole(value)
    if years:
        return f"{years} سنة"
    return _text(value)[:50] if isinstance(value, str) else ""


def _district(name, city) -> str:
    """ "حي الربوة - بقيق" as the rest of the platform writes it: "الربوة"."""
    district = _text(name)
    if city and district.endswith(f" - {city}"):
        district = district[: -len(f" - {city}")]
    return (district[3:] if district.startswith("حي ") else district)[:100]
