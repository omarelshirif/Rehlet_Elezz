"""Listings from Wasalt, in the cities chosen on the sync page.

Wasalt orders its newest-first lists by when a listing last changed, so each run reads pages
until it reaches what the last run already saw. A city has tens of thousands of listings and
thousands change every day, so a run reads a set number of pages of each list at most: the
first run in a city takes the newest of each, and what a long stop left further down is picked
up when it next changes. Listings that ended are found by the daily source check, which asks
Wasalt about each one.

A refusal (401, 403, 429, or a challenge page) ends the run at once; nothing is retried
against it.
"""
import random
import statistics
import time
from collections import Counter

import httpx
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError
from django.utils import timezone

from listings.models import Property, PropertyImage, SyncProgress
from listings.sync_city import WASALT, progress_for, selected_cities
from listings.sync_runner import (
    checkpoint_may_move, error_kind, failed_part, price_change_note, recent_cutoff, result_line, save_synced,
)
from listings.wasalt import (
    EXTERNAL_ID_PREFIX, SITE, USER_AGENT, city_id, listing_fields, page_listings, photo_urls, site_city_id, updated_at,
)

TASK = "wasalt"
# Each list the site keeps apart: (sale or rent, residential or commercial).
LISTS = (("sale", "residential"), ("rent", "residential"), ("sale", "commercial"), ("rent", "commercial"))
LIST_NAMES = {
    ("sale", "residential"): "سكني للبيع", ("rent", "residential"): "سكني للإيجار",
    ("sale", "commercial"): "تجاري للبيع", ("rent", "commercial"): "تجاري للإيجار",
}
NEWEST_FIRST = "publishedAt_desc"
# 32 listings a page: about four hours of a big city's changes, and the most one run asks for.
MAX_PAGES = 25
MAX_PHOTOS = 5
SERVER_ERRORS = {500, 502, 503, 504}
SERVER_ERROR_TRIES = 3
LOCKED_TRIES = 4


class Refused(Exception):
    """Wasalt said no or asked us to slow down: stop, and carry on next run."""


