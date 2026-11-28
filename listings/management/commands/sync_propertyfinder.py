"""Listings from Property Finder, in the cities chosen on the sync page.

A city has two lists here, for sale and for rent, each in the site's own order: promoted
listings first, then newest. Every run reads the first pages until it reaches what the last
run already saw. Once a day it reads each list to its end instead, which is the only way to
learn that a listing is gone: the site refuses this platform on a listing's own page, so
nothing asks about one listing. What a full reading hasn't seen for a few days is taken out,
and the daily source check leaves Property Finder's listings alone.

A refusal (401, 403, 429, or a challenge page) ends the run at once; nothing is retried
against it.
"""
import random
import statistics
import time
from collections import Counter
from datetime import timedelta

import httpx
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError
from django.utils import timezone

from listings.models import Property, PropertyImage, SyncProgress
from listings.propertyfinder import (
    EXTERNAL_ID_PREFIX, USER_AGENT, city_of, list_url, listed_at, listing_fields, page_listings, photo_urls,
)
from listings.sync_city import PROPERTY_FINDER, progress_for, same_city, selected_cities
from listings.sync_runner import (
    LOOKBACK, checkpoint_may_move, error_kind, failed_part, price_change_note, recent_cutoff, result_line,
    save_synced,
)

TASK = "propertyfinder"
LISTS = {"sale": "للبيع", "rent": "للإيجار"}
# 25 listings a page. A run looking for what is new stops long before this.
MAX_NEW_PAGES = 10
# A big city's whole list, read once a day.
MAX_FULL_PAGES = 100
FULL_READ_EVERY = timedelta(days=1)
# Two full readings may miss a listing once; three days without it means it is gone.
ENDED_AFTER = timedelta(days=3)
MAX_PHOTOS = 5
SERVER_ERRORS = {500, 502, 503, 504}
SERVER_ERROR_TRIES = 3
LOCKED_TRIES = 4


class Refused(Exception):
    """Property Finder said no or asked us to slow down: stop, and carry on next run."""


class NotListed(Exception):
    """The site has no list under this city's name."""


