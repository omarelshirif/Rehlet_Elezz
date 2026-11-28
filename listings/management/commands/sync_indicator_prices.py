"""Reads each district's quarterly sale figures from the Real Estate General Authority's
indicators platform, for the chosen cities (see rega.py for the approval this rests on).

The figures move once a quarter and one pull is a few dozen slow pages, so a city pulled in
full within the last FRESH_FOR is left alone: the hourly cycle calls this every hour and it
does its work about once a month. `--force` pulls regardless.

A refusal (401, 403, 429, or the site's firewall page) ends the run at once; nothing is
retried against it, and the city is then left alone for REFUSED_WAIT. A pull that the site
didn't answer in full is tried again after NO_ANSWER_WAIT, not with the next hourly cycle.
The moment before which a city isn't asked again is kept in its progress row's `checkpoint`,
which this task has no other use for.

Stored figures are only ever replaced by figures: a page that comes back with nothing
readable (its shape changed, say) leaves what is stored in place and fails the run.
"""
import random
import time
from datetime import timedelta

import httpx
from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError, transaction
from django.utils import timezone

from listings import market_prices
from listings.models import CityIndicator, DistrictQuarterPrice, SyncCity, SyncProgress
from listings.rega import (
    SITE, UNIT_TYPES, USER_AGENT, city_indicators, city_url, district_names, embedded_data, quarter_rows, was_rejected,
)

TASK = "indicator_prices"
FRESH_FOR = timedelta(days=30)
# Districts asked about in one page. The page's own control stops at three to keep its chart
# readable; the page itself answers for more, and fewer pages is less load on the site.
BATCH = 25
# One page at a time with a long pause between them: the pull is a few dozen pages once a
# month, so it can afford to be slow and must never weigh on the Authority's servers.
WAIT_SECONDS = (15.0, 30.0)
# The city's page takes the site about half a minute to build.
TIMEOUT_SECONDS = 150.0
REFUSALS = {401, 403, 429}
TRIES = 3
# This many pages in a row without an answer and the site is down: stop.
FAILURES_BEFORE_STOP = 3
# How long a city is left alone after the site refused, and after it didn't answer in full.
REFUSED_WAIT = timedelta(days=3)
NO_ANSWER_WAIT = timedelta(days=1)
# The hourly syncs write to the same database; a save that finds it busy waits and tries again.
LOCKED_TRIES = 6


class Refused(Exception):
    """The site said no or asked us to slow down."""


class NoAnswer(Refused):
    """The site stopped answering part-way."""


class Unreadable(Exception):
    """The pages came and held no figures the reader knows: their shape changed."""


