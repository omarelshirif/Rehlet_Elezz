"""One property advertised on several sources is several listings here. An advert's licence
number is the same wherever it is posted, so listings that share one, and agree on what
they offer, are the same property: one of them stays, and the others point at it and are
left out of what visitors see, of the matches and of the district's asking averages."""
import re
from collections import defaultdict

from django.db.models import F

from .matcher import _chunks, purpose_group, refresh_requests_matched_to
from .models import Property

# The Authority's advert licences are ten digits; anything else in the field is not one.
LICENCE = re.compile(r"\d{10}")
# One licence can cover a building's several flats: listings further apart than this in
# area or price are different units, not one advert posted twice.
AREA_TOLERANCE = 0.05
PRICE_TOLERANCE = 0.10

SOURCE_NAMES = (
    (re.compile(r"[0-9]+"), "عقار"),
    (re.compile(r"[0-9a-f]{24}"), "ديل أب"),
    (re.compile(r"wasalt-.+"), "وصلت"),
    (re.compile(r"pf-.+"), "بروبرتي فايندر"),
    (re.compile(r"haraj-.+"), "حراج"),
    (re.compile(r"whatsapp-.+"), "واتساب"),
)


def source_name(external_id):
    """Where a listing came from, in the word the staff use for it."""
    if not external_id:
        return "مضاف يدويًا"
    return next((name for pattern, name in SOURCE_NAMES if pattern.fullmatch(external_id)), "مصدر آخر")


def licence_of(value):
    text = "".join(str(int(c)) if c.isdecimal() else c for c in str(value or "")).strip()
    return text if LICENCE.fullmatch(text) else None


def _close(first, second, tolerance):
    """Whether two figures are the same thing said twice. One that is missing doesn't disagree."""
    if not first or not second:
        return True
    return abs(float(first) - float(second)) <= tolerance * max(float(first), float(second))


def _same_property(row, kept):
    return (
        purpose_group(row["purpose"]) == purpose_group(kept["purpose"])
        and _close(row["area"], kept["area"], AREA_TOLERANCE)
        and _close(row["price_value"], kept["price_value"], PRICE_TOLERANCE)
    )


def _first_choice(row):
    """The listing that stays: ours before anyone's, one with photos to show before one
    without, a priced one before an unpriced one, then the one that has been here longest."""
    return (
        not row["is_agency_property"],
        row["image_count"] <= row["advert_image_count"],
        not row["price_value"],
        row["id"],
    )


def duplicates_of_each():
    """{listing id: the id of the listing it repeats} for every public ad still up that
    repeats another."""
    rows = (
        Property.objects.filter(is_active=True, listing_kind=Property.AD)
        .exclude(license_number__isnull=True).exclude(license_number="")
        .values("id", "license_number", "purpose", "area", "price_value", "is_agency_property",
                "image_count", "advert_image_count")
    )
    by_licence = defaultdict(list)
    for row in rows.iterator():
        licence = licence_of(row["license_number"])
        if licence:
            by_licence[licence].append(row)

    repeats = {}
    for group in by_licence.values():
        if len(group) < 2:
            continue
        kept = []
        for row in sorted(group, key=_first_choice):
            same = next((one for one in kept if _same_property(row, one)), None)
            if same is None:
                kept.append(row)
            else:
                repeats[row["id"]] = same["id"]
    return repeats


def mark_duplicates():
    """Bring every listing's `duplicate_of` up to date. Returns (repeats marked now, listings
    released because the one they repeated ended or changed)."""
    wanted = duplicates_of_each()
    current = dict(
        Property.objects.filter(duplicate_of__isnull=False).values_list("id", "duplicate_of_id")
    )
    released = [pk for pk in current if pk not in wanted]
    changed = {pk: head for pk, head in wanted.items() if current.get(pk) != head}

    for chunk in _chunks(released):
        Property.objects.filter(id__in=chunk).update(duplicate_of=None)
    by_head = defaultdict(list)
    for pk, head in changed.items():
        by_head[head].append(pk)
    for head, ids in by_head.items():
        # Never a listing that repeats itself, and never a chain: the one that stays repeats nothing.
        Property.objects.filter(id__in=ids).exclude(id=head).update(duplicate_of_id=head)
    Property.objects.filter(duplicate_of=F("id")).update(duplicate_of=None)

    # A hidden repeat takes its matches out of what its requests show, and a released one
    # brings them back.
    refresh_requests_matched_to([*released, *changed])
    return len(changed), len(released)
