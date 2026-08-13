import asyncio
import json
import random
from urllib.parse import quote
import httpx
from asgiref.sync import sync_to_async
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from listings.models import Property, PropertyImage

# صور Aqar.fm تتوفر كأسماء ملفات فقط عبر GraphQL (حقل imgs) وليست روابط كاملة —
# النمط الفعلي لِـ CDN اتأكد منه بمعاينة صفحة إعلان حقيقية على الموقع
AQAR_IMAGE_BASE_URL = "https://images.aqar.fm/webp/750x0/props/"
AQAR_MAX_IMAGES_PER_LISTING = 20


# ======================================================
# Aqar.fm — مزامنة الإعلانات العقارية (بيانات نصية وصور)
# ======================================================

LISTING_BASE_URL = "https://sa.aqar.fm/" + quote("عقارات", safe="") + "/"
GRAPHQL_URL      = "https://sa.aqar.fm/graphql"

# ──────────────────────────────────────────────────────
# Browser Profiles
# ──────────────────────────────────────────────────────
BROWSER_PROFILES = [
    {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "sec-ch-ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "accept": "application/json, text/plain, */*",
        "accept-language": "ar-SA,ar;q=0.9,en-US;q=0.8,en;q=0.7",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    },
    {
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "sec-ch-ua": '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"macOS"',
        "accept": "application/json, text/plain, */*",
        "accept-language": "ar-SA,ar;q=0.9,en-US;q=0.8",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    },
    {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
        "sec-ch-ua": '"Google Chrome";v="123", "Not:A-Brand";v="8", "Chromium";v="123"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "accept": "application/json, */*",
        "accept-language": "ar,en-US;q=0.9,en;q=0.8",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    },
]


def get_session_headers() -> dict:
    profile = random.choice(BROWSER_PROFILES).copy()
    profile.update({
        "content-type": "application/json",
        "referer":      "https://sa.aqar.fm/" + quote("عقارات", safe=""),
        "origin":       "https://sa.aqar.fm",
        "connection":   "keep-alive",
    })
    return profile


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


async def delay_warmup():
    await asyncio.sleep(_gaussian_delay(mean=2.0, std=0.5, min_val=1.0, max_val=4.0))


async def delay_micro():
    await asyncio.sleep(_gaussian_delay(mean=0.5, std=0.2, min_val=0.2, max_val=1.5))


# ──────────────────────────────────────────────────────
# Category Map
# ──────────────────────────────────────────────────────
AQAR_CATEGORY_MAP: dict[int, dict] = {
    1:  {"ar": "شقة للإيجار",        "type": "شقة",        "purpose": "للإيجار"},
    2:  {"ar": "شقة للبيع",          "type": "شقة",        "purpose": "للبيع"},
    3:  {"ar": "فيلا للبيع",         "type": "فيلا",       "purpose": "للبيع"},
    4:  {"ar": "فيلا للإيجار",       "type": "فيلا",       "purpose": "للإيجار"},
    5:  {"ar": "أرض للبيع",          "type": "أرض",        "purpose": "للبيع"},
    6:  {"ar": "عمارة للبيع",        "type": "عمارة",      "purpose": "للبيع"},
    7:  {"ar": "عمارة للإيجار",      "type": "عمارة",      "purpose": "للإيجار"},
    8:  {"ar": "دور للبيع",          "type": "دور",        "purpose": "للبيع"},
    9:  {"ar": "دور للإيجار",        "type": "دور",        "purpose": "للإيجار"},
    10: {"ar": "مكتب للإيجار",       "type": "مكتب",       "purpose": "للإيجار"},
    11: {"ar": "مكتب للبيع",         "type": "مكتب",       "purpose": "للبيع"},
    12: {"ar": "محل تجاري للإيجار",  "type": "محل تجاري",  "purpose": "للإيجار"},
    13: {"ar": "محل تجاري للبيع",    "type": "محل تجاري",  "purpose": "للبيع"},
    14: {"ar": "مستودع للإيجار",     "type": "مستودع",     "purpose": "للإيجار"},
    15: {"ar": "مستودع للبيع",       "type": "مستودع",     "purpose": "للبيع"},
    16: {"ar": "مزرعة للبيع",        "type": "مزرعة",      "purpose": "للبيع"},
    17: {"ar": "مزرعة للإيجار",      "type": "مزرعة",      "purpose": "للإيجار"},
    18: {"ar": "استراحة للإيجار",    "type": "استراحة",    "purpose": "للإيجار"},
    19: {"ar": "غرفة للإيجار",       "type": "غرفة",       "purpose": "للإيجار"},
    20: {"ar": "دوبلكس للبيع",       "type": "دوبلكس",     "purpose": "للبيع"},
    21: {"ar": "دوبلكس للإيجار",     "type": "دوبلكس",     "purpose": "للإيجار"},
    22: {"ar": "أرض تجارية للبيع",   "type": "أرض تجارية", "purpose": "للبيع"},
    23: {"ar": "استوديو للإيجار",    "type": "استوديو",    "purpose": "للإيجار"},
    24: {"ar": "استوديو للبيع",      "type": "استوديو",    "purpose": "للبيع"},
}

