"""Finds listings that ended at their source.

Not appearing in a sync proves nothing: DealApp only lists about 450 ads and the
Aqar scan only covers the last 30 days. So each listing is asked about directly,
and only an explicit "not found" from the source ends it. Errors, rate limits and
DealApp's 403 ("forbidden") leave the listing alone.

Wasalt is asked only whether a listing's page is still there (a HEAD, so no page is
downloaded), a few at a time. Haraj has no way to ask and Property Finder refuses us on a
listing's own page, so those two syncs end their own listings.
"""
import time
from datetime import timedelta

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import F, Q
from django.utils import timezone

from listings.management.commands.sync_ads import listing_date
from listings.management.commands.sync_ads_aqar import AQAR_USER_AGENT, GRAPHQL_URL, aqar_listing_date
from listings.management.commands.sync_requests import client_identity, request_details
from listings.maps import aqar_location, dealapp_location
from listings.models import Customer, Property, PropertyRequest
from listings.source_keys import DEALAPP, get_key
from listings.wasalt import USER_AGENT as WASALT_USER_AGENT

AQAR_NOT_FOUND = "الإعلان غير موجود"
AQAR_QUERY = "query($id: Int!) { Listing { get(id: $id) { id create_time published_at location { lat lng } } } }"
DEALAPP_AD_URL = "https://api.dealapp.sa/production/ad/{}"
DEALAPP_REQUEST_URL = "https://api.dealapp.sa/production/request/{}"
CLOSED_REQUEST_STATUSES = ("CLOSED", "EXPIRED", "CANCEL", "DELETE", "REJECT")

ENDED, LIVE, UNKNOWN, STOP = "ended", "live", "unknown", "stop"

RECHECK_AFTER = timedelta(days=1)
# If most of a batch looks ended, the source changed and not the listings.
MAX_ENDED_SHARE = 0.8
MIN_BATCH_FOR_SHARE_CHECK = 10


