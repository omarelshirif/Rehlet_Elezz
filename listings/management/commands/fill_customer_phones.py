"""Pulls the number of every DealApp customer who has none yet, for requests that were
synced before the sync started asking for numbers.

One active request per customer, newest first, at a gentle pace, and no more than the
daily limit allows (counted together with the numbers the sync pulls). Each number is asked for
the way DealApp's call button does, which DealApp records as this account contacting the
request. A rate limit pauses the run, and repeated limits, repeated refusals or a refused
token end it; running it again carries on with whoever still has no number.
"""
import random
import time

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from listings.management.commands.check_listings import DEALAPP_REQUEST_URL
from listings.management.commands.fill_customer_identity import (
    DEALAPP_ID, MAX_RATE_LIMITS_IN_A_ROW, RATE_LIMIT_PAUSE,
)
from listings.management.commands.sync_requests import (
    DEALAPP_CONTACT_URL, PHONE_FAILURES_BEFORE_STOP, contact_method, get_random_headers,
)
from listings.customers import claim_phone
from listings.models import Customer, PropertyRequest
from listings.phones import is_under_review, normalize_phone, pulled_today, pulls_left
from listings.source_keys import DEALAPP, get_key

PULLED, NO_METHOD, CLOSED, TAKEN, FAILED = "pulled", "no_method", "closed", "taken", "failed"
LABELS = {
    PULLED: "تم سحبه", NO_METHOD: "شات فقط", CLOSED: "طلب مغلق",
    TAKEN: "الرقم لعميل آخر", FAILED: "لم يرجع",
}


class Stop(Exception):
    pass


def customers_to_fill(limit=None):
    """(customer id, request external id) for every customer with no number, newest active request first."""
    rows = (
        PropertyRequest.objects
        .filter(Q(customer__phone__isnull=True) | Q(customer__phone=""), external_id__regex=DEALAPP_ID, is_active=True)
        .order_by("-id")
        .values_list("customer_id", "external_id")
    )
    picked = {}
    for customer_id, external_id in rows:
        picked.setdefault(customer_id, external_id)
    pairs = list(picked.items())
    return pairs[:limit] if limit else pairs


class Command(BaseCommand):
    help = "يسحب أرقام عملاء ديل أب اللي لسه مالهمش رقم (الطلبات اللي اتسحبت قبل كده)"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=None)
        parser.add_argument("--delay", type=float, default=4.0, help="ثواني الانتظار بين كل عميل والتاني")

    def handle(self, *args, limit=None, delay=4.0, **options):
        self.token = get_key(DEALAPP)
        if not self.token:
            raise CommandError("مفتاح ديل أب غير محفوظ، أضفه من صفحة المزامنة")
        if not settings.DEALAPP_PULL_PHONES:
            raise CommandError("سحب الأرقام موقوف (DEALAPP_PULL_PHONES في ملف .env).")
        waiting = customers_to_fill()
        budget = pulls_left(pulled_today().count())
        todo = waiting[:min(budget, limit or budget)]
        self.stdout.write(
            f"👥 عملاء بدون رقم: {len(waiting)} | المتاح الآن: {len(todo)} "
            f"(الحد {settings.DEALAPP_PHONE_DAILY_LIMIT} رقم كل 24 ساعة)"
        )
        self.rate_limits = 0
        counts, failures, done = {}, 0, 0
        try:
            with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                for customer_id, external_id in todo:
                    outcome = self._pull(client, customer_id, external_id, delay)
                    done += 1
                    counts[outcome] = counts.get(outcome, 0) + 1
                    failures = failures + 1 if outcome == FAILED else 0
                    if failures >= PHONE_FAILURES_BEFORE_STOP:
                        raise Stop(f"ديل أب لم يرجّع الرقم {failures} مرات ورا بعض، وقفت.")
                    if done % 25 == 0:
                        self._report(done, len(todo), counts)
                    time.sleep(delay + random.uniform(0, 1.5))
        except Stop as stop:
            self._report(done, len(todo), counts)
            raise CommandError(f"{stop} شغّله تاني بعدين يكمل الباقي.")
        self._report(done, len(todo), counts)

    def _send(self, client, method, url, **kwargs):
        """The response, waiting out rate limits; None when DealApp can't be reached."""
        while True:
            try:
                response = client.request(method, url, headers=get_random_headers(self.token), **kwargs)
            except httpx.HTTPError:
                return None
            if response.status_code == 403:
                raise Stop("ديل أب رفض التوكن (403).")
            if response.status_code != 429:
                self.rate_limits = 0
                return response
            self.rate_limits += 1
            if self.rate_limits >= MAX_RATE_LIMITS_IN_A_ROW:
                raise Stop("ديل أب بيطلب نهدّي أكتر من مرة ورا بعض، وقفت.")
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
            return FAILED
        # The number is who the customer is: one that's already on file means the same person.
        if claim_phone(Customer.objects.get(pk=customer_id), phone, pulled=True) is None:
            self.stdout.write(self.style.WARNING(f"☎️ رقم عميل الطلب {external_id} مسجّل لعميل آخر من ديل أب، لم يُحفظ."))
            return TAKEN
        return PULLED

    def _report(self, done, total, counts):
        parts = " | ".join(f"{LABELS[key]}: {count}" for key, count in counts.items())
        self.stdout.write(f"📊 {done}/{total} | {parts or 'لا شيء بعد'}")
        self.stdout.flush()