class Command(BaseCommand):
    help = "سحب متوسط سعر المتر في الأحياء حسب نوع الوحدة من منصة المؤشرات العقارية للمدن المختارة"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="السحب حتى لو كانت الأرقام محدّثة خلال آخر 30 يومًا")

    def handle(self, *args, **options):
        cities = list(SyncCity.objects.filter(is_selected=True).order_by("name"))
        if not cities:
            self.stdout.write("ℹ️ لا توجد مدينة مختارة، لم يُسحب شيء.")
            return
        notes, stopped, pulled = [], None, False
        headers = {"User-Agent": USER_AGENT, "Accept": "text/html", "Referer": f"{SITE}/ar/cities"}
        with httpx.Client(timeout=TIMEOUT_SECONDS, headers=headers) as client:
            for city in cities:
                progress, _ = SyncProgress.objects.get_or_create(task=TASK, city=city)
                last = progress.last_full_scan_at
                if not options["force"] and last and timezone.now() - last < FRESH_FOR:
                    notes.append(f"{city.name}: محدّثة منذ {last:%Y-%m-%d}")
                    continue
                wait_until = progress.checkpoint
                if not options["force"] and wait_until and timezone.now() < wait_until:
                    notes.append(f"{city.name}: المحاولة التالية بعد {timezone.localtime(wait_until):%Y-%m-%d %H:%M}")
                    continue
                pulled = True
                try:
                    notes.append(f"{city.name}: {self._pull(client, city, progress)}")
                except Refused as refusal:
                    self._put_off(progress, NO_ANSWER_WAIT if isinstance(refusal, NoAnswer) else REFUSED_WAIT)
                    stopped = str(refusal)
                    break
                except Unreadable as problem:
                    self._put_off(progress, NO_ANSWER_WAIT)
                    stopped = f"{city.name}: {problem}"
                    break
                except httpx.HTTPError as error:
                    # The city's first page never came.
                    self._put_off(progress, NO_ANSWER_WAIT)
                    stopped = f"منصة المؤشرات العقارية لا تجيب ({type(error).__name__})"
                    break
        if pulled:
            market_prices.forget()
        summary = "، ".join(notes)
        if stopped:
            raise CommandError(f"{stopped} | {summary}" if summary else stopped)
        if pulled:
            self.stdout.write(self.style.SUCCESS(f"اكتمل سحب أسعار الأحياء من المؤشرات العقارية: {summary}"))
        else:
            self.stdout.write(f"أسعار الأحياء من المؤشرات العقارية لا تحتاج سحبًا الآن: {summary}")

    @staticmethod
    def _put_off(progress, wait):
        """Leave the city alone for a while: asking again every hour is what the site's
        slow pages and its refusals least need."""
        progress.checkpoint = timezone.now() + wait
        progress.save(update_fields=["checkpoint"])

    def _pull(self, client, city, progress):
        """Pull one city in full and say what was kept."""
        started = timezone.now()
        page = self._get(client, city_url(city.name))
        data = embedded_data(page) if page else ""
        names = district_names(data)
        if not names:
            return "لا صفحة لها على المنصة"
        # The city's own figures come in the pages read anyway: nothing more is asked for them.
        indicators = {(point["key"], point["period"]): point for point in city_indicators(data, city.name)}
        batches = [names[at:at + BATCH] for at in range(0, len(names), BATCH)]
        kept = failed = unread = failures_in_a_row = 0
        districts = set()
        for unit_type in UNIT_TYPES:
            for batch in batches:
                time.sleep(random.uniform(*WAIT_SECONDS))
                try:
                    page = self._get(client, city_url(city.name, batch, unit_type))
                except httpx.HTTPError as error:
                    failed += 1
                    failures_in_a_row += 1
                    if failures_in_a_row >= FAILURES_BEFORE_STOP:
                        raise NoAnswer(f"منصة المؤشرات العقارية لا تجيب ({type(error).__name__})") from error
                    continue
                failures_in_a_row = 0
                asked = set(batch)
                data = embedded_data(page or "")
                rows = [
                    row for row in quarter_rows(data)
                    if row["unit_type"] == unit_type and row["district"] in asked
                ]
                for point in city_indicators(data, city.name):
                    if point["key"] == f"sale_metre:{unit_type}":
                        indicators[(point["key"], point["period"])] = point
                if not self._save(city.name, unit_type, batch, rows, started):
                    unread += 1
                    continue
                kept += len(rows)
                districts.update(row["district"] for row in rows)
        self._save_indicators(city.name, list(indicators.values()), started)
        if unread or not kept:
            # The pages answered and the figures weren't in them. Nothing stored was removed.
            raise Unreadable(
                f"{unread or len(batches) * len(UNIT_TYPES)} صفحة رجعت بلا أرقام مقروءة (ربما تغيّر شكل صفحة المنصة)، "
                "وبقيت الأرقام المخزَّنة كما هي"
            )
        if failed:
            # Left unfinished on purpose: the city is pulled again after NO_ANSWER_WAIT.
            self._put_off(progress, NO_ANSWER_WAIT)
            return f"أحياء: {len(districts)} | أرقام ربعية: {kept} | صفحات بلا إجابة: {failed}"
        # A district the platform no longer lists keeps nothing from an older pull.
        DistrictQuarterPrice.objects.filter(city=city.name, fetched_at__lt=started).delete()
        progress.last_full_scan_at = timezone.now()
        progress.checkpoint = None
        progress.save(update_fields=["last_full_scan_at", "checkpoint"])
        return f"أحياء: {len(districts)} من {len(names)} | أرقام ربعية: {kept} | مؤشرات المدينة: {len(indicators)}"

    def _save(self, city, unit_type, batch, rows, fetched_at):
        """Replace what is kept for these districts and this kind of unit with the new rows.
        False, with nothing touched, when the page brought far fewer figures than are stored
        for them: figures don't vanish from one pull to the next, so the page wasn't read right."""
        stored = DistrictQuarterPrice.objects.filter(city=city, unit_type=unit_type, district__in=batch).count()
        if len(rows) * 2 < stored:
            return False
        if not rows:
            return True
        new = [
            DistrictQuarterPrice(
                city=city, district=row["district"][:100], unit_type=unit_type, year=row["year"],
                quarter=row["quarter"], deals=row["deals"], average_per_metre=row["average"],
                total_price=row["total_price"], total_area=row["total_area"], fetched_at=fetched_at,
            )
            for row in rows
        ]
        for attempt in range(LOCKED_TRIES):
            try:
                with transaction.atomic():
                    DistrictQuarterPrice.objects.filter(city=city, unit_type=unit_type, district__in=batch).delete()
                    DistrictQuarterPrice.objects.bulk_create(new)
                return True
            except OperationalError:
                if attempt == LOCKED_TRIES - 1:
                    raise
                time.sleep(random.uniform(5.0, 10.0))

    def _save_indicators(self, city, points, fetched_at):
        """Replace the city's own figures with the ones just read."""
        if not points:
            return
        new = [
            CityIndicator(
                city=city, key=point["key"][:80], label=point["label"][:150], period=point["period"],
                value=point["value"], change=point["change"], count=point["count"], fetched_at=fetched_at,
            )
            for point in points
        ]
        for attempt in range(LOCKED_TRIES):
            try:
                with transaction.atomic():
                    CityIndicator.objects.filter(city=city, key__in={point["key"][:80] for point in points}).delete()
                    CityIndicator.objects.bulk_create(new)
                return
            except OperationalError:
                if attempt == LOCKED_TRIES - 1:
                    raise
                time.sleep(random.uniform(5.0, 10.0))

    def _get(self, client, url):
        """The page's text, or None when the site has no such page. Slow answers and server
        errors are tried again; a refusal is not."""
        error = None
        for attempt in range(TRIES):
            if attempt:
                time.sleep(random.uniform(5.0, 10.0))
            try:
                response = client.get(url)
            except httpx.HTTPError as failure:
                error = failure
                continue
            if response.status_code in REFUSALS:
                raise Refused(f"منصة المؤشرات العقارية رفضت الطلب (HTTP {response.status_code})")
            if response.status_code == 404:
                return None
            if response.status_code >= 500:
                error = httpx.HTTPStatusError("server error", request=response.request, response=response)
                continue
            response.raise_for_status()
            if was_rejected(response.text):
                raise Refused("منصة المؤشرات العقارية رفضت الطلب (جدار الحماية)")
            return response.text
        raise error
