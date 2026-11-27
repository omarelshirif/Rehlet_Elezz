"""Reading Property Finder's listings into what a Property row stores.

A city's list pages (for sale, for rent) carry their listings as data inside the page, each
with its kind, price, district, licence, broker and the contact number the page itself shows
as a call link. Only those list pages are read: the site refuses this platform on a listing's
own page (403), so those are never asked for, and its robots.txt forbids the search and
sorted addresses, so a list is read in the order the site gives it (promoted first, then newest).
"""
import json
import re
from urllib.parse import quote

from .maps import map_link
from .sync_runner import source_datetime

SITE = "https://www.propertyfinder.sa"
EXTERNAL_ID_PREFIX = "pf-"
# Said plainly, as the other syncs do, instead of posing as a browser.
USER_AGENT = "RehletElezzSync/1.0"

LIST_PATHS = {
    "sale": "/ar/للبيع/{city}/عقارات-للبيع.html",
    "rent": "/ar/للايجار/{city}/عقارات-للايجار.html",
}
# The site's words for a kind, where the rest of the platform uses another.
KINDS = {"طابق كامل": "دور", "عمارة بالكامل": "عمارة", "صالة عرض": "معرض"}
RENT_PERIODS = {"yearly": "annual", "monthly": "monthly", "daily": "daily"}
PAGE_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
MAX_AREA = 10_000_000


def list_url(purpose, city_name, page=1) -> str:
    """A city's list page. The page number goes alone, which is the one query robots.txt allows."""
    path = LIST_PATHS[purpose].format(city="-".join(str(city_name).split()))
    return SITE + quote(path) + (f"?page={page}" if page > 1 else "")


def page_listings(html):
    """(listings, pages in the list, the place the list is for) from a list page, or None when
    the page carries no list. Projects recommended among the listings are left out."""
    found = PAGE_DATA.search(html or "")
    if not found:
        return None
    try:
        props = json.loads(found.group(1))["props"]["pageProps"]
        result = props["searchResult"]
        entries = result["listings"]
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(entries, list):
        return None
    listings = [
        entry["property"] for entry in entries
        if isinstance(entry, dict) and entry.get("listing_type") == "property"
        and isinstance(entry.get("property"), dict) and entry["property"].get("id")
    ]
    place = (props.get("location") or {}).get("name") if isinstance(props.get("location"), dict) else None
    return listings, _whole((result.get("meta") or {}).get("page_count")) or 0, _text(place)


def listed_at(item):
    return source_datetime(item.get("listed_date"))


def city_of(item) -> str:
    return _place(item, "CITY")


def photo_urls(item):
    photos = (image.get("medium") for image in item.get("images") or [] if isinstance(image, dict))
    return [url for url in photos if isinstance(url, str) and url.startswith("https://")]


def contact_number(item) -> str:
    """The number the listing shows as its call link, else its WhatsApp one."""
    numbers = {
        option.get("type"): _text(option.get("value"))
        for option in item.get("contact_options") or [] if isinstance(option, dict)
    }
    number = numbers.get("phone") or numbers.get("whatsapp") or ""
    return number if re.fullmatch(r"\+?\d{8,15}", number) else ""


def listing_fields(item):
    """What a Property row stores for a listing, or None when it doesn't say what it is or isn't up."""
    offered = _text(item.get("offering_type"))
    purpose = "للبيع" if "بيع" in offered else "للإيجار" if "يجار" in offered else None
    kind = _text(item.get("property_type"))
    if not purpose or not kind or item.get("is_available") is False:
        return None

    price_info = item.get("price") if isinstance(item.get("price"), dict) else {}
    price = None if price_info.get("is_hidden") else _whole(price_info.get("value"))
    rent_period = ""
    if purpose == "للإيجار":
        rent_period = RENT_PERIODS.get(price_info.get("period"), "")
        if not rent_period:
            price = None  # A weekly price can't stand in for a monthly or yearly one.
    size = item.get("size") if isinstance(item.get("size"), dict) else {}
    title = _text(item.get("title"))
    description = str(item.get("description") or "").strip()
    amenities = [name for name in item.get("amenity_names") or [] if isinstance(name, str) and name.strip()]

    fields = {
        "title": "",  # Property.save() builds it from type, purpose and district.
        "property_type": KINDS.get(kind, kind),
        "purpose": purpose,
        "city": city_of(item),
        "district": (_place(item, "DISTRICT") or _text((item.get("location") or {}).get("name")))[:100],
        "price_display": f"{price:,}" if price else "0",
        "rent_period": rent_period,
        "area": _area(size.get("value")) if size.get("unit") in (None, "sqm") else None,
        "rooms": _count(item.get("bedrooms_value")),
        "bathrooms": _count(item.get("bathrooms_value")),
        "description": "\n".join(filter(None, (title, description))),
        "features": "، ".join(amenities) or None,
        "link": _text(item.get("share_url")) or None,
        "license_number": _text(item.get("rera")) or None,
        "is_active": True,
        "source_ended_at": None,
    }
    broker = _text((item.get("broker") or {}).get("name"))
    if broker:
        fields["advertiser_name"] = broker[:255]
    agent = _text((item.get("agent") or {}).get("name"))
    if agent:
        fields["agent_name"] = agent[:200]
    number = contact_number(item)
    if number:
        fields["advertiser_phone"] = number
    point = (item.get("location") or {}).get("coordinates") or {}
    location = map_link(point.get("lat"), point.get("lon"))
    if location:
        fields["location_url"] = location
    listed = listed_at(item)
    if listed:
        fields["listed_at"] = listed
    return fields


def _place(item, level) -> str:
    for place in item.get("location_tree") or []:
        if isinstance(place, dict) and place.get("type") == level:
            return _text(place.get("name"))
    return ""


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
    number = _whole(value)
    return number if number is not None and number < 1000 else None


def _area(value):
    try:
        area = round(float(value), 2)
    except (TypeError, ValueError):
        return None
    return area if 0 < area < MAX_AREA else None
