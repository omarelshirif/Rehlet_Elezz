import re
from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Exists, F, Max, OuterRef, Q
from django.utils import timezone

BIDI_AND_DIACRITICS = re.compile("[‎‏ً-ْ]")
LETTER_VARIANTS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي"})

PURPOSE_GROUPS = {
    "للبيع": "sale", "بيع": "sale", "شراء": "sale", "للشراء": "sale",
    "للايجار": "rent", "ايجار": "rent",
}

# (whole words, broad label). The labels are the form choices on PropertyRequest,
# which should match any property in their category. All text here is normalized.
TYPE_CATEGORIES = [
    (("ارض", "اراضي"), "اراضي"),
    (("فيلا", "فله", "فلل", "قصر", "قصور"), "فلل وقصور"),
    (("شقه", "شقق", "غرفه", "غرف", "ستوديو", "استوديو", "بنتهاوس", "دوبلكس"), "شقق وغرف"),
    (("دور", "ادوار"), "دور"),
    (("عماره", "عمائر", "برج", "ابراج"), "عمائر وابراج"),
    (("محل", "محلات", "معرض", "معارض"), "محلات ومعارض"),
    (("شاليه", "شاليهات", "استراحه", "استراحات"), "شاليهات واستراحات"),
    (("مزرعه", "مزارع", "حوش", "احواش"), "مزارع واحواش"),
    (("مكتب", "مكاتب", "تجاريه", "خدميه"), "تجاريه وخدميه"),
    (("مستودع", "مستودعات", "مصنع", "مصانع", "ورشه", "صناعيه", "لوجستيه"), "صناعيه ولوجستيه"),
]
BROAD_LABELS = {label for _, label in TYPE_CATEGORIES}

# Editing any of these changes what a row matches or how well.
MATCH_FIELDS = {
    "city", "purpose", "district", "property_type",
    "price_display", "area", "min_price", "max_price", "rent_period", "is_active",
    "min_rooms", "min_bathrooms", "min_livings", "prefers_new",
    "rooms", "bathrooms", "livings", "age", "listed_at",
}
BASE_ROW_FIELDS = ("id", "city", "purpose", "district", "property_type")
PROPERTY_ROW_FIELDS = BASE_ROW_FIELDS + (
    "price_display", "area", "rent_period", "rooms", "bathrooms", "livings", "age", "listed_at", "created_at",
)
REQUEST_ROW_FIELDS = BASE_ROW_FIELDS + (
    "min_price", "max_price", "area", "min_rooms", "min_bathrooms", "min_livings", "prefers_new",
)

# A listing can be saved before its district is known (Aqar fills it in a second
# step), so give it this long before treating the missing district as final.
INCOMPLETE_GRACE = timedelta(hours=1)

# The score is how much of what this customer asked for the listing gives: the parts the request
# names share the whole 100 by these weights, and a part it doesn't name isn't counted at all,
# so each request is weighed by what it says. City, purpose, type and district are conditions.
WEIGHTS = {"price": 35, "area": 20, "rooms": 15, "age": 10, "bathrooms": 5, "livings": 5}
# How new the listing is isn't something the customer asked for: it moves the score by this
# share at most, enough to order listings that fit equally.
RECENCY_SHARE = 0.10
# How far outside the wanted range a value can be before its points reach zero. DealApp sends
# one area figure and customers mean it loosely, so area takes half again.
OVER_BUDGET_LIMIT = 0.15
UNDER_BUDGET_LIMIT = 0.50
AREA_LIMIT = 0.50
# (up to this many days listed, fit): steps, so a stored score only goes stale when one is crossed.
RECENCY_STEPS = ((14, 1.0), (30, 0.8), (60, 0.5), (120, 0.25))
# (up to this many years old, fit) for a customer who prefers a new property.
NEW_PROPERTY_STEPS = ((1, 1.0), (3, 0.7), (5, 0.4), (10, 0.2))
# A purchase budget below this is a price per square metre: nothing in Riyadh sells for less.
PER_METRE_CEILING = 20000
# A rent budget below this is a slip or a figure in thousands; it can't be compared.
LOWEST_RENT_BUDGET = 500
# Rents are compared per year. Requests never say what period their budget covers,
# and listings can't be trusted to, so below this a rent figure is taken as monthly:
# rents listed per year in Riyadh are far above it, those per month are below it.
MONTHLY_RENT_CEILING = 10000

