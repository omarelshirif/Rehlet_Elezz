"""Fills in what each DealApp customer signed up as (owner, seeker or broker) right away,
instead of waiting for the daily check to pass each of their requests.

One request page per customer, newest active request first, at a gentle pace. A rate limit
pauses the run, and repeated limits or a refused token end it; running it again carries on
with whoever is still unknown.
"""
import random
import time

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from listings.management.commands.check_listings import DEALAPP_REQUEST_URL
from listings.management.commands.sync_requests import client_identity, get_random_headers
from listings.models import Customer, PropertyRequest
from listings.source_keys import DEALAPP, get_key

DEALAPP_ID = r"^[0-9a-f]{24}$"
RATE_LIMIT_PAUSE = 90
MAX_RATE_LIMITS_IN_A_ROW = 3


def customers_to_fill(limit=None):
    """(customer id, request external id) for every customer still unknown, active requests first."""
    rows = (
        PropertyRequest.objects.filter(customer__identity="", external_id__regex=DEALAPP_ID)
        .order_by("customer_id", "-is_active", "-id")
        .values_list("customer_id", "external_id", "is_active")
    )
    picked = {}
    for customer_id, external_id, is_active in rows:
        picked.setdefault(customer_id, (external_id, is_active))
    ordered = sorted(picked.items(), key=lambda row: not row[1][1])
    pairs = [(customer_id, external_id) for customer_id, (external_id, _) in ordered]
    return pairs[:limit] if limit else pairs


class Command(BaseCommand):
    help = "يسحب هوية العملاء (مالك / باحث / وسيط) من ديل أب للعملاء اللي لسه هويتهم مش معروفة"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=None)
        parser.add_argument("--delay", type=float, default=4.0, help="ثواني الانتظار بين كل طلب والتاني")

    def handle(self, *args, limit=None, delay=4.0, **options):
        token = get_key(DEALAPP)
        if not token:
            raise CommandError("مفتاح ديل أب غير محفوظ، أضفه من صفحة المزامنة")
        todo = customers_to_fill(limit)
        self.stdout.write(f"👥 عملاء بدون هوية: {len(todo)}")
        filled, unknown, rate_limits = {}, 0, 0
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            for done, (customer_id, external_id) in enumerate(todo, start=1):
                while True:
                    try:
                        response = client.get(DEALAPP_REQUEST_URL.format(external_id), headers=get_random_headers(token))
                    except httpx.HTTPError:
                        response = None
                    if response is None or response.status_code != 429:
                        rate_limits = 0
                        break
                    rate_limits += 1
                    if rate_limits >= MAX_RATE_LIMITS_IN_A_ROW:
                        self._report(done - 1, len(todo), filled, unknown)
                        raise CommandError("ديل أب بيطلب نهدّي أكتر من مرة ورا بعض، وقفت. شغّله تاني بعدين يكمل الباقي.")
                    self.stdout.write(self.style.WARNING(f"⏳ حد الطلبات، انتظار {RATE_LIMIT_PAUSE} ثانية..."))
                    time.sleep(RATE_LIMIT_PAUSE)
                if response is not None and response.status_code == 403:
                    self._report(done - 1, len(todo), filled, unknown)
                    raise CommandError("ديل أب رفض التوكن (403)")
                identity = ""
                if response is not None and response.status_code == 200:
                    try:
                        data = response.json().get("data") or {}
                        identity = client_identity(data.get("client") or {}) if isinstance(data, dict) else ""
                    except (ValueError, AttributeError):
                        identity = ""
                if identity:
                    Customer.objects.filter(id=customer_id, identity="").update(identity=identity)
                    filled[identity] = filled.get(identity, 0) + 1
                else:
                    unknown += 1
                if done % 50 == 0:
                    self._report(done, len(todo), filled, unknown)
                time.sleep(delay + random.uniform(0, 1.5))
        self._report(len(todo), len(todo), filled, unknown)

    def _report(self, done, total, filled, unknown):
        labels = dict(Customer.IDENTITIES)
        parts = " | ".join(f"{labels[key]}: {count}" for key, count in sorted(filled.items()))
        self.stdout.write(f"📊 {done}/{total} | {parts or 'لا شيء بعد'} | غير معروف: {unknown}", ending="\n")
        self.stdout.flush()
