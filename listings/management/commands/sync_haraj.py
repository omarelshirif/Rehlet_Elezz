"""Real-estate posts from Haraj, in the cities chosen on the sync page.

Haraj lists posts newest update first, so each run reads pages until it reaches what the last
run already saw: a month back the first time in a city, then only what changed since. Haraj
has no way to ask whether one post is still up, so a post that no run has seen for a month is
taken out here, and the daily source check leaves Haraj posts alone.

A refusal (403 or 429) ends the run at once; nothing is retried against it.
"""
import random
import time
from collections import Counter

import httpx
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError
from django.utils import timezone

from listings.customers import seeker_kind
from listings.haraj import EXTERNAL_ID_PREFIX, is_request, listing_fields, plain, request_fields
from listings.models import Customer, Property, PropertyImage, PropertyRequest, SyncProgress
from listings.request_wishes import wishes_from_note
from listings.sync_city import HARAJ, progress_for, region_of, same_city, selected_cities
from listings.sync_runner import (
    LOOKBACK, checkpoint_may_move, error_kind, failed_part, price_change_note, recent_cutoff, result_line,
    save_synced, source_datetime,
)

TASK = "haraj"
GRAPHQL_URL = "https://graphql.haraj.com.sa/"
# Said plainly, as the Aqar sync does, instead of posing as a browser.
USER_AGENT = "RehletElezzSync/1.0"
REAL_ESTATE_TAG = "حراج العقار"
FETCH_ADS = """
query FetchAds($page: Int, $tag: String, $city: String) {
  posts(page: $page, tag: $tag, city: $city) {
    items { id title postDate updateDate authorUsername authorId URL bodyTEXT city geoNeighborhood tags imagesList }
    pageInfo { hasNextPage }
  }
}
"""
# About a thousand posts a city, far more than an hour brings.
MAX_PAGES = 50
MAX_PHOTOS = 10
SERVER_ERRORS = {500, 502, 503, 504}
SERVER_ERROR_TRIES = 3
LOCKED_TRIES = 4


class Refused(Exception):
    """Haraj said no or asked us to slow down: stop, and carry on next run."""


