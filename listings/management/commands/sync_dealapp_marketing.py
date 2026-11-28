"""Owners' and brokers' listings from DealApp's marketplace, in the cities chosen on the sync page.

Owners' listings ("عقارات الملاك") are owners asking for their property to be marketed; brokers'
listings ("عقارات الوسطاء") are brokers offering a share of the commission to whoever sells.
Both are saved as properties, so the smart matching treats them like any other listing, and
the match lists can show each kind on its own.

An owner's listing whose owner accepted this account's marketing proposal becomes one of our
own listings, with the owner as its customer, for as long as that stands. When the proposal
ends or is withdrawn it is an owner's listing again, and when it leaves DealApp's list it ends
like any other. A listing staff made ours by hand is left with our listings either way.

Each hourly run reads only what's new. Once a day a run reads both lists to the end, and
listings that left a list are taken out: an owner's listing ends, and a broker's goes back to
being an ordinary ad, which the daily source check then confirms or ends. Each city keeps its
own progress, and only a city's own listings are taken out after reading its lists.
"""
import random
import re
import time
from collections import Counter
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError
from django.utils import timezone

from listings.customers import claim_phone, customer_for_phone
from listings.listing_kind import kind_offered
from listings.matcher import refresh_latest_match
from listings.models import Customer, Property, PropertyImage, PropertyMatch, PropertyVideo, SyncProgress
from listings.phones import normalize_phone
from listings.photo_files import is_photo
from listings.source_keys import DEALAPP as DEALAPP_KEY, get_key, mark_refused
from listings.sync_city import DEALAPP, progress_for, same_city, selected_cities
from listings.sync_runner import (
    OVERLAP, describe_item_errors, error_kind, failed_part, parse_api_datetime, result_line, save_synced,
)
from listings.videos import (
    MAX_VIDEO_BYTES, MAX_VIDEOS_PER_PROPERTY, VIDEO_EXTENSIONS as PLAYABLE_EXTENSIONS, looks_like_video, video_problem,
)

from .sync_ads import KEY_REFUSED, REFUSAL_NOTES, dealapp_refusal, get_random_headers, responsible_contact

TASK = "marketing"
API = "https://api.dealapp.sa/production/"
FEEDS = (
    # (listing kind, endpoint, extra parameters, where an employee finds it on DealApp)
    (Property.OWNER, "marketing-requests", {}, "https://dealapp.sa/ar/tabs/marketplace/owners-properties"),
    (Property.BROKER, "broker-marketing-requests", {"type": "NEW"}, None),
)
PAGE_SIZE = 10
# DealApp refuses pages far down a list; this is well past either list in Riyadh, its largest.
MAX_PAGES = 400
FULL_SCAN_EVERY = timedelta(days=1)
MAX_GONE_SHARE = 0.3
LOCKED_TRIES = 4
MIN_GONE_TO_DOUBT = 20
PURPOSES = {"BUY": "للبيع", "SALE": "للبيع", "RENT": "للإيجار"}
RENT_PERIODS = {"DAILY": "daily", "MONTHLY": "monthly", "ANNUALLY": "annual"}


class RateLimited(Exception):
    """DealApp asked us to slow down twice in a row: stop and carry on next run."""


def ad_link(kind, ad_id, list_page):
    return list_page or f"https://dealapp.sa/ar/ad-details/{ad_id}"


VIDEO_EXTENSIONS = (".mp4", ".mov", ".m4v", ".webm", ".avi", ".3gp", ".mkv")


def numbered_photos(ad):
    """Every photo on the listing as (number, url), main one first. Videos are left out:
    those marked as videos, and untyped ones whose file is a video. An untyped video keeps
    its number so the photos after it keep the numbers they were saved under."""
    media = ad.get("media") or {}
    items = [media.get("main") or {}] + [item for item in media.get("extra") or [] if isinstance(item, dict)]
    urls = [item["url"] for item in items if item.get("url") and item.get("type") in (None, "IMAGE")]
    return [(number, url) for number, url in enumerate(urls, start=1)
            if not urlsplit(url).path.lower().endswith(VIDEO_EXTENSIONS)]


def photo_numbers(ad_id, names):
    """Which of a listing's photos are already saved, by the number in their file name."""
    pattern = re.compile(rf"mkt_{re.escape(ad_id)}_img_(\d+)")
    return {int(found.group(1)) for found in map(pattern.search, names) if found}


