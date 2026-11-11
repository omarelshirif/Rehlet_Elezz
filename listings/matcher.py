import re
from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Max, Q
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
}
BASE_ROW_FIELDS = ("id", "city", "purpose", "district", "property_type")
PROPERTY_ROW_FIELDS = BASE_ROW_FIELDS + ("price_display", "area", "rent_period")
REQUEST_ROW_FIELDS = BASE_ROW_FIELDS + ("min_price", "max_price", "area")

# A listing can be saved before its district is known (Aqar fills it in a second
# step), so give it this long before treating the missing district as final.
INCOMPLETE_GRACE = timedelta(hours=1)

# Score out of 100. Matching city, purpose, type and district earns the base;
# how well price and area fit earns the rest.
BASE_POINTS = 40
PRICE_POINTS = 40
AREA_POINTS = 20
# A value we can't compare is neither good nor bad.
UNKNOWN_FIT = 0.5
# How far outside the wanted range a value can be before its points reach zero.
OVER_BUDGET_LIMIT = 0.30
UNDER_BUDGET_LIMIT = 0.50
AREA_LIMIT = 0.30
# Rents are compared per year. Requests never say what period their budget covers,
# and listings can't be trusted to, so below this a rent figure is taken as monthly:
# rents listed per year in Riyadh are far above it, those per month are below it.
MONTHLY_RENT_CEILING = 10000

# Below this a match is far over budget with an area that doesn't make up for it.
# Requests with no budget score 60 or more, so they aren't hidden for lacking one.
MIN_VISIBLE_SCORE = 60


def visible_match_q(prefix=""):
    """Matches worth an employee's time. Weak ones and ones whose listing ended are
    hidden, never deleted, and any match someone already worked on stays visible."""
    return (
        Q(**{
            f"{prefix}match_score__gte": MIN_VISIBLE_SCORE,
            f"{prefix}property__is_active": True,
            f"{prefix}request__is_active": True,
        })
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
    if gap is None:
        return UNKNOWN_FIT
    limit = over_limit if gap > 0 else under_limit
    return max(0.0, 1 - abs(gap) / limit)


def _gaps(request_row, property_row):
    price_gap = _gap(_property_price(property_row), *_budget_range(request_row))
    area_value = property_row["area"]
    area_gap = _gap(float(area_value) if area_value else None, *_area_range(request_row))
    return price_gap, area_gap


def score_match(request_row, property_row):
    price_gap, area_gap = _gaps(request_row, property_row)
    return round(
        BASE_POINTS
        + PRICE_POINTS * _fit(price_gap, OVER_BUDGET_LIMIT, UNDER_BUDGET_LIMIT)
        + AREA_POINTS * _fit(area_gap, AREA_LIMIT, AREA_LIMIT)
    )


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


def refresh_latest_match(request_ids):
    """Bring the stored values the match list sorts by up to date on PropertyRequest."""
    from .models import PropertyMatch, PropertyRequest

    for chunk in _chunks(sorted(request_ids)):
        summary = {
            row["request_id"]: row
            for row in PropertyMatch.objects.filter(visible_match_q(), request_id__in=chunk)
            .order_by()
            .values("request_id")
            .annotate(latest=Max("created_at"), best=Max("match_score", filter=Q(is_handled=False)), count=Count("id"))
        }
        fields = ["latest_match_at", "best_match_score", "visible_matches"]
        rows = list(PropertyRequest.objects.filter(id__in=chunk).only("id", *fields))
        for row in rows:
            found = summary.get(row.id, {})
            row.latest_match_at = found.get("latest")
            row.best_match_score = found.get("best") or 0
            row.visible_matches = found.get("count", 0)
        PropertyRequest.objects.bulk_update(rows, fields, batch_size=200)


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


def _stamp(model, ids, value):
    for chunk in _chunks(ids):
        model.objects.filter(id__in=chunk).update(matched_at=value)


def _rows(model, ids, fields):
    rows = []
    for chunk in _chunks(ids):
        rows += model.objects.filter(id__in=chunk, is_active=True).values(*fields)
    return rows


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
    for chunk in _chunks(prop_ids):
        affected.update(PropertyMatch.objects.filter(property_id__in=chunk).values_list("request_id", flat=True))
    refresh_latest_match(affected)
    return created