class Command(BaseCommand):
    help = "سحب إعلانات العقار من حراج في المدن المختارة"
    # The city being pulled; handle() sets it for each chosen city in turn.
    city = None
    failure = None
    _districts_of = None
    _districts = {}

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=None, help="أقصى عدد إعلانات لكل مدينة (للتجربة، ولا يحفظ التقدم)")

    def handle(self, *args, **options):
        self.limit = options.get("limit")
        self.item_errors = Counter()
        self.failed_ids = set()
        totals = Counter()
        cities = selected_cities(HARAJ)
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            for city in cities:
                self._sync_city(client, city, totals)
                # A refusal won't clear for the next city either.
                if self.failure:
                    break

        requests_seen = totals["requests_saved"] or totals["requests_updated"]
        summary = result_line(
            "إعلانات حراج", f"جديد {totals['saved']}", f"محدّث {totals['updated']}",
            totals["untyped"] and f"بلا نوع أو غرض واضح {totals['untyped']}",
            requests_seen and (
                f"طلبات «مطلوب» جديدة {totals['requests_saved']} ومحدّثة {totals['requests_updated']}"
                f" (قابل للمطابقة {totals['requests_matchable']})"
            ),
            totals["requests_unnamed"] and f"طلبات بلا صاحب {totals['requests_unnamed']}",
            totals["ended"] and f"انتهى {totals['ended']}",
            failed_part(self.item_errors),
        )
        if self.failure:
            raise CommandError(f"{self.failure} | {summary}")
        self.stdout.write(self.style.SUCCESS(summary))

    def _sync_city(self, client, city, totals):
        """One city's posts. Its checkpoint moves only when every page was read and saved, or
        when the only posts that failed are ones that fail cycle after cycle."""
        self.city = city
        started = timezone.now()
        progress = progress_for(TASK, city)
        cutoff = recent_cutoff(progress, started)
        self.stdout.write(f"📍 السحب من مدينة: {city.name}")
        errors_before = sum(self.item_errors.values())
        self.failed_ids = set()

        finished = self._read_posts(client, cutoff, totals)
        if not finished or self.limit is not None:
            return
        if not checkpoint_may_move(TASK, city, self.failed_ids, sum(self.item_errors.values()) - errors_before):
            return
        SyncProgress.objects.filter(pk=progress.pk).update(checkpoint=started)
        totals["ended"] += self._retire_unseen(started)

    def _read_posts(self, client, cutoff, totals):
        """Reads pages until it reaches posts older than the cutoff. False when it had to stop early."""
        taken = 0
        for page in range(1, MAX_PAGES + 1):
            try:
                posts, has_next = self._fetch_page(client, page)
            except Refused as refusal:
                self.failure = f"{self.city.name}: {refusal}"
                return False
            except (httpx.HTTPError, ValueError) as error:
                self.failure = f"{self.city.name}: تعذر جلب الصفحة {page} من حراج ({type(error).__name__})"
                return False
            if not posts:
                return True

            updated_dates = [source_datetime(post.get("updateDate")) or source_datetime(post.get("postDate")) for post in posts]
            if all(date is not None and date < cutoff for date in updated_dates):
                self.stdout.write("✅ وصلنا لإعلانات أقدم من المطلوب.")
                return True

            for post, updated in zip(posts, updated_dates):
                if updated is not None and updated < cutoff:
                    continue
                if not post.get("id") or not same_city(post.get("city"), self.city.name):
                    continue
                if is_request(post):
                    try:
                        self._save_request(post, totals)
                    except Exception as error:  # One bad post mustn't stop the rest.
                        self.stdout.write(self.style.ERROR(f"   ❌ {post.get('id')}: {error}"))
                        self.item_errors[error_kind(error)] += 1
                        self.failed_ids.add(post.get("id"))
                    continue
                fields = listing_fields(post)
                if fields is None:
                    totals["untyped"] += 1
                    continue
                # Under the chosen city's own spelling, the one its posts are later looked up by.
                fields["city"] = self.city.name
                try:
                    created = self._save_retrying(client, post, fields)
                    totals["saved" if created else "updated"] += 1
                except Exception as error:  # One bad post mustn't stop the rest.
                    self.stdout.write(self.style.ERROR(f"   ❌ {post.get('id')}: {error}"))
                    self.item_errors[error_kind(error)] += 1
                    self.failed_ids.add(post.get("id"))
                taken += 1
                if self.limit is not None and taken >= self.limit:
                    self.stdout.write(f"🎯 وصلنا للحد المطلوب ({self.limit}).")
                    return False

            self.stdout.write(f"📄 {self.city.name}: صفحة {page}")
            if not has_next:
                return True
            time.sleep(random.uniform(4.0, 8.0))
        return True

    def _fetch_page(self, client, page):
        """One page of posts and whether another follows. A server error gets a few more tries."""
        variables = {"page": page, "tag": REAL_ESTATE_TAG, "city": self.city.name}
        for attempt in range(1, SERVER_ERROR_TRIES + 1):
            response = client.post(
                GRAPHQL_URL,
                params={"queryName": "FetchAds"},
                json={"query": FETCH_ADS, "variables": variables},
                headers={"user-agent": USER_AGENT, "accept": "application/json"},
            )
            if response.status_code in (401, 403, 429):
                raise Refused(f"حراج رفض الطلب ({response.status_code})، توقف السحب والباقي في التشغيل التالي")
            if response.status_code in SERVER_ERRORS and attempt < SERVER_ERROR_TRIES:
                time.sleep(random.uniform(8.0, 15.0))
                continue
            if response.status_code != 200:
                raise Refused(f"حراج رد بكود {response.status_code}")
            body = response.json()
            posts = ((body.get("data") or {}).get("posts") or {}) if isinstance(body, dict) else {}
            if not isinstance(posts.get("items"), list):
                problems = body.get("errors") if isinstance(body, dict) else None
                detail = str(problems[0].get("message"))[:120] if problems else "رد بلا إعلانات"
                raise Refused(f"رد غير متوقع من حراج ({detail})")
            return posts["items"], bool((posts.get("pageInfo") or {}).get("hasNextPage"))
        raise Refused("حراج لا يرد")

    def _save_retrying(self, client, post, fields):
        """The other syncs write at the same time, and SQLite lets one writer in at once."""
        for attempt in range(1, LOCKED_TRIES + 1):
            try:
                return self._save(client, post, fields)
            except OperationalError as error:
                if "locked" not in str(error) or attempt == LOCKED_TRIES:
                    raise
                time.sleep(attempt * 2)

    def _save(self, client, post, fields):
        external_id = f"{EXTERNAL_ID_PREFIX}{post['id']}"
        # Seen now: a post no run sees for a month is taken out. Beyond that stamp only what
        # differs from the stored row is written, and what an employee corrected stays.
        fields = {**fields, "source_checked_at": timezone.now()}
        saved = save_synced(Property, {"external_id": external_id}, fields)
        prop = saved.row
        if "price_display" in saved.changed:
            self.stdout.write(price_change_note(saved))
        if "images" not in prop.staff_edited_fields and not prop.images.exists():
            self._download_photos(client, prop, post)
        return saved.created

    def _save_request(self, post, totals):
        """A "مطلوب" post is a customer asking, so it is kept as a request under whoever posted it."""
        author_id = str(post.get("authorId") or "").strip()
        if not author_id:
            totals["requests_unnamed"] += 1
            return
        fields = request_fields(post, self._known_districts())
        # Haraj shows no number here, so the account is who the customer is until one is known.
        customer, _ = Customer.objects.get_or_create(
            external_id=f"{EXTERNAL_ID_PREFIX}{author_id}",
            defaults={
                "name": str(post.get("authorUsername") or "عميل من حراج").strip()[:200],
                # A tenant for a post asking to rent; unsaid, the model's own default.
                "identity": Customer.SEEKER, **seeker_kind(fields["purpose"]),
            },
        )
        request_obj, created, _ = save_synced(
            PropertyRequest, {"external_id": f"{EXTERNAL_ID_PREFIX}{post['id']}"},
            {
                **fields, "customer": customer, "city": self.city.name, "region": region_of(self.city.name),
                "source_checked_at": timezone.now(),
            },
        )
        # What the post says plainly about rooms, where neither it nor the staff said before.
        wishes = {
            field: value for field, value in wishes_from_note(request_obj.customer_note).items()
            if getattr(request_obj, field) is None
        }
        if wishes:
            for field, value in wishes.items():
                setattr(request_obj, field, value)
            request_obj.save(update_fields=list(wishes))
        totals["requests_saved" if created else "requests_updated"] += 1
        if fields["property_type"] and fields["purpose"] and fields["district"]:
            totals["requests_matchable"] += 1

    def _known_districts(self):
        """This city's districts as the listings already saved spell them, read once a city."""
        if self._districts_of != self.city.name:
            names = (
                Property.objects.filter(city=self.city.name).exclude(district="")
                .order_by().values_list("district", flat=True).distinct()
            )
            self._districts = {plain(name): name for name in names if plain(name) != plain(self.city.name)}
            self._districts_of = self.city.name
        return self._districts

    def _download_photos(self, client, prop, post):
        urls = [url for url in post.get("imagesList") or [] if isinstance(url, str) and url.startswith("https://")]
        for number, url in enumerate(urls[:MAX_PHOTOS], start=1):
            try:
                response = client.get(url, headers={"user-agent": USER_AGENT}, timeout=15.0)
                if response.status_code == 200 and response.headers.get("content-type", "").startswith("image/"):
                    PropertyImage.objects.create(
                        property=prop, image=ContentFile(response.content, name=f"haraj_{post['id']}_img_{number}.jpg"),
                    )
            except httpx.HTTPError:
                pass  # A photo that didn't download mustn't stop the post.
            time.sleep(random.uniform(0.2, 0.6))

    def _retire_unseen(self, now):
        """This city's Haraj posts and requests that no run has seen for a month are no longer up."""
        return sum(
            model.objects.filter(
                external_id__startswith=EXTERNAL_ID_PREFIX, city=self.city.name, is_active=True,
                source_checked_at__lt=now - LOOKBACK,
            ).update(is_active=False, source_ended_at=now, matched_at=None)
            for model in (Property, PropertyRequest)
        )