# Below this a listing gives too little of what was asked for to show. A listing further over
# budget than OVER_BUDGET_LIMIT is always below it, and a request that names nothing to
# compare keeps every listing at or above it.
MIN_VISIBLE_SCORE = 60
# The most a match can score when nothing the customer asked for could be compared: the
# request names no budget, area or rooms, or the listing gives none of what it names. Such a
# match is shown, newest first, but under the ones that were measured and fit: scored 100,
# every new listing in the district topped the list for the requests that say least.
UNCOMPARED_CEILING = 75
# The most a listing with no price can score for a customer who named a budget: the rest
# may fit, but the part the customer weighs most is unknown.
UNPRICED_CEILING = 85


# How a land listing's type starts, however the source spells it ("أرض سكنية", "اراضي").
LAND_TYPE_STARTS = ("أرض", "ارض", "أراضي", "اراضي")


def has_video(prefix=""):
    """Whether a listing has a video. A condition for a filter, or a value to annotate."""
    from .models import PropertyVideo

    return Exists(PropertyVideo.objects.filter(property=OuterRef(f"{prefix}pk")))


def worth_showing_q(prefix=""):
    """A listing with photos or a video, or land: land shows without them, as most of it is listed that way.
    Photos hidden as adverts don't count, except on our own listings: those are the staff's to look after."""
    shown = (
        Q(**{f"{prefix}image_count__gt": F(f"{prefix}advert_image_count")})
        | Q(**{f"{prefix}image_count__gt": 0, f"{prefix}is_agency_property": True})
        | Q(has_video(prefix))
    )
    for start in LAND_TYPE_STARTS:
        shown |= Q(**{f"{prefix}property_type__startswith": start})
    return shown


def visible_match_q(prefix=""):
    """Matches worth an employee's time. Weak ones, ones whose listing ended and ones
    whose listing has neither photos to show nor a video are hidden, never deleted,
    and any match someone already worked on stays visible. Land shows without them:
    there is little to photograph, and most land is listed that way."""
    return (
        Q(
            worth_showing_q(f"{prefix}property__"),
            **{
                f"{prefix}match_score__gte": MIN_VISIBLE_SCORE,
                f"{prefix}property__is_active": True,
                f"{prefix}request__is_active": True,
                # The same advert from another source is already in the list once.
                f"{prefix}property__duplicate_of__isnull": True,
            },
        )
        | Q(**{f"{prefix}is_handled": True})
        | Q(**{f"{prefix}is_sent_to_customer": True})
    )


def canonical_property_type(value):
    # Local import: models imports nothing from here, but this module loads first in signals.
    from .models import canonical_property_type as canonical

    return norm_text(canonical(value))


def norm_text(value):
    if not value:
        return ""
    text = BIDI_AND_DIACRITICS.sub("", str(value)).translate(LETTER_VARIANTS)
    return " ".join(text.split())


def purpose_group(value):
    return PURPOSE_GROUPS.get(norm_text(value))


def type_category(normalized_type):
    if normalized_type in BROAD_LABELS:
        return normalized_type
    words = set(normalized_type.split())
    for keywords, label in TYPE_CATEGORIES:
        if words.intersection(keywords):
            return label
    return None


def types_match(first, second):
    a, b = norm_text(first), norm_text(second)
    if not a or not b:
        return False
    # Compare whole words: "ارض" is also the end of "معارض".
    a, b = canonical_property_type(a), canonical_property_type(b)
    words_a, words_b = set(a.split()), set(b.split())
    if words_a <= words_b or words_b <= words_a:
        return True
    if a in BROAD_LABELS or b in BROAD_LABELS:
        return type_category(a) is not None and type_category(a) == type_category(b)
    return False


