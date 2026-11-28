"""Reading a Haraj real-estate post into what a Property row stores.

Haraj posts are free text: the kind of property and whether it is for sale or rent come from
the post's tags ("شقق للايجار"), and the price, area and rooms from what the title says
plainly or from the licence paragraph a licensed advert ends with. A post that names neither
kind nor purpose in its tags or its licence is left out rather than saved under a guess.
"""
import re

from .maps import map_link
from .sync_runner import source_datetime

SITE = "https://haraj.com.sa/"
EXTERNAL_ID_PREFIX = "haraj-"
# Haraj hides numbers written in a post behind its contact button and leaves this in their place.
HIDDEN_NUMBER_NOTE = "( رقم الجوال يظهر عند الضغط على زر تواصل )"

# The tag's word for the kind, as the rest of the platform writes it.
KINDS = {
    "شقق": "شقة", "شقة": "شقة", "شقه": "شقة",
    "فلل": "فيلا", "فيلا": "فيلا", "فله": "فيلا",
    "اراضي": "أرض", "ارض": "أرض",
    "دور": "دور", "ادوار": "دور",
    "عمائر": "عمارة", "عماير": "عمارة", "عمارات": "عمارة", "عماره": "عمارة",
    "محلات": "محل", "محل": "محل",
    "مكاتب": "مكتب", "مكتب": "مكتب",
    "غرف": "غرفة", "غرفه": "غرفة",
    "استديو": "استوديو", "استوديو": "استوديو", "استديوهات": "استوديو",
    "استراحات": "استراحة", "استراحه": "استراحة",
    "مزارع": "مزرعة", "مزرعه": "مزرعة",
    "مستودعات": "مستودع", "مستودع": "مستودع",
    "شاليهات": "شاليه", "شاليه": "شاليه",
    "بيوت": "بيت", "بيت": "بيت",
}
PURPOSES = {"للبيع": "للبيع", "للايجار": "للإيجار"}
KIND_TAG = re.compile(r"(\S+) (للبيع|للايجار)")

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي"})
UNITS = {"الف": 1_000, "مليون": 1_000_000}
PRICE_WITH_UNIT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(الف|مليون)")
PRICE_WITH_CURRENCY = re.compile(r"(\d{1,3}(?:[.,٬]\d{3})+|\d{4,})\s*(?:ريال|ر\.?\s?س|﷼|sar)", re.IGNORECASE)
AREA = re.compile(r"(\d{2,6})\s*(?:م٢|م2|م²|متر)")
ROOMS = re.compile(r"(\d{1,2})\s*غرف")
PRICE_RANGE = (500, 500_000_000)


def plain(text):
    """Text with Latin digits and one spelling per letter, for reading tags and numbers."""
    return " ".join(str(text or "").translate(DIGITS).translate(LETTERS).split())


def is_request(post) -> bool:
    """Someone looking for a property ("مطلوب شقة"), not offering one."""
    return plain(post.get("title")).startswith("مطلوب")


def kind_and_purpose(tags):
    """("شقة", "للإيجار") from a tag such as "شقق للايجار", or None when no tag says both."""
    for tag in tags or []:
        found = KIND_TAG.fullmatch(plain(tag))
        if found and found.group(1) in KINDS:
            return KINDS[found.group(1)], PURPOSES[found.group(2)]
    return None


def price_in(text):
    """A price stated with a currency or a unit ("980.000ر.س", "670 الف"), else None."""
    text = plain(text)
    found = PRICE_WITH_UNIT.search(text)
    if found:
        value = int(float(found.group(1).replace(",", ".")) * UNITS[found.group(2)])
    else:
        found = PRICE_WITH_CURRENCY.search(text)
        if not found:
            return None
        value = int(re.sub(r"\D", "", found.group(1)))
    return value if PRICE_RANGE[0] <= value <= PRICE_RANGE[1] else None


REQUEST_TITLE = re.compile(r"مطلوب (\S+) (للبيع|للشراء|شراء|للايجار|ايجار)")
REQUEST_PURPOSES = {"للبيع": "للبيع", "للشراء": "للبيع", "شراء": "للبيع", "للايجار": "للإيجار", "ايجار": "للإيجار"}