# ──────────────────────────────────────────────────────
# GraphQL Queries
# ──────────────────────────────────────────────────────
SEARCH_QUERY = """
query FindListings($size: Int!, $from: Int!) {
  Search {
    find(size: $size, from: $from) {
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
        has_img
        status
        family
        premium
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


class Command(BaseCommand):
    help = "مزامنة الإعلانات من Aqar.fm (بيانات نصية وصور)"

    PAGE_SIZE = 20
    MAX_ADS   = None   # None = جلب كل شيء

    _city_map:     dict[int, str] = {}
    _session_hdrs: dict           = {}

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
        if not uri or "حي-" not in uri:
            return ""
        try:
            after    = uri.split("حي-", 1)[1]
            district = after.split("-مدينة-")[0]
            return district.replace("-", " ").strip()
        except Exception:
            return ""

    def extract_district_from_content(self, content: str) -> str:
        if not content or "," not in content:
            return ""
        try:
            part = content.split(",", 1)[1].strip()
            if part.startswith("حي "):
                part = part[3:].strip()
            part = part.split(",")[0].strip()
            return part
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
        try:   return f"{float(raw):,.0f}" if raw else "0"
        except: return "0"

    def format_area(self, raw):
        try:   return float(raw) if raw else None
        except: return None

    def format_phone(self, raw) -> str:
        if not raw:
            return ""
        try:   return str(int(float(raw)))
        except: return str(raw)

    # ──────────────────────────────────────────────────
    # Session warmup
    # ──────────────────────────────────────────────────

    async def _warmup_session(self, client: httpx.AsyncClient):
        warmup_urls = [
            ("GET", "https://sa.aqar.fm/en",              {}),
            ("GET", "https://sa.aqar.fm/next-api/cities", {}),
        ]
        for method, url, params in warmup_urls:
            try:
                hdrs = {
                    k: v for k, v in self._session_hdrs.items()
                    if k not in ("content-type", "accept-encoding")
                }
                hdrs["accept"] = "text/html,application/xhtml+xml,*/*;q=0.8"
                if method == "GET":
                    await client.get(url, headers=hdrs, params=params, timeout=10.0)
                await delay_warmup()
            except Exception:
                pass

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
            help="أقصى عدد إعلانات يتم سحبها (افتراضيًا بدون حد أقصى)",
        )

    def handle(self, *args, **options):
        if options.get("limit") is not None:
            self.MAX_ADS = options["limit"]
        asyncio.run(self.fetch_and_sync_ads())

    async def fetch_and_sync_ads(self):
        total_saved   = 0
        total_updated = 0
        current_from  = 0
        grand_total   = None

        self._session_hdrs = get_session_headers()
        browser_name = self._session_hdrs["user-agent"].split(")")[0].split("(")[-1][:30]
        self.stdout.write(f"🌐 Profile: {browser_name}...")

        async with httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
        ) as client:

            await self._warmup_session(client)
            await self._load_cities(client)
            await delay_between_pages()

            while True:
                if self.MAX_ADS and (total_saved + total_updated) >= self.MAX_ADS:
                    self.stdout.write("🔢 وصلنا للحد الأقصى المطلوب.")
                    break

                self.stdout.write(f"📄 جلب الإعلانات (from={current_from})...")
                page_data = await self._fetch_search_page(client, current_from)

                if not page_data:
                    self.stdout.write(self.style.ERROR("🛑 فشل الجلب، إيقاف."))
                    break

                find_result = (
                    (page_data.get("data") or {})
                    .get("Search", {})
                    .get("find", {})
                )
                if not find_result:
                    self.stdout.write(self.style.ERROR(
                        f"🛑 هيكل غير متوقع: {str(page_data)[:200]}"
                    ))
                    break

                if grand_total is None:
                    grand_total = find_result.get("total", 0)
                    self.stdout.write(self.style.SUCCESS(
                        f"📊 إجمالي إعلانات الموقع: {grand_total:,}"
                    ))

                ads_list = find_result.get("listings") or []
                if not ads_list:
                    self.stdout.write("✅ لا توجد إعلانات إضافية.")
                    break

                # ── المرحلة 1: حفظ البيانات الأساسية ──────────
                new_ids: list[int] = []
                for item in ads_list:
                    ad_id = str(item.get("id") or "")
                    if not ad_id:
                        continue
                    try:
                        cat = self.get_category_info(item.get("category") or 0)
                        # ✅ تم تعديل الاسم هنا ليصبح صحيحاً (aupdate_or_create)
                        obj, created = await Property.objects.aupdate_or_create(
                            external_id=ad_id,
                            defaults={
                                "title":            self.build_title(item),
                                "property_type":    cat["type"],
                                "price_display":    self.format_price(item.get("price")),
                                "area":             self.format_area(item.get("area")),
                                "rooms":            item.get("beds") or None,
                                "bathrooms":        item.get("wc") or None,
                                "livings":          item.get("livings") or None,
                                "city":             self._city_map.get(item.get("city_id") or 0, ""),
                                "district":         "",
                                "purpose":          cat["purpose"],
                                "link":             "",
                                "advertiser_name":  "",
                                "advertiser_phone": "",
                                "description":      "",
                            },
                        )
                        if created:
                            total_saved += 1
                            new_ids.append(int(ad_id))
                            self.stdout.write(self.style.SUCCESS(
                                f"  🆕 {obj.title} | {obj.price_display} ر.س"
                            ))
                        else:
                            total_updated += 1
                            if not obj.district or not await obj.images.aexists():
                                new_ids.append(int(ad_id))

                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f"  ❌ {ad_id}: {e}"))

                    if self.MAX_ADS and (total_saved + total_updated) >= self.MAX_ADS:
                        self.stdout.write("🔢 وصلنا للحد الأقصى المطلوب.")
                        break

                # ── المرحلة 2: إثراء تفاصيل الإعلان نصياً ───────
                if new_ids:
                    self.stdout.write(
                        f"  🔍 جلب البيانات النصية والتفاصيل لـ {len(new_ids)} إعلان..."
                    )
                    for ad_id in new_ids:
                        await self._enrich_listing(client, ad_id)
                        await delay_between_details()

                # ── Pagination ───────────────────────────────
                current_from += self.PAGE_SIZE
                if grand_total and current_from >= grand_total:
                    self.stdout.write("✅ تم استيراد جميع الإعلانات المتاحة.")
                    break

                await delay_between_pages()

        self.stdout.write(self.style.SUCCESS(
            f"\n🎉 اكتملت المزامنة بنجاح! محفوظ جديد: {total_saved} | محدّث: {total_updated}"
        ))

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

        advertiser_name = (user.get("company_name") or user.get("name") or "").strip()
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
            await Property.objects.filter(external_id=str(ad_id)).aupdate(
                link=self.build_link(uri, ad_id),
                description=content,
                advertiser_name=advertiser_name,
                advertiser_phone=self.format_phone(user.get("phone")),
                district=district_name,
                street=street_name,
                area=self.format_area(listing.get("area")),
                features=features_str,
                rooms=listing.get("beds") or None,
                bathrooms=listing.get("wc") or None,
                livings=listing.get("livings") or None,
                **({"city": listing.get("city")} if listing.get("city") else {}),
            )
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

        if await prop.images.aexists():
            return  # عنده صور مربوطة بالفعل من مزامنة سابقة، متكررش التحميل

        # images.aqar.fm يرفض الطلبات بدون User-Agent/Referer شبيهين بالمتصفح بخطأ 403
        img_headers = {
            "user-agent": self._session_hdrs.get("user-agent") or "Mozilla/5.0",
            "referer":    "https://sa.aqar.fm/",
            "accept":     "image/webp,image/*,*/*;q=0.8",
        }

        for filename in filenames[:AQAR_MAX_IMAGES_PER_LISTING]:
            img_url = AQAR_IMAGE_BASE_URL + filename
            try:
                img_res = await client.get(img_url, headers=img_headers, timeout=10.0)
                content_type = img_res.headers.get("content-type", "")
                if img_res.status_code == 200 and content_type.startswith("image/"):
                    await PropertyImage.objects.acreate(
                        property=prop,
                        image=ContentFile(img_res.content, name=filename),
                    )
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
                return None
            return self._parse_response(resp, retry)
        except httpx.TimeoutException:
            if retry < 3:
                wait = _gaussian_delay(mean=5.0, std=1.0, min_val=3.0, max_val=10.0)
                self.stdout.write(self.style.WARNING(f"⏱️ انتهاء المهلة — إعادة محاولة بعد {wait:.1f}s..."))
                await asyncio.sleep(wait)
                return await self._gql_post(client, query, variables, retry + 1)
            return None
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"🌐 {e}"))
            return None

    async def _fetch_search_page(self, client, from_offset, retry=0):
        return await self._gql_post(
            client, SEARCH_QUERY,
            {"size": self.PAGE_SIZE, "from": from_offset},
            retry,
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
                return None
            try:
                body = resp.json()
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"❌ JSON: {e}"))
                return None
            if body.get("errors"):
                for err in body["errors"]:
                    self.stdout.write(self.style.ERROR(
                        f"❌ GraphQL: {err.get('message', err)}"
                    ))
                return None
            return body

        self.stdout.write(self.style.ERROR(
            f"🚫 HTTP {resp.status_code}: {resp.text[:150]!r}"
        ))
        return None