def listed_videos(ad):
    """The listing's videos as (file name to save under, url): those marked as videos, and
    untyped ones whose file is a video. Named after the file at DealApp, so a video is
    recognised as already saved whatever its place on the listing."""
    media = ad.get("media") or {}
    items = [media.get("main") or {}] + [item for item in media.get("extra") or [] if isinstance(item, dict)]
    videos = []
    for item in items:
        url = item.get("url") or ""
        path = urlsplit(url).path
        if url and (item.get("type") == "VIDEO" or item.get("type") is None and path.lower().endswith(VIDEO_EXTENSIONS)):
            stem = re.sub(r"[^0-9A-Za-z]+", "", Path(path).stem)[-40:] or str(len(videos) + 1)
            videos.append((f"mkt_{ad.get('_id')}_vid_{stem}", url))
    return videos


def video_suffix(url, head):
    """The extension to save a video under: its own when it's one a listing takes, otherwise
    from what the file is (DealApp has QuickTime videos named ".qt")."""
    suffix = Path(urlsplit(url).path).suffix.lower()
    if suffix in PLAYABLE_EXTENSIONS:
        return suffix
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    return ".mov" if head[8:12] == b"qt  " else ".mp4"


def has_ads_sync_photos(ad_id, names):
    """A broker listing first synced as an ad already has every photo, saved by the ads sync."""
    return any(f"ad_{ad_id}_img_" in name for name in names)


def listing_fields(kind, item, list_page):
    """What a property row stores for one entry of either list."""
    ad = item.get("ad") or {}
    price = ad.get("price") or 0
    fields = {
        "title": "",  # Property.save() builds it from type, purpose and district.
        "property_type": kind_offered(ad.get("title"), (ad.get("propertyType") or {}).get("propertyType_ar", "")),
        "price_display": f"{float(price):,.0f}" if price else "0",
        "area": float(ad["area"]) if ad.get("area") else None,
        "city": (ad.get("city") or {}).get("name_ar", ""),
        "district": (ad.get("district") or {}).get("name_ar", ""),
        "purpose": PURPOSES.get(ad.get("purpose", ""), "غير محدد"),
        "rent_period": RENT_PERIODS.get(ad.get("rentType"), ""),
        "description": ad.get("description") or "",
        "link": ad_link(kind, ad.get("_id"), list_page),
        "listing_kind": kind,
        "is_active": True,
        "source_ended_at": None,
    }
    listed = parse_api_datetime(item.get("createdAt"))
    if listed:
        fields["listed_at"] = listed
    if kind == Property.BROKER:
        rega = ad.get("regaRawData") or {}
        advertiser = ad.get("advertiser") or {}
        fields.update({
            "commission_share": item.get("commissionSharePercentage"),
            "license_number": ad.get("adLicenseNumber") or rega.get("adLicenseNumber") or None,
            **({"advertiser_name": advertiser["name"][:255]} if advertiser.get("name") else {}),
            **({"advertiser_phone": normalize_phone(advertiser["phone"])} if advertiser.get("phone") else {}),
            **responsible_contact(rega),
        })
    else:
        # DealApp hands an owner's number over only once the owner accepted this account's
        # marketing proposal; until then the list has it empty.
        phone = normalize_phone(item.get("ownerPhone"))
        if phone:
            name = str((item.get("createdBy") or {}).get("name") or "").strip()
            fields.update({"advertiser_phone": phone, **({"advertiser_name": name[:255]} if name else {})})
    return fields


def accepted(item):
    """Whether the owner took this account's marketing proposal: the listing is ours to market."""
    proposal = item.get("proposal")
    return isinstance(proposal, dict) and str(proposal.get("status") or "").upper() == "ACCEPTED"


def owner_customer(item, phone):
    """The owner as a customer of ours. The number is who a customer is, so one already on
    file under it is the same person."""
    creator = item.get("createdBy") or {}
    name = str(creator.get("name") or "").strip()[:200] or "عميل"
    client_id = str(creator.get("_id") or "")
    known = Customer.objects.filter(external_id=client_id).first() if client_id else None
    if known and not known.phone:
        # Already here from a request of theirs, which came without the number.
        return claim_phone(known, phone) or known
    new_id = {"external_id": client_id} if client_id and not known else {}
    return customer_for_phone(phone, name, "dealapp", customer_type="owner", identity=Customer.OWNER, **new_id)