def kinds_named(title):
    """The kinds of property a title names, in the order written. A number before the word
    makes it a count ("4 غرف"), not what is wanted."""
    words = [word.strip("،,.؛:()-/") for word in plain(title).split()]
    named = []
    for before, word in zip([""] + words, words):
        for candidate in (word, word[2:] if word.startswith("ال") else "", word[1:] if word.startswith("ل") else ""):
            if candidate in KINDS and not before.isdigit() and KINDS[candidate] not in named:
                named.append(KINDS[candidate])
                break
    return named


def purpose_named(title):
    """Buying or renting when the title says one of them, else None."""
    said = {REQUEST_PURPOSES[word.strip("،,.؛:()-/")] for word in plain(title).split() if word.strip("،,.؛:()-/") in REQUEST_PURPOSES}
    return said.pop() if len(said) == 1 else None


def requested_kind(post):
    """What a "مطلوب" post asks for, from its tags or else a title such as "مطلوب شقة للايجار".

    The tag is only the section the poster filed it under, and people file a request for a
    building under flats: when the title names kinds and the tag's is not one of them, the
    title's first is what is wanted, and a purpose the title states wins the same way."""
    title = post.get("title")
    tagged = kind_and_purpose(post.get("tags"))
    if tagged:
        kind, purpose = tagged
        named = kinds_named(title)
        if named and kind not in named:
            kind = named[0]
        return kind, purpose_named(title) or purpose
    found = REQUEST_TITLE.match(plain(title))
    if found and found.group(1) in KINDS:
        return KINDS[found.group(1)], REQUEST_PURPOSES[found.group(2)]
    return None


def districts_named(text, known):
    """The districts a post names as wanted ("في حي الغدير او المروج"), in the order written.
    known maps each district's plain spelling to its name. A name counts only right after
    "حي", "في" or "او", so "السلام عليكم" is not the district السلام."""
    text = plain(text)
    found = []
    for key, name in known.items():
        hit = re.search(rf"(?:^|\s)[بل]?(?:حي|في|او)\s+{re.escape(key)}(?=\s|$|[،,.])", text) if len(key) >= 3 else None
        if hit:
            found.append((hit.start(), name))
    return [name for _, name in sorted(found)]


def request_fields(post, known_districts=None):
    """What a PropertyRequest row stores for a "مطلوب" post. Whatever the post doesn't say
    plainly stays empty: a request with no kind or district is kept but matches nothing.

    The districts the post names are where the customer wants to be; the neighbourhood Haraj
    files the post under is only where they posted it, used when the text names none."""
    kind, purpose = requested_kind(post) or ("", "")
    title = str(post.get("title") or "").strip()
    body = str(post.get("bodyTEXT") or "").replace(HIDDEN_NUMBER_NOTE, "").strip()
    named = districts_named(f"{title} {body}", known_districts or {})
    district = " - ".join(named) or " ".join(str(post.get("geoNeighborhood") or "").split())
    area = number_in(AREA, title)
    fields = {
        "title": " ".join(filter(None, ("مطلوب", kind or "عقار", purpose))),
        "property_type": kind,
        "purpose": purpose,
        "district": district[3:] if district.startswith("حي ") else district,
        "area": f"{area} م²" if area else "",
        # The most they said they would pay, when the title states it; else the market price.
        "min_price": None,
        "max_price": price_in(title),
        "price_display": "سعر السوق",
        "link": SITE + str(post.get("URL") or "").lstrip("/"),
        "customer_note": f"{title}\n{body}".strip(),
        "is_agency_request": False,
        "is_active": True,
        "source_ended_at": None,
    }
    requested = source_datetime(post.get("postDate"))
    if requested:
        fields["requested_at"] = requested
    return fields


def number_in(pattern, text):
    found = pattern.search(plain(text))
    return int(found.group(1)) if found else None