class Command(BaseCommand):
    help = "سحب إعلانات وصلت في المدن المختارة"
    # The city being pulled and its id on the site; handle() sets them for each chosen city in turn.
    city = None
    site_city = None
    failure = None

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=None, help="أقصى عدد إعلانات من كل قسم في المدينة (للتجربة، ولا يحفظ التقدم)")

    def handle(self, *args, **options):
        self.limit = options.get("limit")
        self.item_errors = Counter()
        self.failed_ids = set()
        totals = Counter()
        cities = selected_cities(WASALT)
        if not cities:
            self.stdout.write("ℹ️ لا توجد مدينة مختارة متاحة في وصلت، لم يُسحب شيء.")
            return
        with httpx.Client(timeout=40.0, follow_redirects=True) as client:
            for city in cities:
                self._sync_city(client, city, totals)
                # A refusal won't clear for the next city either.
                if self.failure:
                    break

        summary = result_line(
            "إعلانات وصلت", f"جديد {totals['saved']}", f"محدّث {totals['updated']}",
            totals["unclear"] and f"بلا نوع أو غرض واضح {totals['unclear']}",
            totals["capped"] and f"أقسام بلغت حد الصفحات ({MAX_PAGES}) {totals['capped']}",
            failed_part(self.item_errors),
        )
        if self.failure:
            raise CommandError(f"{self.failure} | {summary}")
        self.stdout.write(self.style.SUCCESS(summary))

    def _sync_city(self, client, city, totals):
        """One city's lists. Its checkpoint moves only when every list was read and saved, or
        when the only listings that failed are ones that fail cycle after cycle."""
        self.city = city
        self.site_city = city_id(city.name)
        started = timezone.now()
        progress = progress_for(TASK, city)
        cutoff = recent_cutoff(progress, started)
        self.stdout.write(f"📍 السحب من مدينة: {city.name}")
        errors_before = sum(self.item_errors.values())
        self.failed_ids = set()

        for number, (purpose, kind) in enumerate(LISTS):
            if number:
                time.sleep(random.uniform(5.0, 9.0))
            if not self._read_list(client, purpose, kind, cutoff, totals):
                return
        if self.limit is not None:
            return
        if checkpoint_may_move(TASK, city, self.failed_ids, sum(self.item_errors.values()) - errors_before):
            SyncProgress.objects.filter(pk=progress.pk).update(checkpoint=started)

    def _read_list(self, client, purpose, kind, cutoff, totals):
        """Reads one list's pages until they are older than the cutoff. False when the run must stop."""
        name = LIST_NAMES[(purpose, kind)]
        taken = 0
        for page in range(1, MAX_PAGES + 1):
            try:
                listings, pages = self._fetch_page(client, purpose, kind, page)
            except Refused as refusal:
                self.failure = f"{self.city.name}: {refusal}"
                return False
            except httpx.HTTPError as error:
                self.failure = f"{self.city.name}: تعذر جلب الصفحة {page} من وصلت ({type(error).__name__})"
                return False
            if not listings:
                return True

            here = [item for item in listings if site_city_id(item) == self.site_city]
            # Without the city the whole kingdom would be read, so stop rather than go on.
            if not here:
                self.failure = f"أعاد الموقع إعلانات من خارج {self.city.name}، فلتر المدينة لا يعمل"
                return False
            dates = [updated_at(item) for item in here]

            for item, updated in zip(here, dates):
                if updated is not None and updated < cutoff:
                    continue
                fields = listing_fields(item)
                if fields is None:
                    totals["unclear"] += 1
                    continue
                # Under the chosen city's own spelling, the one its listings are later looked up by.
                fields["city"] = self.city.name
                try:
                    created = self._save_retrying(client, item, fields)
                    totals["saved" if created else "updated"] += 1
                except Exception as error:  # One bad listing mustn't stop the rest.
                    self.stdout.write(self.style.ERROR(f"   ❌ {item.get('id')}: {error}"))
                    self.item_errors[error_kind(error)] += 1
                    self.failed_ids.add(item.get("id"))
                taken += 1
                if self.limit is not None and taken >= self.limit:
                    self.stdout.write(f"🎯 {name}: وصلنا للحد المطلوب ({self.limit}).")
                    return True

            self.stdout.write(f"📄 {self.city.name} | {name}: صفحة {page}")
            # Promoted listings are mixed in out of order, so the page is judged by its middle.
            known = [date for date in dates if date is not None]
            if known and statistics.median_low(known) < cutoff:
                return True
            if page >= pages:
                return True
            if page == MAX_PAGES:
                self.stdout.write(f"⏸️ {name}: وصلنا لحد الصفحات، والأقدم يُسحب عند تحديثه.")
                totals["capped"] += 1
                return True
            time.sleep(random.uniform(5.0, 9.0))
        return True

    def _fetch_page(self, client, purpose, kind, page):
        """One page of a list: (listings, pages in the list). A server error gets a few more tries."""
        params = {"type": kind, "countryId": 1, "cityId": self.site_city, "propertyFor": purpose, "sort": NEWEST_FIRST}
        if page > 1:
            params["page"] = page
        for attempt in range(1, SERVER_ERROR_TRIES + 1):
            response = client.get(
                f"{SITE}{purpose}/search", params=params,
                headers={"user-agent": USER_AGENT, "accept": "text/html", "accept-language": "ar-SA,ar;q=0.9"},
            )
            if response.status_code in (401, 403, 429) or response.headers.get("cf-mitigated"):
                raise Refused(f"وصلت رفض الطلب ({response.status_code})، توقف السحب والباقي في التشغيل التالي")
            if response.status_code in SERVER_ERRORS and attempt < SERVER_ERROR_TRIES:
                time.sleep(random.uniform(8.0, 15.0))
                continue
            if response.status_code != 200:
                raise Refused(f"وصلت رد بكود {response.status_code}")
            found = page_listings(response.text)
            if found is None:
                raise Refused("رد غير متوقع من وصلت (صفحة بلا بيانات إعلانات)")
            return found
        raise Refused("وصلت لا يرد")

    def _save_retrying(self, client, item, fields):
        """The other syncs write at the same time, and SQLite lets one writer in at once."""
        for attempt in range(1, LOCKED_TRIES + 1):
            try:
                return self._save(client, item, fields)
            except OperationalError as error:
                if "locked" not in str(error) or attempt == LOCKED_TRIES:
                    raise
                time.sleep(attempt * 2)

    def _save(self, client, item, fields):
        external_id = f"{EXTERNAL_ID_PREFIX}{item['id']}"
        # Seen now, so the daily source check asks about the ones seen longest ago first.
        # Beyond that stamp only what differs from the stored row is written, and what an
        # employee corrected stays.
        fields = {**fields, "source_checked_at": timezone.now()}
        saved = save_synced(Property, {"external_id": external_id}, fields)
        prop = saved.row
        if "price_display" in saved.changed:
            self.stdout.write(price_change_note(saved))
        if "images" not in prop.staff_edited_fields and not prop.images.exists():
            self._download_photos(client, prop, item)
        return saved.created

    def _download_photos(self, client, prop, item):
        for number, url in enumerate(photo_urls(item)[:MAX_PHOTOS], start=1):
            try:
                response = client.get(
                    url, headers={"user-agent": USER_AGENT, "accept": "image/jpeg,image/*;q=0.8"}, timeout=15.0,
                )
                if response.status_code == 200 and response.headers.get("content-type", "").startswith("image/"):
                    PropertyImage.objects.create(
                        property=prop, image=ContentFile(response.content, name=f"wasalt_{item['id']}_img_{number}.jpg"),
                    )
            except httpx.HTTPError:
                pass  # A photo that didn't download mustn't stop the listing.
            time.sleep(random.uniform(0.3, 0.8))
