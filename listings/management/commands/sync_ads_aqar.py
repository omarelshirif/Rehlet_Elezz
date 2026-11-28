import asyncio
import random
import re
import time
from datetime import timedelta
from urllib.parse import quote

import httpx
from asgiref.sync import sync_to_async
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from listings.districts import clean_district
from listings.maps import aqar_location
from listings.models import Property, PropertyImage, SyncProgress
from listings.sync_city import AQAR, progress_for, same_city, selected_cities
from listings.sync_runner import LOOKBACK, OVERLAP, asave_synced, price_change_note, result_line, source_datetime

# صور Aqar.fm تتوفر كأسماء ملفات فقط عبر GraphQL (حقل imgs) وليست روابط كاملة —
# النمط الفعلي لِـ CDN اتأكد منه بمعاينة صفحة إعلان حقيقية على الموقع
AQAR_IMAGE_BASE_URL = "https://images.aqar.fm/webp/750x0/props/"

# قيم rent_period في عقار. اتأكدنا من 2 و3 بمقارنة الأسعار الفعلية (متوسط 5 آلاف مقابل 59 ألف)
AQAR_RENT_PERIODS = {1: "daily", 2: "monthly", 3: "annual"}


# ======================================================
# Aqar.fm — مزامنة الإعلانات العقارية (بيانات نصية وصور)
# ======================================================

LISTING_BASE_URL = "https://sa.aqar.fm/" + quote("عقارات", safe="") + "/"
GRAPHQL_URL      = "https://sa.aqar.fm/graphql"

# ──────────────────────────────────────────────────────
# Request identity
# ──────────────────────────────────────────────────────
# هوية صريحة بدل انتحال متصفح: الطلبات اللي بتنتحل Chrome اترفضت بـ 403 من Cloudflare،
# وبالهوية دي نفس النقاط بترد عادي.
AQAR_USER_AGENT = "RehletElezzSync/1.0"
TRANSIENT_STATUS = {500, 502, 503, 504}


def get_session_headers() -> dict:
    return {
        "user-agent":      AQAR_USER_AGENT,
        "accept":          "application/json",
        "accept-language": "ar-SA,ar;q=0.9",
        "content-type":    "application/json",
    }


# ──────────────────────────────────────────────────────
# Delay Engine
# ──────────────────────────────────────────────────────

def _gaussian_delay(mean: float, std: float, min_val: float, max_val: float) -> float:
    val = random.gauss(mean, std)
    return max(min_val, min(max_val, val))


async def delay_between_details():
    base = _gaussian_delay(mean=2.0, std=0.5, min_val=1.0, max_val=4.0)
    await asyncio.sleep(base)


async def delay_between_pages():
    base = _gaussian_delay(mean=5.0, std=1.0, min_val=3.0, max_val=8.0)
    await asyncio.sleep(base)


async def delay_micro():
    await asyncio.sleep(_gaussian_delay(mean=0.5, std=0.2, min_val=0.2, max_val=1.5))


