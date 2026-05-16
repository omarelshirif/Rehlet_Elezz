import asyncio
from playwright.async_api import async_playwright
import json
import random
from urllib.parse import quote
import httpx
from asgiref.sync import sync_to_async
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from listings.models import Property, PropertyImage


# ======================================================
# Aqar.fm — مزامنة الإعلانات العقارية
# ======================================================

IMG_BASE_URL     = "https://cdn.aqar.fm/"
LISTING_BASE_URL = "https://sa.aqar.fm/" + quote("عقارات", safe="") + "/"
GRAPHQL_URL      = "https://sa.aqar.fm/graphql"

# ──────────────────────────────────────────────────────
# Browser Profiles
# ✅ بدون accept-encoding — httpx بيتحكم فيه تلقائياً
# ──────────────────────────────────────────────────────
BROWSER_PROFILES = [
    {
        # Chrome 124 — Windows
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
        # Chrome 124 — macOS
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
        # Chrome 123 — Windows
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
    {
        # Firefox 125 — Windows
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
        "accept": "application/json, text/plain, */*",
        "accept-language": "ar,en-US;q=0.7,en;q=0.3",
    },
    {
        # Safari — macOS
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
        "accept": "application/json, */*",
        "accept-language": "ar-SA,ar;q=0.9",
    },
    {
        # Edge — Windows
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0",
        "sec-ch-ua": '"Microsoft Edge";v="124", "Chromium";v="124", "Not-A.Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "accept": "application/json, text/plain, */*",
        "accept-language": "ar-SA,ar;q=0.9,en;q=0.8",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
    },
]


def get_session_headers() -> dict:
    """اختار profile عشوائي — بدون accept-encoding"""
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
    base = _gaussian_delay(mean=4.5, std=1.8, min_val=2.5, max_val=9.0)
    if random.random() < 0.10:
        base += random.uniform(8.0, 20.0)
    await asyncio.sleep(base)


async def delay_between_pages():
    base = _gaussian_delay(mean=17.0, std=4.0, min_val=10.0, max_val=28.0)
    if random.random() < 0.08:
        base += random.uniform(15.0, 40.0)
    await asyncio.sleep(base)


async def delay_warmup():
    await asyncio.sleep(_gaussian_delay(mean=3.0, std=1.0, min_val=1.5, max_val=6.0))


async def delay_micro():
    await asyncio.sleep(_gaussian_delay(mean=1.2, std=0.5, min_val=0.5, max_val=3.0))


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
      imgs
      area
      beds
      wc
      livings
      extra_unit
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
    help = "مزامنة الإعلانات من Aqar.fm"

    PAGE_SIZE = 20
    MAX_ADS   = None   # None = كل شيء | رقم للاختبار
    MAX_IMGS  = 15      # أقصى عدد صور تتحمل لكل إعلان (لتوفير المساحة)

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
        """
        يستخرج اسم الحي من الـ uri.
        الفورمات: 'شارع-...-حي-النرجس-مدينة-الرياض-منطقة-...-ID'
        """
        if not uri or "حي-" not in uri:
            return ""
        try:
            after    = uri.split("حي-", 1)[1]          # 'النرجس-مدينة-...'
            district = after.split("-مدينة-")[0]        # 'النرجس'
            return district.replace("-", " ").strip()
        except Exception:
            return ""

    def extract_district_from_content(self, content: str) -> str:
        """
        يستخرج اسم الحي من محتوى الإعلان.
        الفورمات: '...شارع سعود بن جلوي, حي النرجس, مدينة الرياض, ...'
        الحي دايماً بعد أول فصلة.
        """
        if not content or "," not in content:
            return ""
        try:
            part = content.split(",", 1)[1].strip()   # 'حي النرجس'
            # شيل كلمة 'حي' من الأول لو موجودة
            if part.startswith("حي "):
                part = part[3:].strip()
            # خد بس الجزء قبل الفصلة الجاية لو موجودة
            part = part.split(",")[0].strip()
            return part
        except Exception:
            return ""

    def extract_street_from_uri(self, uri: str) -> str:
        """
        يستخرج اسم الشارع من الـ uri.
        الفورمات: '...-شارع-سعود-بن-جلوي-حي-...'
        """
        if not uri or "شارع-" not in uri:
            return ""
        try:
            after = uri.split("شارع-", 1)[1]        # 'سعود-بن-جلوي-حي-...'
            # الشارع بينتهي عند أول كلمة معروفة
            for sep in ["-حي-", "-مدينة-", "-منطقة-"]:
                if sep in after:
                    after = after.split(sep)[0]
                    break
            else:
                # لو ما فيش فاصل خد أول 5 كلمات بس
                after = "-".join(after.split("-")[:5])
            return after.replace("-", " ").strip()
        except Exception:
            return ""

    def build_link(self, uri: str | None, ad_id) -> str:
        if uri:
            # ✅ base = sa.aqar.fm فقط، والـ uri بيحمل المسار الكامل
            # ✅ أضفنا / للـ safe عشان مسارات زي فلل-للبيع/الرياض/... تتحفظ صح
            return "https://sa.aqar.fm/" + quote(uri, safe="-_./")
        return f"https://sa.aqar.fm/property/{ad_id}"

    def build_img_urls(self, imgs: list | None) -> list[str]:
        """يرجع قائمة URL كاملة للصور"""
        if not imgs:
            return []
        return [f"{IMG_BASE_URL}{f}" for f in imgs if f]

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
    # حفظ الصور — Playwright (يتجاوز الـ 403)
    # ──────────────────────────────────────────────────

    async def _save_images(
        self,
        pw_context,
        prop: Property,
        img_urls: list[str],
        listing_url: str = "",
    ) -> int:
        """
        يفتح صفحة الإعلان بـ Playwright ويحمّل الصور من داخلها بـ JS fetch
        — بكده الـ browser بيبعت كل الـ cookies والـ headers الصح للـ CDN
        """
        await PropertyImage.objects.filter(property=prop).adelete()

        page = await pw_context.new_page()
        saved = 0
        try:
            # زيارة صفحة الإعلان لاكتساب cookies الـ CDN
            try:
                await page.goto(
                    listing_url or "https://sa.aqar.fm/",
                    wait_until="domcontentloaded",
                    timeout=20_000,
                )
            except Exception:
                pass  # نكمل حتى لو الصفحة ما اتحملتش كاملاً

            for idx, url in enumerate(img_urls[: self.MAX_IMGS], start=1):
                try:
                    # fetch من داخل الـ browser — بيورث كل الـ cookies تلقائياً
                    img_array = await page.evaluate("""
                        async (url) => {
                            try {
                                const resp = await fetch(url);
                                if (!resp.ok) return null;
                                const buf = await resp.arrayBuffer();
                                return Array.from(new Uint8Array(buf));
                            } catch { return null; }
                        }
                    """, url)

                    if not img_array:
                        self.stdout.write(self.style.WARNING(
                            f"      ⚠️ صورة {idx}: فشل"
                        ))
                        continue

                    img_bytes = bytes(img_array)
                    raw_name  = url.split("/")[-1].split("?")[0] or f"img_{idx}.jpg"
                    filename  = f"{prop.external_id}_{idx}_{raw_name}"

                    @sync_to_async
                    def _persist(prop=prop, filename=filename, img_bytes=img_bytes):
                        img_content = ContentFile(img_bytes, name=filename)
                        obj = PropertyImage(property=prop)
                        obj.image.save(filename, img_content, save=True)

                    await _persist()
                    saved += 1

                except Exception as e:
                    self.stdout.write(self.style.WARNING(f"      ⚠️ صورة {idx}: {e}"))

        finally:
            await page.close()

        return saved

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

    async def _load_districts(self, client: httpx.AsyncClient):
        pass  # الحي بيتسحب من uri كل إعلان — مش محتاجين endpoint منفصل

    # ──────────────────────────────────────────────────
    # Entry point
    # ──────────────────────────────────────────────────

    def handle(self, *args, **options):
        asyncio.run(self.fetch_and_sync_ads())

    async def fetch_and_sync_ads(self):
        total_saved   = 0
        total_updated = 0
        current_from  = 0
        grand_total   = None

        self._session_hdrs = get_session_headers()
        browser_name = self._session_hdrs["user-agent"].split(")")[0].split("(")[-1][:30]
        self.stdout.write(f"🌐 Browser profile: {browser_name}...")

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            pw_context = await browser.new_context(
                user_agent=self._session_hdrs["user-agent"],
                extra_http_headers={"accept-language": self._session_hdrs.get("accept-language", "ar-SA,ar;q=0.9")},
            )
            # warmup visit لاكتساب الـ cookies
            page = await pw_context.new_page()
            try:
                await page.goto("https://sa.aqar.fm/", wait_until="domcontentloaded", timeout=15_000)
            except Exception:
                pass
            finally:
                await page.close()
            self.stdout.write("🎭 Playwright جاهز")

            async with httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
            ) as client:

                await self._warmup_session(client)
                await self._load_cities(client)
                await self._load_districts(client)
                await delay_between_pages()

                while True:
                    if self.MAX_ADS and (total_saved + total_updated) >= self.MAX_ADS:
                        self.stdout.write("🔢 وصلنا للحد الأقصى.")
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
                            f"📊 إجمالي الإعلانات: {grand_total:,}"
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
                                    # ✅ لا نضع images هنا — هو reverse relation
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
                                # إعلان موجود — نثريه لو ناقصه حي أو صور
                                needs_enrich = (not obj.district) or not await PropertyImage.objects.filter(property=obj).aexists()
                                if needs_enrich:
                                    new_ids.append(int(ad_id))
    
                        except Exception as e:
                            self.stdout.write(self.style.ERROR(f"  ❌ {ad_id}: {e}"))
    
                    # ── المرحلة 2: تفاصيل + صور للجديدة فقط ───────
                    if new_ids:
                        self.stdout.write(
                            f"  🔍 جلب تفاصيل {len(new_ids)} إعلان جديد..."
                        )
                        for ad_id in new_ids:
                            await self._enrich_listing(client, pw_context, ad_id)
                            await delay_between_details()
    
                    # ── pagination ───────────────────────────────
                    current_from += self.PAGE_SIZE
                    if grand_total and current_from >= grand_total:
                        self.stdout.write("✅ تم استيراد جميع الإعلانات.")
                        break
    
                    await delay_between_pages()

            await browser.close()

        self.stdout.write(self.style.SUCCESS(
            f"\n🎉 اكتملت المزامنة! محفوظ: {total_saved} | محدّث: {total_updated}"
        ))

    # ──────────────────────────────────────────────────
    # إثراء إعلان واحد (تفاصيل + صور)
    # ──────────────────────────────────────────────────

    async def _enrich_listing(self, client: httpx.AsyncClient, pw_context, ad_id: int):
        detail = await self._fetch_detail(client, ad_id)
        if not detail:
            return

        listing = (detail.get("data") or {}).get("Listing", {}).get("get") or {}
        if not listing:
            return

        user    = listing.get("user") or {}
        imgs    = listing.get("imgs") or []
        uri     = listing.get("uri") or ""
        content = listing.get("content") or ""
        extra_unit  = listing.get("extra_unit") or []

        advertiser_name = (user.get("company_name") or user.get("name") or "").strip()
        district_name   = (
            self.extract_district_from_uri(uri)
            or self.extract_district_from_content(content)
        )
        street_name     = self.extract_street_from_uri(uri)

        try:
            # ✅ تحديث بيانات العقار — بدون images
            await Property.objects.filter(external_id=str(ad_id)).aupdate(
                link=self.build_link(uri, ad_id),
                description=content,
                advertiser_name=advertiser_name,
                advertiser_phone=self.format_phone(user.get("phone")),
                district=district_name,
                street=street_name,
                area=self.format_area(listing.get("area")),
                features="، ".join(str(e) for e in extra_unit) if extra_unit else None,
                rooms=listing.get("beds") or None,
                bathrooms=listing.get("wc") or None,
                livings=listing.get("livings") or None,
                **({"city": listing.get("city")} if listing.get("city") else {}),
            )

            # ✅ تحميل وحفظ الصور عبر PropertyImage
            img_urls    = self.build_img_urls(imgs)
            listing_url = self.build_link(uri, ad_id)
            if img_urls:
                prop = await Property.objects.aget(external_id=str(ad_id))
                saved_count = await self._save_images(pw_context, prop, img_urls, listing_url)
                self.stdout.write(
                    f"    📎 #{ad_id} | صور محفوظة: {saved_count}/{len(img_urls)} | "
                    f"{'✅ رابط' if uri else '⚠️ رابط مؤقت'}"
                )
            else:
                self.stdout.write(
                    f"    📎 #{ad_id} | بدون صور | "
                    f"{'✅ رابط' if uri else '⚠️ رابط مؤقت'}"
                )

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"    ❌ {ad_id}: {e}"))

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
                    wait = _gaussian_delay(mean=30.0, std=8.0, min_val=20.0, max_val=60.0)
                    self.stdout.write(self.style.WARNING(f"⏳ Rate limit — انتظار {wait:.0f}s..."))
                    await asyncio.sleep(wait)
                    return await self._gql_post(client, query, variables, retry + 1)
                return None
            return self._parse_response(resp, retry)
        except httpx.TimeoutException:
            if retry < 3:
                wait = _gaussian_delay(mean=8.0, std=2.0, min_val=5.0, max_val=15.0)
                self.stdout.write(self.style.WARNING(f"⏱️ Timeout — retry بعد {wait:.1f}s..."))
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
                    f"⚠️ مش JSON ({ct}): {resp.text[:150]!r}"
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