class Command(BaseCommand):
    help = "يفحص الإعلانات المسحوبة ويخفي اللي انتهى منها عند المصدر"

    # DealApp limits ad views per minute and the ads sync shares that limit.
    SOURCES = {
        "aqar": {"model": Property, "regex": r"^[0-9]+$", "batch": 300, "delay": 2.0},
        "wasalt": {"model": Property, "regex": r"^wasalt-[0-9]+$", "batch": 40, "delay": 5.0},
        "dealapp": {"model": Property, "regex": r"^[0-9a-f]{24}$", "batch": 60, "delay": 20.0},
        "dealapp_requests": {"model": PropertyRequest, "regex": r"^[0-9a-f]{24}$", "batch": 60, "delay": 20.0},
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Dates the source sent while being asked whether a listing is still up. Older
        # listings were saved before the date was kept, and this fills it without new requests.
        self.found_details = {}

    def handle(self, *args, **options):
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            self._check_source("aqar", lambda ext_id: self._check_aqar(client, ext_id))
            self._check_source("wasalt", lambda ext_id: self._check_wasalt(client, ext_id))
        token = get_key(DEALAPP)
        if not token:
            self.stdout.write(self.style.WARNING("مفتاح ديل أب غير محفوظ، تم تخطي ديل أب."))
            return
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            self._check_source("dealapp", lambda ext_id: self._check_dealapp(client, token, ext_id))
            self._check_source("dealapp_requests", lambda ext_id: self._check_dealapp_request(client, token, ext_id))

    def _batch(self, source):
        config = self.SOURCES[source]
        due = timezone.now() - RECHECK_AFTER
        rows = config.get("model", Property).objects.filter(external_id__regex=config["regex"], is_active=True)
        if config.get("model", Property) is Property:
            # Owners' and brokers' listings aren't public ads: sync_dealapp_marketing ends them.
            rows = rows.filter(is_agency_property=False, listing_kind=Property.AD)
        return list(
            rows.exclude(source_checked_at__gte=due)
            .order_by(F("source_checked_at").asc(nulls_first=True))
            .values_list("id", "external_id")[:config["batch"]]
        )

    def _check_source(self, source, check):
        results = {}
        self.found_details = {}
        checked = {}
        for pk, external_id in self._batch(source):
            checked[pk] = external_id
            result = check(external_id)
            if result == STOP:
                self.stdout.write(self.style.WARNING(f"⏸️ {source}: حد الطلبات، الباقي في الدورة التالية."))
                break
            results[pk] = result
            time.sleep(self.SOURCES[source]["delay"])

        ended = [pk for pk, result in results.items() if result == ENDED]
        answered = [pk for pk, result in results.items() if result != UNKNOWN]
        if len(answered) >= MIN_BATCH_FOR_SHARE_CHECK and len(ended) / len(answered) > MAX_ENDED_SHARE:
            raise CommandError(f"{source}: {len(ended)} من {len(answered)} إعلان بدا منتهيًا، تم التجاهل لأن النسبة غير طبيعية")

        now = timezone.now()
        model = self.SOURCES[source].get("model", Property)
        model.objects.filter(id__in=answered).update(source_checked_at=now)
        # update() skips signals, so queue the rows for matching here.
        model.objects.filter(id__in=ended).update(is_active=False, source_ended_at=now, matched_at=None)
        for pk, external_id in checked.items():
            details = dict(self.found_details.get(external_id) or {})
            # Only into an empty field: a link an employee put in stays.
            location = details.pop("location_url", None)
            if details:
                model.objects.filter(id=pk).update(**details)
            if location:
                model.objects.filter(Q(location_url__isnull=True) | Q(location_url=""), id=pk).update(location_url=location)
        self.stdout.write(f"🔎 {source}: فحص {len(answered)} | انتهى {len(ended)}")

    def _check_aqar(self, client, external_id):
        try:
            response = client.post(
                GRAPHQL_URL,
                json={"query": AQAR_QUERY, "variables": {"id": int(external_id)}},
                headers={"user-agent": AQAR_USER_AGENT, "accept": "application/json"},
            )
            if response.status_code == 429:
                return STOP
            if response.status_code != 200:
                return UNKNOWN
            body = response.json()
        except (httpx.HTTPError, ValueError):
            return UNKNOWN
        if any(error.get("message") == AQAR_NOT_FOUND for error in body.get("errors") or []):
            return ENDED
        listing = ((body.get("data") or {}).get("Listing") or {}).get("get")
        if not listing:
            return UNKNOWN
        self.found_details[external_id] = {**aqar_listing_date(listing), **aqar_location(listing)}
        return LIVE

    def _check_wasalt(self, client, external_id):
        """Wasalt answers 404 for a listing that is gone and 200 for one that is up."""
        link = Property.objects.filter(external_id=external_id).values_list("link", flat=True).first()
        if not link:
            return UNKNOWN
        try:
            response = client.head(link, headers={"user-agent": WASALT_USER_AGENT})
        except httpx.HTTPError:
            return UNKNOWN
        if response.status_code in (401, 403, 429):
            return STOP
        if response.status_code in (404, 410):
            return ENDED
        return LIVE if response.status_code == 200 else UNKNOWN

    def _check_dealapp(self, client, token, external_id):
        try:
            response = client.get(
                DEALAPP_AD_URL.format(external_id),
                headers={"authorization": f"Bearer {token}", "accept": "application/json"},
            )
            if response.status_code == 429:
                return STOP
            if response.status_code == 410:
                return ENDED
            if response.status_code != 200:
                return UNKNOWN
            ad = response.json().get("data") or {}
        except (httpx.HTTPError, ValueError, AttributeError):
            return UNKNOWN
        if ad.get("published") is False:
            return ENDED
        self.found_details[external_id] = {**listing_date(ad), **dealapp_location(ad)}
        return LIVE

    def _check_dealapp_request(self, client, token, external_id):
        try:
            response = client.get(
                DEALAPP_REQUEST_URL.format(external_id),
                headers={"authorization": f"Bearer {token}", "accept": "application/json"},
            )
            if response.status_code == 429:
                return STOP
            if response.status_code == 410:
                return ENDED
            if response.status_code != 200:
                return UNKNOWN
            request_data = response.json().get("data") or {}
        except (httpx.HTTPError, ValueError, AttributeError):
            return UNKNOWN
        # Whether the customer is an owner or a broker is only on this page, not in the request list.
        identity = client_identity(request_data.get("client") or {}) if isinstance(request_data, dict) else ""
        if identity:
            Customer.objects.filter(requests__external_id=external_id).exclude(identity=identity).update(identity=identity)
        status = str(request_data.get("status") or "").upper()
        if status.startswith(CLOSED_REQUEST_STATUSES):
            return ENDED
        if not status:
            return UNKNOWN
        self.found_details[external_id] = request_details(request_data)
        return LIVE
