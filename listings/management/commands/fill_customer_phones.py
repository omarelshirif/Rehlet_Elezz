"""Pulls the number of every DealApp customer who has none yet: requests the sync could not
ask about when they arrived, and those synced before it started asking for numbers.

One active request per customer, newest first, at a gentle pace, and no more than the
daily limit allows (counted together with what the sync asks for). Each number is asked for
the way DealApp's call button does, which DealApp records as this account contacting the
request whether or not a number comes back: every ask it took counts against the limit. A
request that has no number to give is remembered and not asked about again. A rate limit
pauses the run, and repeated limits, repeated refusals or a refused token end it; running it
again carries on with whoever still has no number.
"""
import random
import time

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from listings.management.commands.check_listings import DEALAPP_REQUEST_URL
from listings.management.commands.fill_customer_identity import (
    DEALAPP_ID, MAX_RATE_LIMITS_IN_A_ROW, RATE_LIMIT_PAUSE,
)
from listings.management.commands.sync_requests import (
    DEALAPP_CONTACT_URL, PHONE_FAILURES_BEFORE_STOP, contact_method, get_random_headers,
)
from listings.customers import claim_phone, unreachable_q
from listings.models import Customer, PropertyRequest
from listings.phone_pulls import counts_as_ask, record_ask
from listings.phones import NEWEST_FIRST, is_under_review, normalize_phone, pulled_today, pulls_left
from listings.source_keys import DEALAPP, get_key
from listings.sync_runner import result_line

from .sync_ads import KEY_REFUSED, REFUSAL_NOTES, dealapp_refusal

PULLED, NO_METHOD, CLOSED, TAKEN, NO_NUMBER, FAILED = "pulled", "no_method", "closed", "taken", "no_number", "failed"
LABELS = {
    PULLED: "سُحب", NO_METHOD: "شات فقط", CLOSED: "طلب مغلق",
    TAKEN: "الرقم لعميل آخر", NO_NUMBER: "سُئل ولم يرجع رقم", FAILED: "لم يرجع",
}
# Read without asking: asking again would give the same answer, so the request is not read twice.
NOTHING_TO_GIVE = (NO_METHOD, CLOSED)
# Asks DealApp took, so each used one of the day's whatever came back, and is not repeated.
ASKED = (PULLED, TAKEN, NO_NUMBER)


class Stop(Exception):
    pass


def customers_to_fill(limit=None):
    """(customer id, request external id) for every customer nobody has a number for (their own,
    or another account's that is the same person), newest active request first. Requests
    already asked about that had no number to give are left out."""
    rows = (
        PropertyRequest.objects
        .filter(unreachable_q("customer__"), external_id__regex=DEALAPP_ID, is_active=True)
        .filter(phone_asked_at__isnull=True)
        .order_by(*NEWEST_FIRST)
        .values_list("customer_id", "external_id")
    )
    picked = {}
    for customer_id, external_id in rows:
        picked.setdefault(customer_id, external_id)
    pairs = list(picked.items())
    return pairs[:limit] if limit else pairs