def district_key(value):
    text = norm_text(value)
    if text.startswith("حي "):
        text = text[3:].strip()
    return text


def request_district_keys(value):
    # Sources join requested districts with " - ", so hyphens only separate names here.
    parts = re.split(r"[-،,]", value or "")
    return {key for key in (district_key(part) for part in parts) if key}


def _numbers_in(value):
    """Numbers in free text like "1,500,000" or "100 - 200 م²", in any digit script."""
    # isdecimal, not isdigit: "م²" has a superscript that isdigit accepts and int() can't read.
    text = "".join(str(int(c)) if c.isdecimal() else c for c in str(value or ""))
    return [float(n) for n in re.findall(r"[0-9]+(?:\.[0-9]+)?", text.replace(",", ""))]


def _yearly_rent(amount):
    return amount * 12 if amount < MONTHLY_RENT_CEILING else amount


def _is_rent(row):
    return purpose_group(row["purpose"]) == "rent"


def _listed_price(row):
    numbers = _numbers_in(row["price_display"])
    # Sources store an unpriced listing as "0".
    return numbers[0] if numbers and numbers[0] > 0 else None


def _rent_period(row):
    """How often a listing's rent is paid, or None if it isn't a priced rental."""
    price = _listed_price(row)
    if price is None or not _is_rent(row):
        return None
    if row["rent_period"] in ("daily", "monthly"):
        return row["rent_period"]
    # "annual" can't be taken at its word: it's Aqar's default, set on nearly every
    # listing including land for sale, so the amount decides here too.
    return "monthly" if price < MONTHLY_RENT_CEILING else "annual"


def rent_period_of(property_obj):
    return _rent_period(_row(property_obj, PROPERTY_ROW_FIELDS)) or ""


def _property_price(row):
    """The price to compare against a budget: rents per year, other prices as listed."""
    price = _listed_price(row)
    period = _rent_period(row)
    if period == "daily":
        return None  # A nightly rate can't be compared with a monthly or yearly budget.
    return price * 12 if period == "monthly" else price


def _budget_range(row):
    low, high = row["min_price"], row["max_price"]
    low = float(low) if low else None
    high = float(high) if high else None
    if _is_rent(row):
        low = _yearly_rent(low) if low else None
        high = _yearly_rent(high) if high else None
    # One figure is a ceiling: a cheaper property is no worse for this customer.
    return (None, high) if low == high else (low, high)


def _area_range(row):
    numbers = [n for n in _numbers_in(row["area"]) if n > 0]
    if not numbers:
        return (None, None)
    return (numbers[0], numbers[0]) if len(numbers) == 1 else (min(numbers[:2]), max(numbers[:2]))


def _gap(value, low, high):
    """Signed distance outside [low, high] as a fraction: + above it, - below it, 0 inside."""
    if value is None or (low is None and high is None):
        return None
    if high is not None and value > high:
        return (value - high) / high
    if low is not None and value < low:
        return (value - low) / low
    return 0.0


def _fit(gap, over_limit, under_limit):
    """1 inside the wanted range, falling to 0 at the limit; None when it can't be compared."""
    if gap is None:
        return None
    limit = over_limit if gap > 0 else under_limit
    return max(0.0, 1 - abs(gap) / limit)


def _price_gap(request_row, property_row):
    low, high = request_row["min_price"], request_row["max_price"]
    budget = float(high or low or 0)
    if budget and _is_rent(request_row):
        if budget < LOWEST_RENT_BUDGET:
            return None
    elif budget and budget < PER_METRE_CEILING:
        price, area = _listed_price(property_row), property_row["area"]
        per_metre = price / float(area) if price and area else None
        return _gap(per_metre, float(low) if low and low != high else None, float(high) if high else None)
    return _gap(_property_price(property_row), *_budget_range(request_row))