class Command(BaseCommand):
    help = "سحب عقارات الملاك وعقارات الوسطاء من ديل أب في المدن المختارة"
    # The city being pulled; handle() sets it for each chosen city in turn.
    city = None
    failure = None
    token = ""

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=None, help="أقصى عدد عقارات لكل قائمة (للتجربة)")

    def handle(self, *args, **options):
        self.token = get_key(DEALAPP_KEY)
        if not self.token:
            raise CommandError("مفتاح ديل أب غير محفوظ، أضفه من صفحة المزامنة")
        self.limit = options.get("limit")
        self.item_errors = Counter()
        self.photo_failures = Counter()
        self.video_failures = Counter()
        self.moved_to_ours = 0
        self.handed_back = 0
        self.ended_ours = 0
        cities = selected_cities(DEALAPP)
        if not cities:
            self.stdout.write("ℹ️ لا توجد مدينة مختارة متاحة في ديل أب، لم يُسحب شيء.")
            return

        totals = Counter()
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            for city in cities:
                self._sync_city(client, city, totals)
                # A refused token or a rate limit won't clear for the next city either.
                if self.failure:
                    break

        def not_loaded(what, failures, ending=""):
            return failures and f"{what} لم تُحمَّل {sum(failures.values())} ({describe_item_errors(failures)}){ending}"

        summary = result_line(
            "عقارات الملاك والوسطاء", f"جديد {totals['saved']}", f"محدّث {totals['updated']}",
            self.moved_to_ours and f"انتقل إلى عقاراتنا بعد قبول المالك {self.moved_to_ours}",
            self.handed_back and f"خرج من عقاراتنا بعد انتهاء العرض {self.handed_back}",
            self.ended_ours and f"انتهى من عقاراتنا بعد خروجه من ديل أب {self.ended_ours}",
            failed_part(self.item_errors),
            not_loaded("صور", self.photo_failures, " وتُستكمل في التشغيل التالي"),
            not_loaded("فيديوهات", self.video_failures),
        )
        if self.failure:
            raise CommandError(f"{self.failure} | {summary}")
        self.stdout.write(self.style.SUCCESS(summary))

    def _sync_city(self, client, city, totals):
        """Both lists for one city. Its progress moves only when neither list failed."""
        self.city = city
        started = timezone.now()
        progress = progress_for(TASK, city)
        full_scan = self.limit is None and (
            progress.last_full_scan_at is None or started - progress.last_full_scan_at >= FULL_SCAN_EVERY
        )
        cutoff = None if full_scan or progress.checkpoint is None else progress.checkpoint - OVERLAP
        self.stdout.write(f"📍 {city.name}: " + ("🔁 قراءة القائمتين للآخر" if full_scan else "🆕 قراءة الجديد فقط"))

        for kind, endpoint, extra, list_page in FEEDS:
            seen, finished = self._read_feed(client, kind, endpoint, extra, list_page, cutoff, totals)
            if full_scan and finished and seen:
                self._retire_missing(kind, seen)
        if self.failure or self.limit is not None:
            return
        updates = {"checkpoint": started}
        if full_scan:
            updates["last_full_scan_at"] = started
        SyncProgress.objects.filter(pk=progress.pk).update(**updates)

    # ──────────────────────────────────────────────────────────────

    def _read_feed(self, client, kind, endpoint, extra, list_page, cutoff, totals):
        """Reads one list page by page. Returns the ad ids it saw and whether it got to the end."""
        label = "الملاك" if kind == Property.OWNER else "الوسطاء"
        seen = set()
        taken = 0
        for page in range(1, MAX_PAGES + 1):
            try:
                data = self._get(client, endpoint, {
                    "page": page, "limit": PAGE_SIZE, "city": self.city.dealapp_id, **extra,
                })
            except RateLimited:
                self.failure = f"ديل أب طلب التمهل أثناء قائمة {label}، الباقي في التشغيل التالي"
                return seen, False
            except CommandError as error:
                self.failure = str(error)
                return seen, False
            rows = data.get("data") or []
            if not rows:
                return seen, True
            for item in rows:
                ad = item.get("ad") or {}
                ad_id = str(ad.get("_id") or "")
                if not ad_id or not same_city((ad.get("city") or {}).get("name_ar"), self.city.name):
                    continue
                created = parse_api_datetime(item.get("createdAt"))
                if cutoff is not None and created is not None and created < cutoff:
                    self.stdout.write(f"✅ {label}: وصلنا لما سبق سحبه.")
                    return seen, False
                seen.add(ad_id)
                try:
                    created_row = self._save_retrying(client, kind, ad_id, item, list_page)
                    totals["saved" if created_row else "updated"] += 1
                except Exception as error:  # One bad entry mustn't stop the rest.
                    self.stdout.write(self.style.ERROR(f"   ❌ {ad_id}: {error}"))
                    self.item_errors[error_kind(error)] += 1
                taken += 1
                if self.limit is not None and taken >= self.limit:
                    return seen, False
            self.stdout.write(f"📄 {label}: صفحة {page} من {data.get('totalPages') or '?'}")
            if not data.get("hasNextPage", True):
                return seen, True
            time.sleep(random.uniform(3.0, 6.0))
        return seen, False

    def _get(self, client, endpoint, params):
        """One list page. A 429 waits as long as DealApp asks and tries once more."""
        for attempt in range(2):
            response = client.get(API + endpoint, params=params, headers=get_random_headers(self.token))
            if response.status_code == 200:
                return response.json()
            if response.status_code in (401, 403):
                # A 403 is the key only when the key itself has run out; otherwise it is the
                # account's review or its view limit, and a new key would change nothing.
                refusal = dealapp_refusal(response, self.token)
                if refusal == KEY_REFUSED:
                    mark_refused(DEALAPP_KEY)
                raise CommandError(REFUSAL_NOTES[refusal])
            if response.status_code == 429 and attempt == 0:
                try:
                    wait = min(max(float(response.headers.get("retry-after", "")), 1.0), 120.0)
                except ValueError:
                    wait = random.uniform(30.0, 60.0)
                self.stdout.write(self.style.WARNING(f"⏳ ديل أب طلب التمهل، انتظار {wait:.0f} ثانية"))
                time.sleep(wait)
                continue
            if response.status_code == 429:
                raise RateLimited()
            raise CommandError(f"ديل أب رد بكود {response.status_code} على {endpoint}")
        raise RateLimited()

    def _save_retrying(self, client, kind, ad_id, item, list_page):
        """The other syncs write at the same time, and SQLite lets one writer in at once."""
        for attempt in range(1, LOCKED_TRIES + 1):
            try:
                return self._save(client, kind, ad_id, item, list_page)
            except OperationalError as error:
                if "locked" not in str(error) or attempt == LOCKED_TRIES:
                    raise
                time.sleep(attempt * 2)

    def _save(self, client, kind, ad_id, item, list_page):
        fields = listing_fields(kind, item, list_page)
        moved = False
        if kind == Property.OWNER:
            current = Property.objects.filter(external_id=ad_id).values(
                "listing_kind", "is_agency_property", "owner_accepted",
            ).first()
            if accepted(item):
                # Ours while that stands: with our own listings, which are a tab of the ads page.
                fields.update({"listing_kind": Property.AD, "is_agency_property": True, "owner_accepted": True})
                if fields.get("advertiser_phone"):
                    fields["owner"] = owner_customer(item, fields["advertiser_phone"])
                moved = current is None or current["listing_kind"] != Property.AD
            elif current and current["owner_accepted"]:
                # The proposal ended or was withdrawn: an owner's listing again, like the rest of the list.
                fields.update({"is_agency_property": False, "owner_accepted": False})
                moved = True
                self.handed_back += 1
            elif current and current["is_agency_property"]:
                fields["listing_kind"] = Property.AD  # staff made it ours: it stays with our listings
        # Both lists are read to the end every day: only what differs from the stored row is
        # written, so a listing that hasn't changed isn't sent back to the matching queue.
        prop, created, _ = save_synced(Property, {"external_id": ad_id}, fields)
        if moved:
            self.moved_to_ours += prop.is_agency_property
            # Each match list counts one kind of listing, and this one just changed lists.
            refresh_latest_match(set(PropertyMatch.objects.filter(property=prop).values_list("request_id", flat=True)))
        if "images" not in prop.staff_edited_fields:
            # Every photo on the listing; a later run fills in any that didn't download.
            names = list(prop.images.values_list("image", flat=True))
            saved = photo_numbers(ad_id, names)
            missing = [(number, url) for number, url in numbered_photos(item.get("ad") or {}) if number not in saved]
            if missing and not has_ads_sync_photos(ad_id, names):
                self._download_photos(client, prop, ad_id, missing)
        # Our own listings take their videos too: some owners post a video and no photo.
        if prop.is_agency_property and "videos" not in prop.staff_edited_fields:
            self._download_videos(client, prop, listed_videos(item.get("ad") or {}))
        return created

    def _download_videos(self, client, prop, named_urls):
        saved = list(prop.videos.values_list("video", flat=True))
        for name, url in named_urls:
            if any(name in saved_name for saved_name in saved):
                continue
            if len(saved) >= MAX_VIDEOS_PER_PROPERTY:
                break
            content = self._fetch_video(client, url)
            if content is None:
                continue
            file_name = name + video_suffix(url, content[:16])
            if video_problem(file_name, len(content), content[:16]):
                self.video_failures["ليس فيديو صالحًا"] += 1
                continue
            video = PropertyVideo.objects.create(property=prop, video=ContentFile(content, name=file_name))
            saved.append(video.video.name)

    def _fetch_video(self, client, url):
        """The video's bytes, or None when it didn't come or is larger than a listing takes."""
        try:
            # Videos are on another host, so the token isn't sent with them.
            with client.stream("GET", url, headers={"user-agent": get_random_headers("")["user-agent"]}, timeout=120.0) as response:
                if response.status_code != 200:
                    self.video_failures[f"HTTP {response.status_code}"] += 1
                    return None
                chunks, size = [], 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > MAX_VIDEO_BYTES:
                        self.video_failures["أكبر من الحد"] += 1
                        return None
                    chunks.append(chunk)
                return b"".join(chunks)
        except httpx.HTTPError as error:
            self.video_failures[type(error).__name__] += 1
            return None

    def _download_photos(self, client, prop, ad_id, numbered_urls):
        for number, url in numbered_urls:
            try:
                # Photos are on another host, so the token isn't sent with them.
                response = client.get(url, headers={"user-agent": get_random_headers("")["user-agent"]}, timeout=15.0)
                content_type = response.headers.get("content-type", "")
                if response.status_code == 200 and is_photo(content_type, response.content):
                    PropertyImage.objects.create(
                        property=prop, image=ContentFile(response.content, name=f"mkt_{ad_id}_img_{number}.jpg"),
                    )
                elif response.status_code == 200 and (
                    content_type.startswith("video/") or looks_like_video(response.content[:16])
                ):
                    pass  # a video with no type and an unusual file name: not a photo, not a failure
                else:
                    self.photo_failures[f"HTTP {response.status_code}"] += 1
                    if response.status_code == 429:
                        time.sleep(random.uniform(20.0, 40.0))
            except httpx.HTTPError as error:
                self.photo_failures[type(error).__name__] += 1
            time.sleep(random.uniform(0.2, 0.6))

    def _retire_missing(self, kind, seen):
        """After reading a city's whole list: whatever of that city isn't on it any more has left it."""
        listed = Property.objects.filter(listing_kind=kind, is_active=True, city=self.city.name)
        gone = listed.exclude(external_id__in=seen)
        # A list that came back far shorter than usual is more likely a bad answer than a mass exit.
        if gone.count() > max(MIN_GONE_TO_DOUBT, listed.count() * MAX_GONE_SHARE):
            self.stdout.write(self.style.WARNING("⚠️ عدد كبير غير طبيعي اختفى من القائمة، تم التجاهل هذه المرة."))
            return
        now = timezone.now()
        if kind == Property.OWNER:
            count = gone.update(is_active=False, source_ended_at=now, matched_at=None)
            self.stdout.write(f"🔚 الملاك: انتهى {count}")
            # Ours by the owner's acceptance are on this list too, and end with it like the rest.
            ours = Property.objects.filter(owner_accepted=True, is_active=True, city=self.city.name)
            ended = ours.exclude(external_id__in=seen).update(is_active=False, source_ended_at=now, matched_at=None)
            self.ended_ours += ended
            if ended:
                self.stdout.write(f"🔚 عقاراتنا: انتهى {ended} بعد خروجه من قائمة الملاك")
        else:
            # Some are public ads too: the daily source check confirms or ends them.
            count = gone.update(listing_kind=Property.AD, source_checked_at=None, matched_at=None)
            self.stdout.write(f"↩️ الوسطاء: رجع {count} لإعلانات عادية")