# ──────────────────────────────────────────────────────
# Category Map
# ──────────────────────────────────────────────────────
# اتراجعت بمقارنة أوصاف إعلانات فعلية من كل نوع في الرياض. 43 و55 فيهم بيع وإيجار مع بعض،
# فغرضهم "غير محدد" بدل غرض متخمّن يبوظ المطابقة. و26 متساب لأن إعلاناته قليلة ومتفرقة.
AQAR_CATEGORY_MAP: dict[int, dict] = {
    1:  {"ar": "شقة للإيجار",     "type": "شقة",     "purpose": "للإيجار"},
    2:  {"ar": "أرض للبيع",       "type": "أرض",     "purpose": "للبيع"},
    3:  {"ar": "فيلا للبيع",      "type": "فيلا",    "purpose": "للبيع"},
    4:  {"ar": "دور للإيجار",     "type": "دور",     "purpose": "للإيجار"},
    5:  {"ar": "فيلا للإيجار",    "type": "فيلا",    "purpose": "للإيجار"},
    6:  {"ar": "شقة للبيع",       "type": "شقة",     "purpose": "للبيع"},
    7:  {"ar": "عمارة للبيع",     "type": "عمارة",   "purpose": "للبيع"},
    8:  {"ar": "محل للإيجار",     "type": "محل",     "purpose": "للإيجار"},
    10: {"ar": "استراحة للبيع",   "type": "استراحة", "purpose": "للبيع"},
    12: {"ar": "مزرعة للبيع",     "type": "مزرعة",   "purpose": "للبيع"},
    13: {"ar": "استراحة للإيجار", "type": "استراحة", "purpose": "للإيجار"},
    14: {"ar": "مكتب للإيجار",    "type": "مكتب",    "purpose": "للإيجار"},
    15: {"ar": "أرض للإيجار",     "type": "أرض",     "purpose": "للإيجار"},
    16: {"ar": "عمارة للإيجار",   "type": "عمارة",   "purpose": "للإيجار"},
    17: {"ar": "مستودع للإيجار",  "type": "مستودع",  "purpose": "للإيجار"},
    19: {"ar": "غرفة للإيجار",    "type": "غرفة",    "purpose": "للإيجار"},
    20: {"ar": "محل للبيع",       "type": "محل",     "purpose": "للبيع"},
    22: {"ar": "دور للبيع",       "type": "دور",     "purpose": "للبيع"},
    23: {"ar": "شاليه للإيجار",   "type": "شاليه",   "purpose": "للإيجار"},
    25: {"ar": "مستودع للبيع",    "type": "مستودع",  "purpose": "للبيع"},
    27: {"ar": "كشك للإيجار",     "type": "كشك",     "purpose": "للإيجار"},
    43: {"ar": "مبنى استثماري",   "type": "مبنى استثماري", "purpose": "غير محدد"},
    55: {"ar": "محطة وقود",       "type": "محطة وقود", "purpose": "غير محدد"},
    58: {"ar": "استوديو للإيجار", "type": "استوديو", "purpose": "للإيجار"},
}

# ──────────────────────────────────────────────────────
# GraphQL Queries
# ──────────────────────────────────────────────────────
SEARCH_QUERY = """
query FindListings($size: Int!, $from: Int!) {
  Search {
    find(size: $size, from: $from, where: {__WHERE__}) {
      total
      listings {
        id
        category
        city_id
        district_id
        area
        price
        beds
        rooms
        wc
        livings
        create_time
        published_at
        rent_period
        ad_license_number
        has_img
        status
        family
        premium
        location { lat lng }
      }
    }
  }
}
"""

DETAIL_QUERY = """
query GetListing($id: Int!) {
  Listing {
    get(id: $id) {
      id
      uri
      content
      area
      beds
      wc
      livings
      extra_unit
      imgs
      user {
        name
        phone
        company_name
        type
        iam_verified
      }
    }
  }
}
"""


def advertiser_names(user: dict) -> tuple[str, str]:
    """(المعلن، الشخص المسؤول): الإعلان بيعرض اسم الشركة واسم الشخص كل واحد لوحده."""
    person = (user.get("name") or "").strip()
    return (user.get("company_name") or "").strip() or person, person


def aqar_listing_date(item: dict) -> dict:
    """When Aqar says the listing went up: its publish date, else when it was created.
    A missing date leaves what's stored alone."""
    listed = source_datetime(item.get("published_at")) or source_datetime(item.get("create_time"))
    return {"listed_at": listed} if listed else {}