# ── The licence paragraph ─────────────────────────────────────────────────────
# A licensed advert ends with what its licence says, one "label: value" a line, under this
# heading. It is the only place most posts state a price or an area at all.
LICENCE_HEADING = "معلومات العقار حسب الرخص"
NOTHING_SAID = {"", "-", "لا يوجد", "لايوجد", "none", "لا"}
# The licence's labels in plain spelling, and what each is called here.
LICENCE_LABELS = {
    "غرض الاعلان": "purpose", "سعر الوحده": "price", "السعر": "price", "نوع العقار": "kind",
    "عمر العقار": "age", "مساحه العقار": "area", "واجهه العقار": "facade", "عدد الغرف": "rooms",
    "رقم المخطط": "plan_number", "عرض الشارع": "street_width", "الحي": "district",
}
LICENCE_PURPOSES = {"ايجار": "للإيجار", "rent": "للإيجار", "بيع": "للبيع", "sell": "للبيع"}
# Some licences come in English, word for word from the Authority's own lists.
ENGLISH_KINDS = {
    "apartment": "شقة", "small apartment (studio)": "استوديو", "villa": "فيلا", "land": "أرض", "floor": "دور",
    "building": "عمارة", "room": "غرفة", "warehouses": "مستودع", "office": "مكتب", "resthouse": "استراحة",
    "exhibition": "معرض",
}
ENGLISH_FACADES = {
    "northern": "شمالية", "southern": "جنوبية", "eastern": "شرقية", "western": "غربية",
    "northeast": "شمالية شرقية", "north west": "شمالية غربية", "south west": "جنوبية غربية",
    "three streets": "ثلاثة شوارع",
}
# An age in years, as the other sources' listings carry it ("5 سنة"), which matching reads.
AGE_YEARS = {
    "سنه": 1, "سنتين": 2, "ثلاث سنوات": 3, "اربع سنوات": 4, "خمس سنوات": 5, "ست سنوات": 6, "سبع سنوات": 7,
    "ثمان سنوات": 8, "تسع سنوات": 9, "عشر سنوات": 10, "اكثر من عشر سنوات": 11,
    "one year": 1, "two year": 2, "three year": 3, "four year": 4, "five year": 5, "six year": 6,
    "seven year": 7, "eight year": 8, "nine year": 9, "ten year": 10, "more than ten year": 11,
}
NEW_AGES = {"جديد", "new", "اقل من سنه", "less than year"}
MARKS = re.compile(r"[ً-ْـ]")
MAP_POINT = re.compile(r"maps\.google\.com/\?q=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)")
# A licence's "unit price" under this for a sale is a price per metre or a slip, not a price.
LOWEST_SALE_PRICE = 30_000
STREET_WIDTHS = (3, 200)
# A studio is licensed as one and posted among the flats: the same unit either way.
SMALL_FLATS = {"شقة", "استوديو"}
LARGEST_UNIT_AREA = {"شقة": 400, "استوديو": 150, "غرفة": 100}


def _licence_kind(value):
    """The licence's kind as the platform writes it, or None for one it has no word for."""
    said = MARKS.sub("", plain(value)).lower()
    if said in ENGLISH_KINDS:
        return ENGLISH_KINDS[said]
    if "استوديو" in said:
        return "استوديو"
    if not said or re.search(r"[a-z]", said):
        return None
    first = said.split()[0]
    return KINDS.get(first) or MARKS.sub("", " ".join(str(value).split()))[:100]


def _licence_facade(value):
    parts = [part.strip() for part in plain(value).lower().split(" - ")]
    if not any(re.search(r"[a-z]", part) for part in parts):
        return " ".join(str(value).split())[:100]
    return " - ".join(ENGLISH_FACADES[part] for part in parts) if all(part in ENGLISH_FACADES for part in parts) else None


def _licence_age(value):
    said = plain(value).lower()
    if said in NEW_AGES:
        return "جديد"
    return f"{AGE_YEARS[said]} سنة" if said in AGE_YEARS else None


def _number(value, lowest, highest, whole=True):
    try:
        number = float(plain(value).replace(",", ""))
    except ValueError:
        return None
    if not lowest <= number <= highest:
        return None
    return int(number) if whole else round(number, 2)


