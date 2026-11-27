"""Reading a Haraj real-estate post into what a Property row stores.

Haraj posts are free text: the kind of property and whether it is for sale or rent come from
the post's tags ("شقق للايجار"), and the price, area and rooms only from what the title says
plainly. A post whose tags don't name both is left out rather than saved under a guess.
"""
import re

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


def listing_fields(post):
    """What a Property row stores for a post, or None when its tags don't say what it is."""
    kind = kind_and_purpose(post.get("tags"))
    if kind is None:
        return None
    title = str(post.get("title") or "").strip()
    body = str(post.get("bodyTEXT") or "").replace(HIDDEN_NUMBER_NOTE, "").strip()
    price = price_in(title)
    district = " ".join(str(post.get("geoNeighborhood") or "").split())
    fields = {
        "title": "",  # Property.save() builds it from type, purpose and district.
        "property_type": kind[0],
        "purpose": kind[1],
        "city": str(post.get("city") or "").strip(),
        "district": district[3:] if district.startswith("حي ") else district,
        "price_display": f"{price:,}" if price else "0",
        "area": number_in(AREA, title),
        "rooms": number_in(ROOMS, f"{title} {body}"),
        "description": f"{title}\n{body}".strip(),
        "link": SITE + str(post.get("URL") or "").lstrip("/"),
        "is_active": True,
        "source_ended_at": None,
    }
    author = str(post.get("authorUsername") or "").strip()
    if author:
        fields["advertiser_name"] = author[:255]
    listed = source_datetime(post.get("postDate"))
    if listed:
        fields["listed_at"] = listed
    return fields