class Command(BaseCommand):
    help = "مزامنة الإعلانات من Aqar.fm (بيانات نصية وصور)"

    PAGE_SIZE = 20
    # What the site last answered when a request gave nothing, for the sync panel.
    last_problem = None
    MAX_ADS   = None   # None = بدون حد (الحد للتجربة فقط ولا يحفظ التقدم)
    DAY       = timedelta(days=1)
    # كل إعلانات آخر 30 يوم بتتراجع مرة في اليوم عشان تتحدث أسعارها
    FULL_SCAN_EVERY = timedelta(days=1)

    _city_map:     dict[int, str] = {}
    _session_hdrs: dict           = {}
    # The city being pulled and its id on the site; set for each chosen city in turn.
    city                          = None
    _target_city_id: int | None   = None

    # ──────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────

    def get_category_info(self, cat_id: int) -> dict:
        return AQAR_CATEGORY_MAP.get(cat_id, {
            "ar": f"عقار ({cat_id})", "type": "عقار", "purpose": "غير محدد",
        })

    def build_title(self, item: dict) -> str:
        cat  = self.get_category_info(item.get("category") or 0)
        city = self._city_map.get(item.get("city_id") or 0, "")
        return cat["ar"] + (f" في {city}" if city else "")

    def extract_district_from_uri(self, uri: str) -> str:
        # The last "حي": an address can open with one too ("حي-شارع-…-حي-العارض-…").
        # A "ضاحية" is named whole, the way listings and requests write it.
        found = re.search(r"^(?:.*[-/])?حي-(.+)$", uri or "") or re.search(r"(?:^|[-/])(ضاحية-.+)$", uri or "")
        if not found:
            return ""
        district = found.group(1)
        # The city follows the district, with its own words joined by dashes too.
        for separator in ("-مدينة-", "-منطقة-", f"-{self.city.name.replace(' ', '-')}"):
            district = district.split(separator)[0]
        return clean_district(district.replace("-", " "))

    def extract_district_from_content(self, content: str) -> str:
        if not content or "," not in content:
            return ""
        try:
            part = content.split(",", 1)[1].strip()
            if part.startswith("حي "):
                part = part[3:].strip()
            part = part.split(",")[0].strip()
            # What follows the first comma is the district only in a short address line;
            # in a written advert it is a piece of the advert.
            return clean_district(part)
        except Exception:
            return ""

    def extract_street_from_uri(self, uri: str) -> str:
        if not uri or "شارع-" not in uri:
            return ""
        try:
            after = uri.split("شارع-", 1)[1]
            for sep in ["-حي-", "-مدينة-", "-منطقة-"]:
                if sep in after:
                    after = after.split(sep)[0]
                    break
            else:
                after = "-".join(after.split("-")[:5])
            return after.replace("-", " ").strip()
        except Exception:
            return ""

    def build_link(self, uri: str | None, ad_id) -> str:
        if uri:
            return "https://sa.aqar.fm/" + quote(uri, safe="-_./")
        return f"https://sa.aqar.fm/property/{ad_id}"

    def format_price(self, raw) -> str:
        try:
            return f"{float(raw):,.0f}" if raw else "0"
        except (TypeError, ValueError, OverflowError):
            return "0"

    def format_area(self, raw):
        try:
            return float(raw) if raw else None
        except (TypeError, ValueError):
            return None

    def format_phone(self, raw) -> str:
        if not raw:
            return ""
        try:
            return str(int(float(raw)))
        except (TypeError, ValueError, OverflowError):
            return str(raw)

    async def _load_cities(self, client: httpx.AsyncClient):
        try:
            hdrs = {
                k: v for k, v in self._session_hdrs.items()
                if k not in ("content-type", "accept-encoding")
            }
            hdrs["accept"] = "application/json"
            resp = await client.get(
                "https://sa.aqar.fm/next-api/cities",
                headers=hdrs,
                timeout=10.0,
            )
            if resp.status_code == 200:
                self._city_map = {
                    int(c["id"]): c["name"]
                    for c in resp.json().get("data", []) if c.get("id")
                }
                self.stdout.write(self.style.SUCCESS(
                    f"🏙️ تم تحميل {len(self._city_map)} مدينة"
                ))
        except Exception as e:
            self.stdout.write(self.style.WARNING(f"⚠️ فشل تحميل المدن: {e}"))

    # ──────────────────────────────────────────────────
    # Entry point
    # ──────────────────────────────────────────────────

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit", type=int, default=None,
            help="تجربة: أقصى عدد إعلانات يتم سحبها، ولا يتم حفظ التقدم",
        )
        parser.add_argument(
            "--budget-minutes", type=int, default=50,
            help="أقصى مدة للتشغيل، والباقي يكمل في التشغيل التالي",
        )

    def handle(self, *args, **options):
        self.MAX_ADS = options.get("limit")
        self.deadline = time.monotonic() + options["budget_minutes"] * 60
        self.total_saved = 0
        self.total_updated = 0
        self.failure = None
        asyncio.run(self.fetch_and_sync_ads())
        if self.failure:
            raise CommandError(self.failure)

    def _out_of_time(self):
        return time.monotonic() >= self.deadline

    def _limit_reached(self):
        return bool(self.MAX_ADS) and (self.total_saved + self.total_updated) >= self.MAX_ADS

    async def fetch_and_sync_ads(self):
        self._session_hdrs = get_session_headers()
        now = timezone.now()

        cities = await sync_to_async(selected_cities)(AQAR)
        if not cities:
            self.stdout.write("ℹ️ لا توجد مدينة مختارة متاحة في عقار، لم يُسحب شيء.")
            return

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            await self._load_cities(client)
            await delay_between_pages()

            # الجديد في كل المدن الأول عشان يوصل كل ساعة، وبعده المراجعة اليومية.
            up_to_date = []
            for city in cities:
                if not self._use_city(city):
                    return
                if self.MAX_ADS:
                    await self._sync_window(client, now - LOOKBACK, now)
                else:
                    progress = await sync_to_async(progress_for)("aqar", city)
                    if await self._sync_new_listings(client, progress, now):
                        up_to_date.append((city, progress))
                if self.failure:
                    return

            # اللي مراجعته أقدم ياخد دوره الأول، عشان مدينة كبيرة ما تاكلش وقت الباقي كل مرة.
            up_to_date.sort(key=lambda pair: pair[1].last_full_scan_at or now - LOOKBACK)
            for city, progress in up_to_date:
                self._use_city(city)
                await self._continue_full_scan(client, progress, now)
                if self.failure:
                    return

        self.stdout.write(self.style.SUCCESS(
            result_line("إعلانات عقار", f"جديد {self.total_saved}", f"محدّث {self.total_updated}")
        ))

    def _use_city(self, city) -> bool:
        """Points the run at a city. Its id is read from the site's own list each run."""
        self.city = city
        # من غير معرّف المدينة مفيش طريقة نحدد السحب، فنقف بدل ما نسحب المملكة كلها
        self._target_city_id = next(
            (cid for cid, name in self._city_map.items() if same_city(name, city.name)),
            None,
        )
        if self._target_city_id is None:
            self.failure = f"تعذر تحديد معرّف مدينة {city.name} من الموقع"
            return False
        self.stdout.write(f"📍 السحب من مدينة: {city.name}")
        return True

    async def _sync_new_listings(self, client, progress, now) -> bool:
        """اللي نزل من آخر تشغيل، بيتسحب الأول عشان الجديد يوصل كل ساعة."""
        start = progress.checkpoint - OVERLAP if progress.checkpoint else now - self.DAY
        if not await self._sync_window(client, start, now):
            return False
        await SyncProgress.objects.filter(pk=progress.pk).aupdate(checkpoint=now)
        return True

    async def _continue_full_scan(self, client, progress, now):
        """مراجعة آخر 30 يوم يوم بيوم، من الأحدث للأقدم، وبتكمل من مكان ما وقفت."""
        if (
            progress.full_scan_cursor is None
            and progress.last_full_scan_at
            and now - progress.last_full_scan_at < self.FULL_SCAN_EVERY
        ):
            return

        oldest = now - LOOKBACK
        cursor = progress.full_scan_cursor or now
        while cursor > oldest:
            start = max(oldest, cursor - self.DAY)
            if not await self._sync_window(client, start, cursor):
                self.stdout.write("⏸️ تُستكمل المراجعة في التشغيل التالي.")
                return
            cursor = start
            await SyncProgress.objects.filter(pk=progress.pk).aupdate(full_scan_cursor=cursor)

        await SyncProgress.objects.filter(pk=progress.pk).aupdate(full_scan_cursor=None, last_full_scan_at=now)
        self.stdout.write("✅ اكتملت مراجعة آخر 30 يوم.")

    async def _sync_window(self, client, start, end) -> bool:
        """كل إعلانات الفترة [start, end). بترجع True لو الفترة خلصت بالكامل."""
        current_from = 0
        while True:
            if self._limit_reached():
                self.stdout.write("🔢 وصلنا للحد الأقصى المطلوب.")
                return False
            if self._out_of_time():
                self.stdout.write("⏱️ انتهت مدة التشغيل.")
                return False

            page_data = await self._fetch_search_page(client, current_from, start, end)
            find_result = ((page_data or {}).get("data") or {}).get("Search", {}).get("find")
            if not find_result:
                self.failure = f"فشل جلب الإعلانات من عقار ({self.last_problem or 'رد فارغ من الموقع'})"
                return False

            ads_list = find_result.get("listings") or []
            if not ads_list:
                return True

            # لو الموقع رجّع مدن تانية يبقى الفلتر مش شغال، فنقف بدل ما نلف على المملكة كلها
            if any(item.get("city_id") != self._target_city_id for item in ads_list):
                self.failure = f"أعاد الموقع إعلانات من خارج {self.city.name}، فلتر المدينة لا يعمل"
                return False

            self.stdout.write(
                f"📄 {start:%m-%d %H:%M} → {end:%m-%d %H:%M}: "
                f"{current_from}/{find_result.get('total', 0):,}"
            )

            # ── المرحلة 1: حفظ البيانات الأساسية ──────────
            to_enrich: list[int] = []
            for item in ads_list:
                ad_id = str(item.get("id") or "")
                if not ad_id:
                    continue
                try:
                    if await self._save_listing(item, ad_id):
                        to_enrich.append(int(ad_id))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"  ❌ {ad_id}: {e}"))
                if self._limit_reached():
                    break

            # ── المرحلة 2: إثراء تفاصيل الإعلان ───────
            for ad_id in to_enrich:
                await self._enrich_listing(client, ad_id)
                await delay_between_details()

            current_from += self.PAGE_SIZE
            if current_from >= (find_result.get("total") or 0):
                return True
            await delay_between_pages()

    async def _save_listing(self, item: dict, ad_id: str) -> bool:
        """بتحفظ الإعلان وبترجع True لو محتاج يتجاب تفاصيله."""
        cat = self.get_category_info(item.get("category") or 0)
        changing_fields = {
            "title":         self.build_title(item),
            "property_type": cat["type"],
            "purpose":       cat["purpose"],
            "price_display": self.format_price(item.get("price")),
            "area":          self.format_area(item.get("area")),
            "rooms":         item.get("beds") or None,
            "bathrooms":     item.get("wc") or None,
            "livings":       item.get("livings") or None,
            "rent_period":   AQAR_RENT_PERIODS.get(item.get("rent_period"), ""),
            "license_number": item.get("ad_license_number") or None,
            # ظهوره في البحث معناه إنه متاح، حتى لو الفحص كان حسبه منتهي
            "is_active":     True,
            "source_ended_at": None,
            **aqar_listing_date(item),
            **aqar_location(item),
        }
        # التفاصيل (الحي والوصف والرابط) بتتملي من طلب منفصل، فمتتمسحش مع كل تحديث
        # Only what differs from the stored row is written: the daily review sees a month of
        # listings again, and an unchanged one must not go back to the matching queue.
        saved = await asave_synced(
            Property, {"external_id": ad_id}, changing_fields,
            create_fields={**changing_fields, "city": self._city_map.get(item.get("city_id") or 0, "")},
        )
        obj = saved.row
        if saved.created:
            self.total_saved += 1
            self.stdout.write(self.style.SUCCESS(f"  🆕 {obj.title} | {obj.price_display} ر.س"))
            return True
        self.total_updated += 1
        if "price_display" in saved.changed:
            self.stdout.write(price_change_note(saved))
        needs_images = "images" not in obj.staff_edited_fields and not await obj.images.aexists()
        # الإعلانات القديمة بتتحفظ من غير اسم الشخص، فبتكمل لما البحث يوصلها.
        needs_person = not obj.agent_name and "agent_name" not in obj.staff_edited_fields
        return not obj.district or needs_images or needs_person

    # ──────────────────────────────────────────────────
    # إثراء إعلان واحد (تفاصيل نصية)
    # ──────────────────────────────────────────────────

    async def _enrich_listing(self, client: httpx.AsyncClient, ad_id: int):
        detail = await self._fetch_detail(client, ad_id)
        if not detail:
            return

        listing = (detail.get("data") or {}).get("Listing", {}).get("get") or {}
        if not listing:
            return

        user    = listing.get("user") or {}
        uri     = listing.get("uri") or ""
        content = listing.get("content") or ""
        extra_unit  = listing.get("extra_unit") or []

        advertiser_name, person_name = advertiser_names(user)
        district_name   = (
            self.extract_district_from_uri(uri)
            or self.extract_district_from_content(content)
        )
        street_name     = self.extract_street_from_uri(uri)

        if isinstance(extra_unit, list):
            features_str = "، ".join(str(e) for e in extra_unit) if extra_unit else None
        else:
            features_str = str(extra_unit) if extra_unit else None

        try:
            details = {
                "link":             self.build_link(uri, ad_id),
                "description":      content,
                "advertiser_name":  advertiser_name,
                "advertiser_phone": self.format_phone(user.get("phone")),
                **({"agent_name": person_name[:200]} if person_name else {}),
                "district":         district_name,
                "street":           street_name,
                "area":             self.format_area(listing.get("area")),
                "features":         features_str,
                "rooms":            listing.get("beds") or None,
                "bathrooms":        listing.get("wc") or None,
                "livings":          listing.get("livings") or None,
                **({"city": listing.get("city")} if listing.get("city") else {}),
            }
            # What an employee corrected stays, and what didn't change isn't written: the
            # listing goes back to matching only when something matching reads moved, such
            # as its district becoming known.
            await asave_synced(Property, {"external_id": str(ad_id)}, details, create=False)
            self.stdout.write(f"    📎 #{ad_id} | تم تحديث التفاصيل النصية بنجاح.")

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"    ❌ {ad_id}: {e}"))
            return

        await self._sync_listing_images(client, ad_id, listing.get("imgs") or [])

    async def _sync_listing_images(self, client: httpx.AsyncClient, ad_id: int, filenames: list):
        if not filenames:
            return

        try:
            prop = await Property.objects.aget(external_id=str(ad_id))
        except Property.DoesNotExist:
            return

        # عنده صور من مزامنة سابقة، أو موظف ظبط صوره بنفسه
        if "images" in prop.staff_edited_fields or await prop.images.aexists():
            return

        img_headers = {
            "user-agent": AQAR_USER_AGENT,
            "referer":    "https://sa.aqar.fm/",
            "accept":     "image/webp,image/*,*/*;q=0.8",
        }

        for filename in filenames:
            img_url = AQAR_IMAGE_BASE_URL + filename
            try:
                img_res = await client.get(img_url, headers=img_headers, timeout=10.0)
                content_type = img_res.headers.get("content-type", "")
                if img_res.status_code == 200 and content_type.startswith("image/"):
                    await PropertyImage.objects.acreate(
                        property=prop,
                        image=ContentFile(img_res.content, name=filename),
                    )
                await delay_micro()
            except Exception:
                pass  # تجاوز أخطاء الصور الفردية لمواصلة عمل السكريبت بسلام

    # ──────────────────────────────────────────────────
    # HTTP layer
    # ──────────────────────────────────────────────────

    async def _gql_post(self, client, query, variables, retry=0) -> dict | None:
        await delay_micro()
        try:
            resp = await client.post(
                GRAPHQL_URL,
                json={"query": query, "variables": variables},
                headers=self._session_hdrs,
            )
            if resp.status_code == 429:
                if retry < 5:
                    wait = _gaussian_delay(mean=20.0, std=5.0, min_val=15.0, max_val=40.0)
                    self.stdout.write(self.style.WARNING(f"⏳ حد الطلبات (429) — انتظار {wait:.0f}s..."))
                    await asyncio.sleep(wait)
                    return await self._gql_post(client, query, variables, retry + 1)
                self.last_problem = "HTTP 429 بعد 5 محاولات"
                return None
            # A server hiccup shouldn't end an hour's run. A refusal like 403 is not retried.
            if resp.status_code in TRANSIENT_STATUS and retry < 3:
                wait = _gaussian_delay(mean=10.0, std=2.0, min_val=5.0, max_val=20.0)
                self.stdout.write(self.style.WARNING(f"⚠️ HTTP {resp.status_code} — إعادة بعد {wait:.0f}ث"))
                await asyncio.sleep(wait)
                return await self._gql_post(client, query, variables, retry + 1)
            return self._parse_response(resp, retry)
        except httpx.TimeoutException:
            if retry < 3:
                wait = _gaussian_delay(mean=5.0, std=1.0, min_val=3.0, max_val=10.0)
                self.stdout.write(self.style.WARNING(f"⏱️ انتهاء المهلة — إعادة محاولة بعد {wait:.1f}s..."))
                await asyncio.sleep(wait)
                return await self._gql_post(client, query, variables, retry + 1)
            self.last_problem = "انتهاء المهلة 4 مرات"
            return None
        except httpx.TransportError as e:
            if retry < 3:
                wait = _gaussian_delay(mean=10.0, std=2.0, min_val=5.0, max_val=20.0)
                self.stdout.write(self.style.WARNING(f"🌐 {type(e).__name__} — إعادة بعد {wait:.0f}ث"))
                await asyncio.sleep(wait)
                return await self._gql_post(client, query, variables, retry + 1)
            self.last_problem = f"انقطع الاتصال: {type(e).__name__}"
            return None
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"🌐 {e}"))
            self.last_problem = type(e).__name__
            return None

    async def _fetch_search_page(self, client, from_offset, start, end):
        self.last_problem = None
        where = (
            f"city_id: {{eq: {int(self._target_city_id)}}}, "
            f"create_time: {{gte: {int(start.timestamp())}, lt: {int(end.timestamp())}}}"
        )
        return await self._gql_post(
            client, SEARCH_QUERY.replace("__WHERE__", where),
            {"size": self.PAGE_SIZE, "from": from_offset},
        )

    async def _fetch_detail(self, client, ad_id: int, retry=0):
        return await self._gql_post(client, DETAIL_QUERY, {"id": ad_id}, retry)

    def _parse_response(self, resp: httpx.Response, retry: int) -> dict | None:
        ct = resp.headers.get("content-type", "")

        if resp.status_code == 200:
            if "application/json" not in ct:
                self.stdout.write(self.style.ERROR(
                    f"⚠️ الرد ليس JSON ({ct}): {resp.text[:150]!r}"
                ))
                self.last_problem = f"الرد ليس JSON: {ct[:40]}"
                return None
            try:
                body = resp.json()
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"❌ JSON: {e}"))
                self.last_problem = "JSON غير صالح"
                return None
            if body.get("errors"):
                for err in body["errors"]:
                    self.stdout.write(self.style.ERROR(
                        f"❌ GraphQL: {err.get('message', err)}"
                    ))
                self.last_problem = f"GraphQL: {str(body['errors'][0].get('message', ''))[:120]}"
                return None
            return body

        self.stdout.write(self.style.ERROR(
            f"🚫 HTTP {resp.status_code}: {resp.text[:150]!r}"
        ))
        self.last_problem = f"HTTP {resp.status_code}"
        return None