class Command(BaseCommand):
    help = "يسحب أرقام عملاء ديل أب الذين لا رقم لهم بعد (الطلبات المسحوبة من قبل)"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=None)
        parser.add_argument("--delay", type=float, default=4.0, help="ثواني الانتظار بين كل عميل والذي يليه")
        parser.add_argument("--most", type=int, default=None, help="أقصى عدد أرقام تُسحب في هذه المرة")
        parser.add_argument("--read", type=int, default=None, help="أقصى عدد طلبات تُقرأ في هذه المرة")
        parser.add_argument("--reserve", type=int, default=0, help="أرقام تُترك من الحد اليومي للطلبات الجديدة")

    def handle(self, *args, limit=None, delay=4.0, most=None, read=None, reserve=0, **options):
        self.token = get_key(DEALAPP)
        if not self.token:
            raise CommandError("مفتاح ديل أب غير محفوظ، أضفه من صفحة المزامنة")
        if not settings.DEALAPP_PULL_PHONES:
            raise CommandError("سحب الأرقام موقوف (DEALAPP_PULL_PHONES في ملف .env).")
        waiting = customers_to_fill()
        budget = max(0, pulls_left(pulled_today().count()) - reserve)
        # How many numbers may still be asked for, and how many requests may be read to find
        # them: one that takes chat only costs a read and no number.
        allowed = min(budget, len(waiting), *(cap for cap in (limit, most) if cap))
        todo = waiting[:read] if read else waiting
        self.stdout.write(
            f"👥 عملاء بدون رقم: {len(waiting)} | المتاح الآن: {allowed} "
            f"(الحد {settings.DEALAPP_PHONE_DAILY_LIMIT} رقم كل 24 ساعة)"
        )
        self.rate_limits = 0
        counts, failures, done = {}, 0, 0
        try:
            with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                for customer_id, external_id in todo:
                    # Each of these was a contact DealApp recorded, whatever came back.
                    if sum(counts.get(outcome, 0) for outcome in ASKED) >= allowed:
                        break
                    outcome = self._pull(client, customer_id, external_id, delay)
                    done += 1
                    counts[outcome] = counts.get(outcome, 0) + 1
                    if outcome in NOTHING_TO_GIVE:
                        PropertyRequest.objects.filter(external_id=external_id).update(phone_asked_at=timezone.now())
                    elif outcome in (TAKEN, NO_NUMBER):
                        record_ask(external_id)
                    failures = failures + 1 if outcome in (FAILED, NO_NUMBER) else 0
                    if failures >= PHONE_FAILURES_BEFORE_STOP:
                        raise Stop(f"لم يُعِد ديل أب الرقم {failures} مرات متتالية، فتوقف السحب.")
                    if done % 25 == 0:
                        self._report(done, counts)
                    time.sleep(delay + random.uniform(0, 1.5))
        except Stop as stop:
            self._report(done, counts)
            raise CommandError(f"{stop} يُستكمل الباقي في التشغيل التالي.")
        self._report(done, counts)

    def _send(self, client, method, url, **kwargs):
        """The response, waiting out rate limits; None when DealApp can't be reached."""
        while True:
            try:
                response = client.request(method, url, headers=get_random_headers(self.token), **kwargs)
            except httpx.HTTPError:
                return None
            if response.status_code in (401, 403):
                # The key only when it has run out; otherwise the account's own limit or review.
                refusal = dealapp_refusal(response, self.token)
                raise Stop("رفض ديل أب مفتاح الحساب." if refusal == KEY_REFUSED else f"{REFUSAL_NOTES[refusal]}.")
            if response.status_code != 429:
                self.rate_limits = 0
                return response
            self.rate_limits += 1
            if self.rate_limits >= MAX_RATE_LIMITS_IN_A_ROW:
                raise Stop("طلب ديل أب التمهل أكثر من مرة متتالية، فتوقف السحب.")
            self.stdout.write(self.style.WARNING(f"⏳ حد الطلبات، انتظار {RATE_LIMIT_PAUSE} ثانية..."))
            time.sleep(RATE_LIMIT_PAUSE)

    def _data(self, response):
        try:
            data = response.json().get("data") if response is not None and response.status_code == 200 else None
        except (ValueError, AttributeError):
            data = None
        return data if isinstance(data, dict) else None

    def _pull(self, client, customer_id, external_id, delay):
        # The request's own page says how the customer takes contact, which the platform doesn't store.
        response = self._send(client, "GET", DEALAPP_REQUEST_URL.format(external_id))
        details = self._data(response)
        if details is None:
            return CLOSED if response is not None and response.status_code in (404, 410) else FAILED
        if str(details.get("status") or "").upper().startswith("CLOSE"):
            return CLOSED
        method = contact_method(details)
        if not method:
            return NO_METHOD
        time.sleep(delay / 2 + random.uniform(0, 1.0))
        response = self._send(
            client, "PATCH", DEALAPP_CONTACT_URL.format(external_id),
            json={"type": method, "source": {"page": "requestDetails", "request": external_id}},
        )
        phone = normalize_phone((self._data(response) or {}).get("phone"))
        if not phone:
            if is_under_review(response):
                raise Stop("حساب ديل أب تحت المراجعة، تواصل مع خدمة عملاء ديل أب.")
            status = response.status_code if response is not None else "تعذّر الاتصال"
            self.stdout.write(self.style.WARNING(f"📵 ديل أب لم يرجّع رقم عميل الطلب {external_id} ({status})."))
            return NO_NUMBER if counts_as_ask(response) else FAILED
        # The number is who the customer is: one that's already on file means the same person.
        if claim_phone(Customer.objects.get(pk=customer_id), phone, pulled=True) is None:
            self.stdout.write(self.style.WARNING(
                f"☎️ رقم عميل الطلب {external_id} مسجّل لعميل آخر من ديل أب، فرُبط العميلان ويُتواصل معه على الرقم نفسه."
            ))
            return TAKEN
        return PULLED

    def _report(self, done, counts):
        self.stdout.write(result_line(
            "أرقام ديل أب", f"طلبات قُرئت {done}", *(f"{LABELS[key]} {count}" for key, count in counts.items()),
        ))
        self.stdout.flush()