class Command(BaseCommand):
    help = "سحب إعلانات بروبرتي فايندر في المدن المختارة"
    # The city being pulled; handle() sets it for each chosen city in turn.
    city = None
    failure = None

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=None, help="أقصى عدد إعلانات من كل قائمة في المدينة (للتجربة، ولا يحفظ التقدم)")

    def handle(self, *args, **options):
        self.limit = options.get("limit")
        self.item_errors = Counter()
        self.failed_ids = set()
        totals = Counter()
        with httpx.Client(timeout=40.0, follow_redirects=False) as client:
            for city in selected_cities(PROPERTY_FINDER):
                self._sync_city(client, city, totals)
                # A refusal won't clear for the next city either.
                if self.failure:
                    break

        summary = result_line(
            "إعلانات بروبرتي فايندر", f"جديد {totals['saved']}", f"محدّث {totals['updated']}",
            totals["unclear"] and f"بلا نوع أو غرض واضح {totals['unclear']}",
            totals["ended"] and f"انتهى {totals['ended']}",
            totals["capped"] and f"قوائم بلغت حد الصفحات {totals['capped']}",
            totals["not_listed"] and f"مدن غير موجودة في الموقع {totals['not_listed']}",
            failed_part(self.item_errors),
        )
        if self.failure:
            raise CommandError(f"{self.failure} | {summary}")
        self.stdout.write(self.style.SUCCESS(summary))

    def _sync_city(self, client, city, totals):
        """One city's two lists. Its progress moves only when both were read and saved, or
        when the only listings that failed are ones that fail cycle after cycle."""
        self.city = city
        started = timezone.now()
        progress = progress_for(TASK, city)
        full = self.limit is None and (
            progress.last_full_scan_at is None or started - progress.last_full_scan_at >= FULL_READ_EVERY
        )
        # A full reading has no date to stop at.
        cutoff = None if full else recent_cutoff(progress, started) if self.limit is None else started - LOOKBACK
        self.stdout.write(f"📍 السحب من مدينة: {city.name}" + (" (مراجعة كاملة)" if full else ""))
        errors_before = sum(self.item_errors.values())
        self.failed_ids = set()
        capped_before = totals["capped"]

        for number, purpose in enumerate(LISTS):
            if number:
                time.sleep(random.uniform(5.0, 9.0))
            try:
                if not self._read_list(client, purpose, cutoff, totals):
                    return
            except NotListed:
                self.stdout.write(f"ℹ️ {city.name} غير موجودة في بروبرتي فايندر، تم تخطيها.")
                totals["not_listed"] += 1
                return
        if self.limit is not None:
            return
        if not checkpoint_may_move(TASK, city, self.failed_ids, sum(self.item_errors.values()) - errors_before):
            return
        moved = {"checkpoint": started}
        if full:
            moved["last_full_scan_at"] = started
            # A list cut short at the page limit wasn't read whole, so nothing can be called gone.
            if totals["capped"] == capped_before:
                totals["ended"] += self._retire_unseen(started)
        SyncProgress.objects.filter(pk=progress.pk).update(**moved)

    def _read_list(self, client, purpose, cutoff, totals):
        """Reads one list's pages, to its end or until they are older than the cutoff.
        False when the run must stop."""
        name = LISTS[purpose]
        max_pages = MAX_FULL_PAGES if cutoff is None else MAX_NEW_PAGES
        taken = 0
        for page in range(1, max_pages + 1):
            try:
                listings, pages = self._fetch_page(client, purpose, page)
            except Refused as refusal:
                self.failure = f"{self.city.name}: {refusal}"
                return False
            except httpx.HTTPError as error:
                self.failure = f"{self.city.name}: تعذر جلب الصفحة {page} من بروبرتي فايندر ({type(error).__name__})"
                return False
            if not listings:
                return True

            here = [item for item in listings if same_city(city_of(item), self.city.name)]
            dates = [listed_at(item) for item in here]
            for item, listed in zip(here, dates):
                if cutoff is not None and listed is not None and listed < cutoff:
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

            self.stdout.write(f"📄 {self.city.name} | {name}: صفحة {page} من {pages}")
            # Promoted listings come first whatever their date, so a page is judged by its middle.
            known = [date for date in dates if date is not None]
            if cutoff is not None and known and statistics.median_low(known) < cutoff:
                return True
            if page >= pages:
                return True
            if page == max_pages:
                self.stdout.write(f"⏸️ {name}: وصلنا لحد الصفحات ({max_pages}).")
                totals["capped"] += 1
                return True
            time.sleep(random.uniform(5.0, 9.0))
        return True

    def _fetch_page(self, client, purpose, page):
        """One page of a list: (listings, pages in the list). A server error gets a few more tries."""
        for attempt in range(1, SERVER_ERROR_TRIES + 1):
            response = client.get(
                list_url(purpose, self.city.name, page),
                headers={"user-agent": USER_AGENT, "accept": "text/html", "accept-language": "ar-SA,ar;q=0.9"},
            )
            if response.status_code in (401, 403, 429) or response.headers.get("cf-mitigated"):
                raise Refused(f"بروبرتي فايندر رفض الطلب ({response.status_code})، توقف السحب والباقي في التشغيل التالي")
            # The site sends an unknown city elsewhere or says it isn't there.
            if response.status_code in (301, 302, 307, 308, 404, 410):
                raise NotListed()
            if response.status_code in SERVER_ERRORS and attempt < SERVER_ERROR_TRIES:
                time.sleep(random.uniform(8.0, 15.0))
                continue
            if response.status_code != 200:
                raise Refused(f"بروبرتي فايندر رد بكود {response.status_code}")
            found = page_listings(response.text)
            if found is None:
                raise Refused("رد غير متوقع من بروبرتي فايندر (صفحة بلا بيانات إعلانات)")
            listings, pages, place = found
            if not same_city(place, self.city.name):
                raise NotListed()
            return listings, pages
        raise Refused("بروبرتي فايندر لا يرد")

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
        # Seen now: what the daily full reading stops seeing is taken out. Beyond that stamp
        # only what differs from the stored row is written, and what an employee corrected stays.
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
                # The photos refuse us too: leave the rest alone rather than ask for each.
                if response.status_code in (401, 403, 429):
                    return
                if response.status_code == 200 and response.headers.get("content-type", "").startswith("image/"):
                    PropertyImage.objects.create(
                        property=prop, image=ContentFile(response.content, name=f"pf_{item['id']}_img_{number}.jpg"),
                    )
            except httpx.HTTPError:
                pass  # A photo that didn't download mustn't stop the listing.
            time.sleep(random.uniform(0.3, 0.8))

    def _retire_unseen(self, now):
        """This city's listings that the full readings haven't seen for a few days are no longer up."""
        return Property.objects.filter(
            external_id__startswith=EXTERNAL_ID_PREFIX, city=self.city.name, is_active=True,
            source_checked_at__lt=now - ENDED_AFTER,
        ).update(is_active=False, source_ended_at=now, matched_at=None)
