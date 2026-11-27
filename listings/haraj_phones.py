"""Asking Haraj for the number behind a post, the way its contact button does.

Haraj shows a post's number only to a signed-in account that presses "تواصل" in a browser, so
the press happens in the platform's own Haraj window (see haraj_web). Haraj records each press
on that account, so every one is kept here and counted against a daily limit: an employee's
press on one post always goes through, and the hourly pass, which reads the numbers of the
customers behind Haraj requests, stops when the limit is reached.
"""
import logging
import sys
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from listings.customers import claim_phone
from listings.haraj import EXTERNAL_ID_PREFIX
from listings.haraj_web import SIGN_IN_FIRST, ContactFailed, contact_number
from listings.matcher import visible_match_q
from listings.models import HarajContactPress, Property, PropertyMatch, PropertyRequest
from listings.phones import normalize_phone

# What each press came to, by post id and with no number in it, to see why some give none.
log = logging.getLogger("haraj_phones")
# Not while the tests run: their made-up posts don't belong in the file.
if not log.handlers and "test" not in sys.argv:
    _handler = logging.FileHandler(settings.BASE_DIR / "haraj-phones.log", encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(_handler)
    log.setLevel(logging.INFO)
    log.propagate = False

# The hourly pass looks at this many of the best matches for posts still without a number.
BEST_MATCHES_READ = 600


def is_haraj(external_id) -> bool:
    return str(external_id or "").startswith(EXTERNAL_ID_PREFIX)


def presses_today() -> int:
    return HarajContactPress.objects.filter(asked_at__gte=timezone.now() - timedelta(hours=24)).count()


def presses_left() -> int:
    return max(0, settings.HARAJ_PHONE_DAILY_LIMIT - presses_today())


def pull_post_phone(external_id):
    """(phone, "") when Haraj hands the number over, otherwise (None, why not)."""
    post_id = str(external_id or "").removeprefix(EXTERNAL_ID_PREFIX)
    if not is_haraj(external_id) or not post_id.isdigit():
        return None, "المنشور ليس من حراج"
    try:
        shown = contact_number(post_id)
    except ContactFailed as error:
        if error.pressed:
            _record(external_id, found=False)
        log.info("%s: no number (%s) %s", external_id, "pressed" if error.pressed else "not pressed", error)
        return None, str(error)
    phone = normalize_phone(shown)
    _record(external_id, found=bool(phone))
    log.info("%s: %s", external_id, "number read" if phone else "answer was not a usable number")
    return (phone, "") if phone else (None, "حراج رجّع رقمًا غير صالح لهذا المنشور")


def _record(external_id, found):
    HarajContactPress.objects.update_or_create(
        external_id=external_id, defaults={"asked_at": timezone.now(), "found": found},
    )


def waiting_posts(limit):
    """Up to `limit` open Haraj requests worth a press: the customer has no number and the post
    was never pressed. Requests with a match an employee can see come first, best match first,
    then the newest; one per customer, since the number is the customer's. Listings are left to
    the button on their page. Each is ("request", row)."""
    pressed = HarajContactPress.objects.values("external_id")
    requests = (
        PropertyRequest.objects.filter(external_id__startswith=EXTERNAL_ID_PREFIX, is_active=True, hidden_by_staff=False)
        .filter(Q(customer__phone__isnull=True) | Q(customer__phone=""))
        .exclude(external_id__in=pressed)
    )
    matched = PropertyMatch.objects.filter(visible_match_q(), is_handled=False, request__in=requests).order_by(
        "-match_score", "-id"
    ).values_list("request_id", flat=True)[:BEST_MATCHES_READ]
    first = list(dict.fromkeys(matched))
    # A few to spare, for the ones that turn out to share a customer.
    rest = requests.exclude(id__in=first).order_by("-id").values_list("id", flat=True)[: limit * 4]
    rows = PropertyRequest.objects.select_related("customer").in_bulk([*first, *rest])
    chosen, customers = [], set()
    for request_id in (*first, *rest):
        row = rows.get(request_id)
        if row and row.customer_id not in customers and len(chosen) < limit:
            customers.add(row.customer_id)
            chosen.append(("request", row))
    return chosen


def save_number(kind, row, phone) -> bool:
    """Puts the number where the post's kind keeps it. False when it can't be kept."""
    if kind == "listing":
        Property.objects.filter(pk=row.pk).update(advertiser_phone=phone)
        return True
    return claim_phone(row.customer, phone, pulled=True) is not None


def window_needs_sign_in(problem) -> bool:
    return problem == SIGN_IN_FIRST