def _gaps(request_row, property_row):
    area_value = property_row["area"]
    area_gap = _gap(float(area_value) if area_value else None, *_area_range(request_row))
    return _price_gap(request_row, property_row), area_gap


def _step_fit(value, steps):
    return next((fit for limit, fit in steps if value <= limit), 0.0)


def _count_fit(wanted, has):
    """Rooms, bathrooms or living rooms against the least the customer wants: one short is
    half, two short is nothing, and each one beyond a spare costs a little."""
    if not wanted or not has:
        return None
    if has < wanted:
        return 0.5 if wanted - has == 1 else 0.0
    return max(0.4, 1 - 0.2 * max(0, has - wanted - 1))


def _recency_fit(property_row, now):
    listed = property_row.get("listed_at") or property_row.get("created_at")
    return _step_fit((now - listed).days, RECENCY_STEPS) if listed else 0.0


def _age_fit(request_row, property_row):
    text = norm_text(property_row.get("age"))
    if not request_row.get("prefers_new") or not text:
        return None
    numbers = _numbers_in(text)
    years = numbers[0] if numbers else (0 if "جديد" in text else None)
    return None if years is None else _step_fit(years, NEW_PROPERTY_STEPS)


def match_fits(request_row, property_row):
    """How well each part the customer asked for fits, 0 to 1, or None where one side doesn't say."""
    price_gap, area_gap = _gaps(request_row, property_row)
    return {
        "price": _fit(price_gap, OVER_BUDGET_LIMIT, UNDER_BUDGET_LIMIT),
        "area": _fit(area_gap, AREA_LIMIT, AREA_LIMIT),
        "rooms": _count_fit(request_row.get("min_rooms"), property_row.get("rooms")),
        "bathrooms": _count_fit(request_row.get("min_bathrooms"), property_row.get("bathrooms")),
        "livings": _count_fit(request_row.get("min_livings"), property_row.get("livings")),
        "age": _age_fit(request_row, property_row),
    }


def score_match(request_row, property_row, now=None):
    known = {part: fit for part, fit in match_fits(request_row, property_row).items() if fit is not None}
    recency = _recency_fit(property_row, now or timezone.now())
    if not known:
        # Nothing to compare: newness orders the listings, and hides none.
        score = MIN_VISIBLE_SCORE + (UNCOMPARED_CEILING - MIN_VISIBLE_SCORE) * recency
    else:
        wishes = 100 * sum(WEIGHTS[part] * fit for part, fit in known.items()) / sum(WEIGHTS[part] for part in known)
        score = (1 - RECENCY_SHARE) * wishes + RECENCY_SHARE * 100 * recency
        # An old listing that fits what the customer asked for drops down the list, not off it.
        if wishes >= MIN_VISIBLE_SCORE:
            score = max(score, MIN_VISIBLE_SCORE)
        if "price" not in known and (request_row["min_price"] or request_row["max_price"]):
            if _listed_price(property_row) is None:
                score = min(score, UNPRICED_CEILING)
    price_gap, _ = _gaps(request_row, property_row)
    if price_gap is not None and price_gap > OVER_BUDGET_LIMIT:
        score = min(score, MIN_VISIBLE_SCORE - 1)
    return round(score)


def describe_match(request_obj, property_obj):
    """Why a match got its score, as (price note, area note) for employees."""
    price_gap, area_gap = _gaps(_row(request_obj, REQUEST_ROW_FIELDS), _row(property_obj, PROPERTY_ROW_FIELDS))

    def note(gap, inside, above, below, unknown):
        if gap is None:
            return unknown
        percent = round(abs(gap) * 100)
        if percent == 0:
            return inside
        return f"{above if gap > 0 else below} {percent}%"

    return (
        note(price_gap, "ضمن الميزانية", "أعلى من الميزانية", "أقل من الميزانية", "السعر غير محدد"),
        note(area_gap, "المساحة مناسبة", "المساحة أكبر", "المساحة أصغر", "المساحة غير محددة"),
    )


