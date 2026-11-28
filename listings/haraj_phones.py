"""Asking Haraj for the number behind a post, the way its contact button does.

Haraj shows a post's number only to a signed-in account that presses "تواصل" in a browser, so
the press happens in the platform's own Haraj window (see haraj_web). Haraj records each press
on that account, so every one is kept here and counted against a daily limit: an employee's
press on one post always goes through, and the hourly pass, which reads the numbers of the
customers behind Haraj requests, stops when the limit is reached. A post that turned out to be
gone from Haraj is kept here too, so the hourly pass doesn't open it again every hour.
"""
import logging
from datetime import timedelta
from logging.handlers import RotatingFileHandler

from django.conf import settings
from django.utils import timezone

from listings.customers import claim_phone, unreachable_q
from listings.haraj import EXTERNAL_ID_PREFIX
from listings.haraj_web import POST_GONE, SIGN_IN_FIRST, ContactFailed, contact_number
from listings.models import HarajContactPress, Property, PropertyRequest
from listings.phones import NEWEST_FIRST, normalize_phone

# What each press came to, by post id and with no number in it, to see why some give none.
log = logging.getLogger("haraj_phones")
# Not while the tests run: their made-up posts don't belong in the file.
if not log.handlers and not settings.TESTING:
    # A megabyte is years of presses; the file before it is kept beside it as ".1".
    _handler = RotatingFileHandler(settings.BASE_DIR / "haraj-phones.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(_handler)
    log.setLevel(logging.INFO)
    log.propagate = False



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
        # A post gone from Haraj is recorded like a press that gave nothing: asking again
        # would only open the same empty page.
        if error.pressed or error.unavailable:
            _record(external_id, found=False)
        log.info("%s: no number (%s) %s", external_id, "pressed" if error.pressed else "not pressed", error)
        return None, str(error)
    phone = normalize_phone(shown)
    _record(external_id, found=bool(phone))
    log.info("%s: %s", external_id, "number read" if phone else "answer was not a usable number")
    return (phone, "") if phone else (None, "أعاد حراج رقمًا غير صالح لهذا المنشور")


def _record(external_id, found):
    HarajContactPress.objects.update_or_create(
        external_id=external_id, defaults={"asked_at": timezone.now(), "found": found},
    )


def post_is_gone(problem) -> bool:
    return problem == POST_GONE


def forget_gone(external_ids):
    """Takes back what was recorded for posts a run found "gone" one after another: that is
    the window or Haraj's page failing, not the posts, and they are asked again. Nothing was
    pressed on them, so nothing is taken off the day's count that Haraj itself recorded."""
    HarajContactPress.objects.filter(external_id__in=list(external_ids), found=False).delete()


def waiting_posts(limit):
    """Up to `limit` open Haraj requests worth a press: the customer can't be reached on any
    number (their own, or another account's that is the same person) and the post was never
    pressed. The newest request first, so the day's own requests are covered before what is
    left of the limit goes to older ones; one per customer, since the number is the
    customer's. Listings are left to the button on their page. Each is ("request", row)."""
    pressed = HarajContactPress.objects.values("external_id")
    requests = (
        PropertyRequest.objects.filter(external_id__startswith=EXTERNAL_ID_PREFIX, is_active=True, hidden_by_staff=False)
        .filter(unreachable_q("customer__"))
        .exclude(external_id__in=pressed)
    )
    # A few to spare, for the ones that turn out to share a customer.
    newest = list(requests.order_by(*NEWEST_FIRST).values_list("id", flat=True)[: limit * 4])
    rows = PropertyRequest.objects.select_related("customer").in_bulk(newest)
    chosen, customers = [], set()
    for request_id in newest:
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