def licence_details(text):
    """What the advert's licence says, from the paragraph a licensed post ends with:
    {"purpose", "kind", "price", "area", "rooms", "street_width", "facade", "age",
    "plan_number", "district", "location_url"}, each only when the licence states it in a way
    that can be kept. {} for a post with no such paragraph."""
    text = str(text or "")
    start = text.find(LICENCE_HEADING)
    if start < 0:
        return {}
    paragraph = text[start:]
    said = {}
    for line in paragraph.splitlines():
        label, colon, value = line.partition(":")
        name = LICENCE_LABELS.get(plain(label))
        value = " ".join(value.split())
        # The first statement stands: a later section repeats some labels about the deed.
        if colon and name and name not in said and plain(value).lower() not in NOTHING_SAID:
            said[name] = value
    readers = {
        "purpose": lambda value: LICENCE_PURPOSES.get(plain(value).lower()),
        "kind": _licence_kind,
        "price": lambda value: _number(value, *PRICE_RANGE),
        "area": lambda value: _number(value, 1, 10_000_000, whole=False),
        "rooms": lambda value: _number(value, 1, 500),
        "street_width": lambda value: _number(value, *STREET_WIDTHS),
        "facade": _licence_facade,
        "age": _licence_age,
        "plan_number": lambda value: value[:100],
        "district": lambda value: (value[3:] if value.startswith("حي ") else value)[:100],
    }
    details = {name: readers[name](value) for name, value in said.items()}
    point = MAP_POINT.search(paragraph)
    if point:
        details["location_url"] = map_link(point.group(1), point.group(2))
    return {name: value for name, value in details.items() if value}


def licence_fields(details, kind, purpose):
    """The Property fields the licence fills for a post offered as this kind and purpose.

    A flat is often advertised on the licence of the building it is in: when the licence names
    another kind than the post, its area and rooms are the building's and are left out. A sale
    "unit price" too low to be a price is one per metre, and is left out too."""
    fields = {name: details[name] for name in ("street_width", "facade", "age", "plan_number", "district", "location_url") if name in details}
    price = details.get("price")
    if price and (purpose != "للبيع" or price >= LOWEST_SALE_PRICE):
        fields["price_display"] = f"{price:,}"
    licensed_as = details.get("kind")
    if licensed_as in (None, kind) or {licensed_as, kind} <= SMALL_FLATS:
        fields.update({name: details[name] for name in ("area", "rooms") if name in details})
        # Some licences give a flat the area of the whole plot: larger than any such unit.
        largest = LARGEST_UNIT_AREA.get(kind)
        if largest and fields.get("area", 0) > largest:
            del fields["area"]
    return fields


def listing_fields(post):
    """What a Property row stores for a post, or None when neither its tags nor its licence
    say what it is. The post's own words come first for what it offers and at what price; the
    licence fills what they leave out, and its area and rooms stand over a guess from the title."""
    title = str(post.get("title") or "").strip()
    body = str(post.get("bodyTEXT") or "").replace(HIDDEN_NUMBER_NOTE, "").strip()
    licence = licence_details(body)
    kind = kind_and_purpose(post.get("tags"))
    if kind is None and licence.get("kind") and licence.get("purpose"):
        kind = (licence["kind"], licence["purpose"])
    if kind is None:
        return None
    stated = licence_fields(licence, *kind)
    price = price_in(title)
    district = " ".join(str(post.get("geoNeighborhood") or "").split())
    fields = {
        "title": "",  # Property.save() builds it from type, purpose and district.
        "property_type": kind[0],
        "purpose": kind[1],
        "city": str(post.get("city") or "").strip(),
        "district": (district[3:] if district.startswith("حي ") else district) or stated.get("district", ""),
        "price_display": f"{price:,}" if price else stated.get("price_display", "0"),
        "area": stated.get("area") or number_in(AREA, title),
        "rooms": stated.get("rooms") or number_in(ROOMS, f"{title} {body}"),
        "description": f"{title}\n{body}".strip(),
        "link": SITE + str(post.get("URL") or "").lstrip("/"),
        "is_active": True,
        "source_ended_at": None,
        # Only what the licence states: a post without one leaves these as they are stored.
        **{name: stated[name] for name in ("street_width", "facade", "age", "plan_number", "location_url") if name in stated},
    }
    author = str(post.get("authorUsername") or "").strip()
    if author:
        fields["advertiser_name"] = author[:255]
    listed = source_datetime(post.get("postDate"))
    if listed:
        fields["listed_at"] = listed
    return fields