def _row(obj, fields):
    return {field: getattr(obj, field) for field in fields}


def _property_key(row):
    city, group, district = norm_text(row["city"]), purpose_group(row["purpose"]), district_key(row["district"])
    if city and group and district and row["property_type"]:
        return (city, group, district)
    return None


def _request_keys(row):
    city, group = norm_text(row["city"]), purpose_group(row["purpose"])
    if not (city and group and row["property_type"]):
        return []
    return [(city, group, district) for district in request_district_keys(row["district"])]


def _save_scores(scores):
    """Save {(request_id, property_id): score}. Rows that exist only get a new score,
    so an employee's handled/sent marks survive. Returns how many matches are new."""
    from .models import PropertyMatch

    if not scores:
        return 0
    before = PropertyMatch.objects.count()
    PropertyMatch.objects.bulk_create(
        [
            PropertyMatch(request_id=req, property_id=prop, match_score=score)
            for (req, prop), score in scores.items()
        ],
        update_conflicts=True,
        unique_fields=["request", "property"],
        update_fields=["match_score"],
        batch_size=500,
    )
    refresh_latest_match({req for req, _ in scores})
    return PropertyMatch.objects.count() - before


# Each match list reads its own stored summary: public ads, owners' listings, brokers' listings.
MATCH_SUMMARY_KINDS = (("", "ad"), ("owner_", "owner"), ("broker_", "broker"))


def summary_fields(prefix):
    """(newest match, best uncontacted score, how many) on PropertyRequest for one match list."""
    if not prefix:
        return "latest_match_at", "best_match_score", "visible_matches"
    return f"{prefix}latest_match_at", f"{prefix}best_match_score", f"{prefix}matches"


def refresh_latest_match(request_ids):
    """Bring the stored values the match list sorts by up to date on PropertyRequest."""
    from .models import PropertyMatch, PropertyRequest

    aggregates = {}
    for prefix, kind in MATCH_SUMMARY_KINDS:
        only = Q(property__listing_kind=kind)
        aggregates.update({
            f"{prefix}latest": Max("created_at", filter=only),
            f"{prefix}best": Max("match_score", filter=only & Q(is_handled=False)),
            f"{prefix}count": Count("id", filter=only),
        })
    fields = [field for prefix, _ in MATCH_SUMMARY_KINDS for field in summary_fields(prefix)]

    for chunk in _chunks(sorted(request_ids)):
        summary = {
            row["request_id"]: row
            for row in PropertyMatch.objects.filter(visible_match_q(), request_id__in=chunk)
            .order_by()
            .values("request_id")
            .annotate(**aggregates)
        }
        rows = list(PropertyRequest.objects.filter(id__in=chunk).only("id", *fields))
        for row in rows:
            found = summary.get(row.id, {})
            for prefix, _ in MATCH_SUMMARY_KINDS:
                latest, best, count = summary_fields(prefix)
                setattr(row, latest, found.get(f"{prefix}latest"))
                setattr(row, best, found.get(f"{prefix}best") or 0)
                setattr(row, count, found.get(f"{prefix}count", 0))
        PropertyRequest.objects.bulk_update(rows, fields, batch_size=200)


def refresh_requests_matched_to(property_ids):
    """Bring up to date what the requests matched to these listings show."""
    from .models import PropertyMatch

    request_ids = set()
    for chunk in _chunks(sorted(property_ids)):
        request_ids.update(PropertyMatch.objects.filter(property_id__in=chunk).values_list("request_id", flat=True))
    if request_ids:
        refresh_latest_match(request_ids)


