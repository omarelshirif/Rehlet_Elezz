"""Fills the map link of listings that have none, right away, instead of waiting for the syncs
and the daily check to pass each one.

Aqar answers 50 listings per request. DealApp gives the point with every ad in its list, but
lists only the newest few hundred, so older ads are asked about one by one at a gentle pace;
repeated rate limits end the run, and running it again carries on with what's still empty.
"""
import random
import time

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import Q

from listings.management.commands.check_listings import DEALAPP_AD_URL
from listings.management.commands.sync_ads import get_random_headers
from listings.management.commands.sync_ads_aqar import AQAR_USER_AGENT, GRAPHQL_URL
from listings.maps import aqar_location, dealapp_location
from listings.models import Property
from listings.source_keys import DEALAPP as DEALAPP_KEY, get_key
from listings.sync_city import DEALAPP, selected_cities

AQAR_BATCH = 50
AQAR_QUERY = (
    "query($size: Int!, $from: Int!) { Search { find(size: $size, from: $from, where: {_id: {inar: %s}}) "
    "{ listings { id location { lat lng } } } } }"
)
DEALAPP_LIST_PAGES = 60
RATE_LIMIT_PAUSE = 90
MAX_RATE_LIMITS_IN_A_ROW = 3


def without_link(regex):
    return (
        Property.objects.filter(external_id__regex=regex, is_active=True)
        .filter(Q(location_url__isnull=True) | Q(location_url=""))
    )


def save_link(external_id, location):
    if not location:
        return 0
    return without_link(r".").filter(external_id=external_id).update(**location)


class Command(BaseCommand):
    help = "يسحب لينك موقع العقار على الخريطة للعقارات اللي ملهاش لينك"

    def add_arguments(self, parser):
        parser.add_argument("--delay", type=float, default=5.0, help="ثواني بين طلبات ديل أب لإعلان واحد")

    def handle(self, *args, delay=5.0, **options):
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            self._aqar(client)
            self.token = get_key(DEALAPP_KEY)
            if self.token:
                for city in selected_cities(DEALAPP):
                    self._dealapp_list(client, city)
                self._dealapp_ads(client, delay)
        self.stdout.write(self.style.SUCCESS(
            f"🎉 خلص. لسه من غير لينك: عقار {without_link(r'^[0-9]+$').count()} | ديل أب {without_link(r'^[0-9a-f]{24}$').count()}"
        ))

    def _aqar(self, client):
        ids = [int(pk) for pk in without_link(r"^[0-9]+$").values_list("external_id", flat=True)]
        self.stdout.write(f"🗺️ عقار: {len(ids)} إعلان من غير لينك")
        filled = 0
        for start in range(0, len(ids), AQAR_BATCH):
            batch = ids[start:start + AQAR_BATCH]
            response = None
            try:
                response = client.post(
                    GRAPHQL_URL,
                    json={"query": AQAR_QUERY % batch, "variables": {"size": len(batch), "from": 0}},
                    headers={"user-agent": AQAR_USER_AGENT, "accept": "application/json"},
                )
                listings = ((response.json().get("data") or {}).get("Search") or {}).get("find", {}).get("listings") or []
            except (httpx.HTTPError, ValueError, AttributeError):
                listings = []
            if response is not None and response.status_code == 429:
                self.stdout.write(self.style.WARNING(f"⏳ عقار طلب نهدّي، انتظار {RATE_LIMIT_PAUSE} ثانية"))
                time.sleep(RATE_LIMIT_PAUSE)
            for listing in listings:
                filled += save_link(str(listing.get("id")), aqar_location(listing))
            if (start // AQAR_BATCH) % 40 == 0:
                self.stdout.write(f"  📊 {min(start + AQAR_BATCH, len(ids))}/{len(ids)} | اتملى {filled}")
                self.stdout.flush()
            time.sleep(random.uniform(1.0, 2.0))
        self.stdout.write(f"  ✅ عقار: اتملى {filled}")

    def _dealapp_list(self, client, city):
        filled = 0
        for page in range(1, DEALAPP_LIST_PAGES + 1):
            try:
                response = client.get(
                    "https://api.dealapp.sa/production/ad",
                    params={"limit": 10, "page": page, "city": city.dealapp_id},
                    headers=get_random_headers(self.token),
                )
            except httpx.HTTPError:
                break
            if response.status_code != 200:
                break  # DealApp refuses pages past its newest ads
            body = response.json()
            for ad in body.get("data") or []:
                filled += save_link(str(ad.get("_id") or ad.get("id")), dealapp_location(ad))
            if not body.get("hasNextPage"):
                break
            time.sleep(random.uniform(3.0, 5.0))
        self.stdout.write(f"🗺️ ديل أب (قائمة إعلانات {city.name}): اتملى {filled}")

    def _dealapp_ads(self, client, delay):
        ids = list(without_link(r"^[0-9a-f]{24}$").filter(listing_kind=Property.AD).values_list("external_id", flat=True))
        self.stdout.write(f"🗺️ ديل أب: {len(ids)} إعلان لسه من غير لينك، واحد واحد")
        filled, limits = 0, 0
        for done, external_id in enumerate(ids, start=1):
            try:
                response = client.get(DEALAPP_AD_URL.format(external_id), headers=get_random_headers(self.token))
            except httpx.HTTPError:
                continue
            if response.status_code == 429:
                limits += 1
                if limits >= MAX_RATE_LIMITS_IN_A_ROW:
                    self.stdout.write(self.style.WARNING("⛔ ديل أب طلب نهدّي أكتر من مرة، وقفت. شغّله تاني بعدين يكمل الباقي."))
                    break
                time.sleep(RATE_LIMIT_PAUSE)
                continue
            limits = 0
            if response.status_code == 403:
                # DealApp answers 403 once it has shown enough ads for now; the daily check carries on.
                self.stdout.write(self.style.WARNING("⛔ ديل أب وقف عرض الإعلانات مؤقتًا (403)، وقفت. الفحص اليومي هيكمّل الباقي."))
                break
            if response.status_code == 200:
                try:
                    filled += save_link(external_id, dealapp_location(response.json().get("data") or {}))
                except (ValueError, AttributeError):
                    pass
            if done % 50 == 0:
                self.stdout.write(f"  📊 {done}/{len(ids)} | اتملى {filled}")
                self.stdout.flush()
            time.sleep(delay + random.uniform(0, 1.5))
        self.stdout.write(f"  ✅ ديل أب: اتملى {filled}")