def recount_advert_photos(property_ids):
    """Photos found to be adverts are hidden, and a listing left with none to show is hidden with
    them. Sets each listing's count of them from its photos as they are now, and brings up to
    date what the requests matched to a listing whose count changed show."""
    from .models import Property, PropertyImage

    changed = []
    for chunk in _chunks(sorted(set(property_ids))):
        adverts = dict(
            PropertyImage.objects.filter(property_id__in=chunk, clean_status=PropertyImage.ADVERT)
            .order_by().values_list("property_id").annotate(n=Count("id"))
        )
        for pk, recorded in Property.objects.filter(pk__in=chunk).values_list("pk", "advert_image_count"):
            if adverts.get(pk, 0) != recorded:
                Property.objects.filter(pk=pk).update(advert_image_count=adverts.get(pk, 0))
                changed.append(pk)
    refresh_requests_matched_to(changed)


def find_matches_for_property(property_obj):
    from .models import PropertyMatch, PropertyRequest

    row = _row(property_obj, PROPERTY_ROW_FIELDS)
    key = _property_key(row)
    if key is None or not property_obj.is_active:
        return []

    _save_scores({
        (req["id"], property_obj.pk): score_match(req, row)
        for req in PropertyRequest.objects.filter(is_active=True).values(*REQUEST_ROW_FIELDS)
        if key in _request_keys(req) and types_match(req["property_type"], row["property_type"])
    })
    return list(PropertyMatch.objects.filter(property=property_obj))


def find_matches_for_request(request_obj):
    from .models import Property, PropertyMatch

    row = _row(request_obj, REQUEST_ROW_FIELDS)
    keys = set(_request_keys(row))
    if not keys or not request_obj.is_active:
        return []

    _save_scores({
        (request_obj.pk, prop["id"]): score_match(row, prop)
        for prop in Property.objects.filter(is_active=True).values(*PROPERTY_ROW_FIELDS)
        if _property_key(prop) in keys and types_match(row["property_type"], prop["property_type"])
    })
    return list(PropertyMatch.objects.filter(request=request_obj))


def _chunks(ids, size=500):
    for start in range(0, len(ids), size):
        yield ids[start:start + size]


def run_pending_matches(batch_size=5000):
    """Match properties and requests that haven't been checked yet, up to batch_size of each.

    Returns (rows_checked, new_matches). Everything in the batch shares one in-memory
    index built once, so the cost doesn't grow as properties x requests. Rows added
    after the batch is chosen wait for the next call, when the index will include them.
    """
    from .models import Property, PropertyRequest

    now = timezone.now()
    requeue_aged_listings(now)
    prop_ids = list(
        Property.objects.filter(matched_at__isnull=True)
        .exclude(Q(district="") | Q(district__isnull=True), created_at__gt=now - INCOMPLETE_GRACE)
        .values_list("id", flat=True)[:batch_size]
    )
    req_ids = list(
        PropertyRequest.objects.filter(matched_at__isnull=True).values_list("id", flat=True)[:batch_size]
    )
    if not prop_ids and not req_ids:
        return (0, 0)

    # Stamp before reading: an edit that queues a row again after this point
    # must stay queued instead of being overwritten when the pass finishes.
    _stamp(Property, prop_ids, now)
    _stamp(PropertyRequest, req_ids, now)
    try:
        return (len(prop_ids) + len(req_ids), _match_rows(prop_ids, req_ids))
    except Exception:
        _stamp(Property, prop_ids, None)
        _stamp(PropertyRequest, req_ids, None)
        raise


def requeue_aged_listings(now):
    """A listing's newness is part of its matches' scores, so one that has passed a newness
    step since it was last scored goes back in the queue."""
    from django.db.models import F
    from django.db.models.functions import Coalesce

    from .models import Property

    for days, _ in RECENCY_STEPS:
        crossed = timedelta(days=days + 1)
        Property.objects.annotate(listed=Coalesce("listed_at", "created_at")).filter(
            is_active=True, listed__lte=now - crossed, matched_at__lt=F("listed") + crossed,
        ).update(matched_at=None)


def _stamp(model, ids, value):
    for chunk in _chunks(ids):
        model.objects.filter(id__in=chunk).update(matched_at=value)


def _rows(model, ids, fields):
    rows = []
    for chunk in _chunks(ids):
        rows += model.objects.filter(id__in=chunk, is_active=True).values(*fields)
    return rows


def _retire_stale(own, other, ids, scores):
    """Takes away the matches these rows had before an edit and no longer have: a request changed
    from a flat to a building must stop listing flats. A match an employee sent or handled stays
    on file, scored 0 so it's out of the way. An ended row on the other side isn't scored any
    more, so its match stays only while the two are still the same kind in the same place.
    Returns the requests that lost a match."""
    from .models import PropertyMatch

    sides = [f"{side}__{field}" for side in ("request", "property") for field in BASE_ROW_FIELDS[1:]]
    lost = set()
    for chunk in _chunks(ids):
        gone, kept = [], []
        rows = PropertyMatch.objects.filter(**{f"{own}__in": chunk}).values(
            "id", "request_id", "property_id", "is_sent_to_customer", "is_handled", "match_score",
            f"{other}__is_active", *sides,
        )
        for row in rows:
            match_id, request_id, property_id = row["id"], row["request_id"], row["property_id"]
            sent, handled, score = row["is_sent_to_customer"], row["is_handled"], row["match_score"]
            if (request_id, property_id) in scores:
                continue
            if not row[f"{other}__is_active"]:
                wanted = {field: row[f"request__{field}"] for field in BASE_ROW_FIELDS[1:]}
                offered = {field: row[f"property__{field}"] for field in BASE_ROW_FIELDS[1:]}
                if _property_key(offered) in _request_keys(wanted) and types_match(
                    wanted["property_type"], offered["property_type"],
                ):
                    continue
            if sent or handled:
                if score:
                    kept.append(match_id)
            else:
                gone.append(match_id)
            lost.add(request_id)
        for part in _chunks(gone):
            # Without the per-row signal: the caller refreshes every request that lost one.
            queryset = PropertyMatch.objects.filter(id__in=part)
            queryset._raw_delete(queryset.db)
        for part in _chunks(kept):
            PropertyMatch.objects.filter(id__in=part).update(match_score=0)
    return lost


def _match_rows(prop_ids, req_ids):
    from .models import Property, PropertyMatch, PropertyRequest

    pending_props = _rows(Property, prop_ids, PROPERTY_ROW_FIELDS)
    pending_reqs = _rows(PropertyRequest, req_ids, REQUEST_ROW_FIELDS)
    scores = {}

    if pending_props:
        requests_by_key = defaultdict(list)
        for req in PropertyRequest.objects.filter(is_active=True).values(*REQUEST_ROW_FIELDS):
            for key in _request_keys(req):
                requests_by_key[key].append(req)
        for prop in pending_props:
            for req in requests_by_key.get(_property_key(prop), ()):
                if types_match(req["property_type"], prop["property_type"]):
                    scores[(req["id"], prop["id"])] = score_match(req, prop)

    if pending_reqs:
        properties_by_key = defaultdict(list)
        for prop in Property.objects.filter(is_active=True).values(*PROPERTY_ROW_FIELDS):
            key = _property_key(prop)
            if key:
                properties_by_key[key].append(prop)
        for req in pending_reqs:
            for key in _request_keys(req):
                for prop in properties_by_key.get(key, ()):
                    if types_match(req["property_type"], prop["property_type"]):
                        scores[(req["id"], prop["id"])] = score_match(req, prop)

    created = _save_scores(scores)

    # A row that ended or changed score can lose visible matches without any new pair.
    affected = set(req_ids)
    affected |= _retire_stale("request_id", "property", [req["id"] for req in pending_reqs], scores)
    affected |= _retire_stale("property_id", "request", [prop["id"] for prop in pending_props], scores)
    for chunk in _chunks(prop_ids):
        affected.update(PropertyMatch.objects.filter(property_id__in=chunk).values_list("request_id", flat=True))
    refresh_latest_match(affected)
    return created
