# import asyncio
# import random
# import httpx
# from django.core.management.base import BaseCommand
# from listings.models import Property


# USER_AGENTS = [
#     "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
#     "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
#     "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
#     "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
#     "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
#     "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
# ]


# def extract_property_type(title: str) -> str:
#     if not title:
#         return ""
#     return title.strip().split()[0]


# def get_random_headers(token: str) -> dict:
#     ua         = random.choice(USER_AGENTS)
#     is_chrome  = "Chrome" in ua
#     is_firefox = "Firefox" in ua

#     headers = {
#         "authorization":   f"Bearer {token}",
#         "accept":          "application/json, text/plain, */*",
#         "accept-language": "ar-SA,ar;q=0.9,en-US;q=0.8,en;q=0.7",
#         "accept-encoding": "gzip, deflate, br",
#         "referer":         "https://dealapp.sa/ar/ads",
#         "origin":          "https://dealapp.sa",
#         "user-agent":      ua,
#         "connection":      "keep-alive",
#         "cache-control":   "no-cache",
#         "pragma":          "no-cache",
#     }

#     if is_chrome:
#         headers.update({
#             "sec-ch-ua":          '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
#             "sec-ch-ua-mobile":   "?0",
#             "sec-ch-ua-platform": '"Windows"' if "Windows" in ua else '"macOS"',
#             "sec-fetch-dest":     "empty",
#             "sec-fetch-mode":     "cors",
#             "sec-fetch-site":     "same-site",
#         })
#     elif is_firefox:
#         headers.update({
#             "sec-fetch-dest": "empty",
#             "sec-fetch-mode": "cors",
#             "sec-fetch-site": "same-site",
#             "te":             "trailers",
#         })

#     return headers


# async def human_delay(min_sec: float = 1.5, max_sec: float = 4.5):
#     delay = random.uniform(min_sec, max_sec)
#     if random.random() < 0.15:
#         delay += random.uniform(3.0, 7.0)
#     await asyncio.sleep(delay)


# class Command(BaseCommand):
#     help = 'مزامنة العروض من DealApp'

#     # التوكن الصحيح والمحدث بدون أي زيادات ضارة
#     TOKEN = "<moved to .env>"

#     PURPOSE_MAP = {"BUY": "للبيع", "SALE": "للبيع", "RENT": "للإيجار"}

#     def build_title(self, item):
#         parts = []

#         prop_type = (
#             item.get("propertyType", {}).get("name_ar")
#             or item.get("propertyType", {}).get("propertyType_ar")
#             or item.get("type_ar")
#             or ""
#         ).strip()
#         if prop_type:
#             parts.append(prop_type)

#         sub_type = (
#             item.get("propertySubType", {}).get("name_ar")
#             or item.get("subType", {}).get("name_ar")
#             or item.get("subPropertyType", {}).get("name_ar")
#             or item.get("subType_ar")
#             or ""
#         ).strip()
#         if sub_type:
#             parts.append(sub_type)

#         purpose_label = self.PURPOSE_MAP.get(item.get("purpose", ""), "")
#         if purpose_label:
#             parts.append(purpose_label)

#         return " ".join(parts) if parts else (item.get("title", "عقار").strip() or "عقار")

#     def handle(self, *args, **options):
#         asyncio.run(self.fetch_and_sync_ads())

#     async def fetch_and_sync_ads(self):
#         total_saved   = 0
#         total_updated = 0
#         current_page  = 1  # العودة لنظام تتبع الصفحة الفردي المتوافق مع رابط الإعلانات

#         async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
#             while True:
#                 self.stdout.write(f"📄 جاري فحص الصفحة {current_page}...")
#                 data = await self.safe_fetch(client, current_page)

#                 if not data:
#                     self.stdout.write(self.style.ERROR("🛑 فشل في جلب البيانات، إيقاف."))
#                     break

#                 ads_list = data.get("data", [])
#                 if not ads_list:
#                     self.stdout.write(self.style.WARNING("⚠️ الصفحة فارغة، إيقاف."))
#                     break

#                 for item in ads_list:
#                     ad_id = item.get("_id")
#                     if not ad_id:
#                         continue

#                     try:
#                         final_title = self.build_title(item)

#                         raw_price = item.get("price", 0)
#                         try:
#                             price_val = f"{float(raw_price):,.0f}" if raw_price else "0"
#                         except (ValueError, TypeError):
#                             price_val = "0"

#                         raw_area = item.get("area", 0)
#                         try:
#                             clean_area = float(raw_area) if raw_area else None
#                         except (ValueError, TypeError):
#                             clean_area = None

#                         obj, created = await Property.objects.aupdate_or_create(
#                             external_id=ad_id,
#                             defaults={
#                                 'title':         final_title,
#                                 'property_type': extract_property_type(final_title),
#                                 'price_display': price_val,
#                                 'area':          clean_area,
#                                 'city':          item.get("city", {}).get("name_ar", ""),
#                                 'district':      item.get("district", {}).get("name_ar", ""),
#                                 'purpose':       self.PURPOSE_MAP.get(item.get("purpose", ""), "غير محدد"),
#                                 'link':          f"https://dealapp.sa/ar/ad-details/{ad_id}?page=1",
#                             }
#                         )

#                         if created:
#                             total_saved += 1
#                             self.stdout.write(self.style.SUCCESS(f"🆕 [حفظ] {final_title} | {price_val} ر.س"))
#                         else:
#                             total_updated += 1
#                             self.stdout.write(self.style.WARNING(f"🟡 [تحديث] {final_title}"))

#                     except Exception as e:
#                         self.stdout.write(self.style.ERROR(f"❌ خطأ في العرض {ad_id}: {e}"))

#                 # التحقق من وجود صفحة تالية بناءً على الرد الفعلي لإعلانات السيرفر
#                 if not data.get("hasNextPage"):
#                     self.stdout.write("✅ وصلنا لآخر صفحة.")
#                     break

#                 current_page = data.get("nextPage", current_page + 1)
#                 await human_delay(8.0, 15.0)

#         self.stdout.write(self.style.SUCCESS(
#             f"🎉 اكتملت المزامنة! محفوظ: {total_saved} | محدّث: {total_updated}"
#         ))

#     async def safe_fetch(self, client, page, retry=0):
#         url     = "https://api.dealapp.sa/production/ad"
        
#         # المعاملات الرسمية والمسموحة فقط من قِبل سيرفر الإعلانات لتفادي خطأ 400
#         params  = {
#             "limit": 10,
#             "page":  page
#         }
#         headers = get_random_headers(self.TOKEN)

#         await asyncio.sleep(random.uniform(1.5, 3.5))

#         try:
#             resp = await client.get(url, params=params, headers=headers)

#             if resp.status_code == 200:
#                 return resp.json()

#             if resp.status_code == 429 and retry < 5:
#                 base_wait = (2 ** retry) * 3
#                 jitter    = random.uniform(1.0, 4.0)
#                 wait_time = base_wait + jitter

#                 retry_after = resp.headers.get("Retry-After")
#                 if retry_after:
#                     try:
#                         wait_time = max(wait_time, float(retry_after))
#                     except ValueError:
#                         pass

#                 self.stdout.write(self.style.WARNING(
#                     f"⏳ Rate limit — انتظار {wait_time:.1f}s (محاولة {retry+1}/5)..."
#                 ))
#                 await asyncio.sleep(wait_time)
#                 return await self.safe_fetch(client, page, retry + 1)

#             if resp.status_code in [401, 403]:
#                 self.stdout.write(self.style.ERROR(
#                     f"🔒 Error {resp.status_code} — التوكن انتهت صلاحيته أو غير صحيح، جدّد الـ Bearer Token."
#                 ))
#                 return None

#             self.stdout.write(self.style.ERROR(
#                 f"🚫 API Error: {resp.status_code} — {resp.text[:150]}"
#             ))
#             return None

#         except httpx.TimeoutException:
#             if retry < 3:
#                 wait = random.uniform(5.0, 10.0)
#                 self.stdout.write(self.style.WARNING(f"⏱️ Timeout — إعادة المحاولة بعد {wait:.1f}s..."))
#                 await asyncio.sleep(wait)
#                 return await self.safe_fetch(client, page, retry + 1)
#             self.stdout.write(self.style.ERROR("⏱️ Timeout متكرر، إيقاف."))
#             return None

#         except Exception as e:
#             self.stdout.write(self.style.ERROR(f"🌐 Connection Error: {e}"))
#             return None


import random
import httpx
import asyncio
from collections import Counter
from django.core.files.base import ContentFile
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from listings.listing_kind import kind_offered
from listings.maps import dealapp_location
from listings.models import Property, PropertyImage, SyncProgress
from listings.phones import normalize_phone
from listings.photo_files import is_photo
from listings.sync_runner import (
    LOOKBACK, describe_item_errors, error_kind, parse_api_datetime, recent_cutoff, source_datetime,
)
from listings.source_keys import DEALAPP as DEALAPP_KEY, get_key, mark_refused
from listings.sync_city import DEALAPP, progress_for, same_city, selected_cities

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

def get_random_headers(token: str) -> dict:
    ua = random.choice(USER_AGENTS)
    headers = {
        "authorization":   f"Bearer {token}",
        "accept":          "application/json, text/plain, */*",
        "accept-language": "ar-SA,ar;q=0.9,en-US;q=0.8,en;q=0.7",
        # ❌ تم حذف سطر accept-encoding هنا تماماً لمنع السيرفر من إرسال داتا مضغوطة بـ Brotli/Gzip تسبب أخطاء UTF-8
        "referer":         "https://dealapp.sa/ar/ads",
        "origin":          "https://dealapp.sa",
        "user-agent":      ua,
        "connection":      "keep-alive",
        "cache-control":   "no-cache",
        "pragma":          "no-cache",
    }
    return headers

TRANSIENT_STATUS = {429, 500, 502, 503, 504}
SERVER_ERRORS = {500, 502, 503, 504}
# DealApp's servers sometimes fail about half the calls for hours at a time (out of memory), so a
# page gets five tries: with three, a run of a dozen pages almost always hit one that failed them all.
LIST_PAGE_TRIES = 5


async def fetch_list_page(client, url, params, headers):
    """A list page and its JSON. Passing problems get more tries, with a pause. A refusal
    like 401 or 403 comes straight back, and the last error is raised if every try fails."""
    for attempt in range(1, LIST_PAGE_TRIES + 1):
        try:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code == 200:
                return resp, resp.json()
            if resp.status_code not in TRANSIENT_STATUS or attempt == LIST_PAGE_TRIES:
                return resp, None
        except (httpx.RequestError, ValueError):
            if attempt == LIST_PAGE_TRIES:
                raise
        await asyncio.sleep(random.uniform(8.0, 15.0))


async def fetch_detail(client, url, headers):
    """When DealApp says to slow down, wait as long as it asks, then try once more. A server
    error gets one more try too, after a short pause."""
    resp = await client.get(url, headers=headers)
    if resp.status_code in SERVER_ERRORS:
        await asyncio.sleep(random.uniform(5.0, 10.0))
        return await client.get(url, headers=headers)
    if resp.status_code != 429:
        return resp
    try:
        wait = min(max(float(resp.headers.get("retry-after", "")), 1.0), 120.0)
    except ValueError:
        wait = random.uniform(30.0, 60.0)
    await asyncio.sleep(wait)
    return await client.get(url, headers=headers)


def responsible_contact(rega_data: dict) -> dict:
    """Who the listing's license names, for employees. A missing value leaves what's stored
    alone, and the public site keeps sending leads to the agency whatever is saved here."""
    name = str(rega_data.get("responsibleEmployeeName") or "").strip()
    phone = normalize_phone(rega_data.get("responsibleEmployeePhoneNumber"))
    return {
        **({"agent_name": name[:200]} if name else {}),
        **({"agent_phone": phone} if phone else {}),
    }


def listing_date(*sources: dict) -> dict:
    """When DealApp says the ad was posted. A missing date leaves what's stored alone."""
    for source in sources:
        listed = source_datetime(source.get("createdAt"))
        if listed:
            return {"listed_at": listed}
    return {}


class Command(BaseCommand):
    help = 'مزامنة العروض التفصيلية وصور الهيئة من DealApp بنظام أمان متطور وبدون أخطاء تشفير'

    # التوكن الفعلي الخاص بك المنسوخ من السيرفر
    TOKEN = None
    key_refused = False
    
    PURPOSE_MAP = {"BUY": "للبيع", "SALE": "للبيع", "RENT": "للإيجار"}
    RENT_PERIODS = {"DAILY": "daily", "MONTHLY": "monthly", "ANNUALLY": "annual"}
    # The city being pulled; handle() sets it for each chosen city in turn.
    city = None

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit", type=int, default=None,
            help="أقصى عدد إعلانات يتم سحبها من كل مدينة (افتراضيًا بدون حد أقصى)",
        )

    def _item_errors_note(self):
        return f"فشل {sum(self.item_errors.values())} عنصر ({describe_item_errors(self.item_errors)})"

    def final_failure(self):
        """A failed page mustn't hide what the panel would otherwise say about failed items."""
        return f"{self.failure} | {self._item_errors_note()}" if self.item_errors else self.failure

    def handle(self, *args, **options):
        self.TOKEN = self.TOKEN or get_key(DEALAPP_KEY)
        if not self.TOKEN:
            raise CommandError("مفتاح ديل أب غير محفوظ، أضفه من صفحة المزامنة")
        limit = options.get("limit")
        self.failure = None
        self.item_errors = Counter()
        cities = selected_cities(DEALAPP)
        if not cities:
            self.stdout.write("ℹ️ لا توجد مدينة مختارة متاحة في ديل أب، لم يُسحب شيء.")
            return
        totals = Counter()
        for city in cities:
            self.city = city
            self.item_errors = Counter()
            started = timezone.now()
            progress = progress_for("ads", city)
            counts = asyncio.run(self.fetch_and_sync_ads(
                cutoff=recent_cutoff(progress, started),
                oldest_created=started - LOOKBACK,
                limit=limit,
            ))
            totals.update(counts or {})
            if self.key_refused:
                mark_refused(DEALAPP_KEY)
            if self.failure:
                raise CommandError(f"{city.name}: {self.final_failure()}")
            if self.item_errors:
                self.stdout.write(self.style.WARNING(
                    f"⚠️ {city.name}: {self._item_errors_note()}، "
                    "وسيُعاد فحصها في التشغيل التالي."
                ))
                totals["failed"] += sum(self.item_errors.values())
            elif limit is None:
                SyncProgress.objects.filter(pk=progress.pk).update(checkpoint=started)
        if len(cities) > 1:
            failed = f" | فشل: {totals['failed']}" if totals["failed"] else ""
            self.stdout.write(self.style.SUCCESS(
                f"🎉 اكتملت مزامنة {len(cities)} مدن! محفوظ: {totals['saved']} | محدّث: {totals['updated']}{failed}"
            ))

    async def fetch_and_sync_ads(self, cutoff, oldest_created, limit=None):
        """Pulls the city's ads and returns how many were new and how many updated."""
        list_url = "https://api.dealapp.sa/production/ad"
        details_base_url = "https://api.dealapp.sa/production/ad"
        
        total_saved = 0
        total_updated = 0
        ads_counter = 0
        current_page = 1
        total_pages = 100  # سقف المزامنة للوصول لـ 1000 طلب (10 إعلانات لكل صفحة)
        limit_reached = False

        if limit is not None:
            self.stdout.write(self.style.SUCCESS(f"🚀 بدء سحب البيانات (حد أقصى: {limit} إعلان)..."))
        else:
            self.stdout.write(self.style.SUCCESS(f"🚀 بدء سحب البيانات العميقة لـ {total_pages * 10} طلب بنظام الـ Delay الذكي..."))

        self.stdout.write(f"📍 السحب من مدينة: {self.city.name}")

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True, http2=True) as client:
            while current_page <= total_pages:
                self.stdout.write(f"\n✨ --- جاري فحص الصفحة {current_page} ---")
                
                # الأحدث تحديثًا الأول، فأي إعلان جديد بيظهر في أول الصفحات
                params = {
                    "limit": 10,
                    "page": current_page,
                    "city": self.city.dealapp_id,
                    "sortBy": "refreshed.at",
                    "sort": -1,
                }
                headers = get_random_headers(self.TOKEN)

                # تأخير عشوائي بسيط قبل طلب الصفحة الرئيسية لمحاكاة السلوك البشري
                await asyncio.sleep(random.uniform(1.5, 3.5))

                try:
                    resp, data = await fetch_list_page(client, list_url, params, headers)
                    
                    if resp.status_code == 401:
                        self.failure = "توكن ديل أب انتهت صلاحيته أو غير صحيح، احفظ مفتاحًا جديدًا من صفحة المزامنة"
                        self.key_refused = True
                        break

                    # ديل أب بيرفض الصفحات العميقة (حوالي 45)، وده أقصى المتاح مش عطل
                    if resp.status_code == 403 and current_page > 1:
                        self.stdout.write(self.style.WARNING(f"⛔ ديل أب لا يتيح أبعد من الصفحة {current_page - 1}."))
                        break

                    if resp.status_code != 200:
                        self.failure = f"خطأ في جلب الصفحة {current_page} من ديل أب - كود: {resp.status_code}"
                        break

                    ads_list = data.get("data", []) if isinstance(data.get("data"), list) else data.get("data", {}).get("data", [])
                    
                    if not ads_list:
                        ads_list = data.get("ads", [])

                    if not ads_list:
                        self.stdout.write(self.style.WARNING("⚠️ الصفحة فارغة، تم الوصول لنهاية البيانات."))
                        break

                    for item in ads_list:
                        ad_id = item.get("id") or item.get("_id")
                        if not ad_id:
                            continue

                        # حماية إضافية: تخطي أي إعلان خارج المدينة المستهدفة قبل طلب تفاصيله
                        if not same_city((item.get("city") or {}).get("name_ar"), self.city.name):
                            continue

                        # الترتيب بآخر تحديث، فأول إعلان أقدم من المطلوب معناه خلصنا
                        refreshed_at = parse_api_datetime((item.get("refreshed") or {}).get("at"))
                        if refreshed_at is not None and refreshed_at < cutoff:
                            self.stdout.write("✅ وصلنا لإعلانات أقدم من المطلوب.")
                            limit_reached = True
                            break

                        # إعلان قديم اتعمله تحديث مش ضمن آخر شهر
                        created_at = parse_api_datetime(item.get("createdAt"))
                        if created_at is not None and created_at < oldest_created:
                            continue

                        ads_counter += 1
                        self.stdout.write(f"🔄 [إعلان {ads_counter}] جاري فحص وتحديث البلوك: {ad_id}...")

                        # 🛑 1. نظام الاستراحة الكبرى: كل 30 طلب، البوت بيأخد بريك طويل عشوائي من دقيقة لدقيقتين
                        if ads_counter % 30 == 0:
                            long_break = random.randint(60, 120)
                            self.stdout.write(self.style.WARNING(
                                f"☕ [نظام الأمان] تم سحب {ads_counter} طلب. السكريبت يأخذ استراحة كبرى الآن لمدة {long_break} ثانية لمحاكاة البشر..."
                            ))
                            await asyncio.sleep(long_break)

                        # 🌐 2. طلب تفاصيل الإعلان الداخلية العميقة
                        detail_url = f"{details_base_url}/{ad_id}"
                        try:
                            detail_resp = await fetch_detail(client, detail_url, headers)
                            if detail_resp.status_code == 200:
                                ad_details = detail_resp.json().get("data", {})
                                if not ad_details:
                                    ad_details = item

                                # 🏛️ تفكيك داتا الهيئة العامة للعقار الصحيحة بالكامل من regaRawData
                                rega_data = ad_details.get("regaRawData") or {}
                                rega_end_date = rega_data.get("endDate") or "غير محدد"
                                rega_piece_number = rega_data.get("landNumber") or "غير محدد"
                                rega_region = rega_data.get("location", {}).get("region") or "غير محدد"

                                raw_price = ad_details.get("price", 0)
                                price_val = f"{float(raw_price):,.0f}" if raw_price else "0"

                                raw_area = ad_details.get("area", 0)
                                clean_area = float(raw_area) if raw_area else None

                                # 💾 3. حفظ البيانات مباشرة في قاعدة بيانات الـ Django (Property Model)
                                obj, created = await Property.objects.aupdate_or_create(
                                    external_id=ad_id,
                                    defaults={
                                        'title':         ad_details.get("title", "عقار بدون عنوان"),
                                        # A flat filed under its building is saved as the flat it is.
                                        'property_type': kind_offered(
                                            ad_details.get("title"),
                                            ad_details.get("propertyType", {}).get("propertyType_ar", ""),
                                        ),
                                        'price_display': price_val,
                                        'area':          clean_area,
                                        'city':          ad_details.get("city", {}).get("name_ar", ""),
                                        'district':      ad_details.get("district", {}).get("name_ar", ""),
                                        'purpose':       self.PURPOSE_MAP.get(ad_details.get("purpose", ""), "غير محدد"),
                                        'link':          f"https://dealapp.sa/ar/ad-details/{ad_id}?page=1",
                                        'rent_period':   self.RENT_PERIODS.get(ad_details.get("rentType"), ""),
                                        'is_active':     True,
                                        'license_number': ad_details.get("adLicenseNumber") or (rega_data.get("adLicenseNumber") or None),
                                        'plan_number':   rega_data.get("planNumber") or None,
                                        'source_ended_at': None,
                                        **responsible_contact(rega_data),
                                        **listing_date(ad_details, item),
                                        **dealapp_location(ad_details, item),
                                    }
                                )

                                if created:
                                    total_saved += 1
                                    self.stdout.write(self.style.SUCCESS(f"   🆕 [حفظ جديد] {ad_details.get('title')}"))
                                else:
                                    total_updated += 1
                                    self.stdout.write(self.style.WARNING(f"   🟡 [تحديث] {ad_details.get('title')}"))

                                # 📸 4. استخراج وتحميل مصفوفة الصور (media -> main & extra)
                                media_data = ad_details.get("media", {})
                                img_urls = []

                                if "main" in media_data and isinstance(media_data["main"], dict):
                                    m_url = media_data["main"].get("url")
                                    if m_url: img_urls.append(m_url)

                                extra_media = media_data.get("extra", [])
                                if isinstance(extra_media, list):
                                    for img_item in extra_media:
                                        if isinstance(img_item, dict) and img_item.get("url"):
                                            img_urls.append(img_item.get("url"))

                                # لا نعيد تحميل/حفظ الصور لو العقار عنده صور مربوطة بالفعل من مزامنة سابقة
                                has_images = "images" in obj.staff_edited_fields or await obj.images.aexists()

                                if not has_images:
                                    for img_index, img_url in enumerate(img_urls):
                                        try:
                                            # الصور على نطاقات تانية، فالتوكن ما يتبعتش معاها
                                            img_res = await client.get(
                                                img_url, headers={"user-agent": headers["user-agent"]}, timeout=10.0,
                                            )
                                            content_type = img_res.headers.get("content-type", "")
                                            if img_res.status_code == 200 and is_photo(content_type, img_res.content):
                                                await PropertyImage.objects.acreate(
                                                    property=obj,
                                                    image=ContentFile(img_res.content, name=f"ad_{ad_id}_img_{img_index + 1}.jpg"),
                                                )
                                        except Exception:
                                            pass  # تجاوز أخطاء الصور الفردية لمواصلة عمل السكريبت بسلام

                                # ⏳ 5. نظام التأخير العشوائي المصغر بعد كل بلوك لإخفاء نشاط البوت
                                if limit is not None and (total_saved + total_updated) >= limit:
                                    self.stdout.write(self.style.SUCCESS(f"🎯 وصلنا للحد الأقصى المطلوب ({limit})."))
                                    limit_reached = True
                                    break

                                await asyncio.sleep(random.uniform(1.5, 3.5))

                            elif detail_resp.status_code != 404:
                                self.item_errors[f"HTTP {detail_resp.status_code}"] += 1
                        except Exception as e:
                            self.stdout.write(self.style.ERROR(f"   ❌ خطأ داخل البلوك {ad_id}: {e}"))
                            self.item_errors[error_kind(e)] += 1

                    if limit_reached:
                        break

                    # الانتقال التلقائي للصفحة التالية
                    current_page += 1
                    await asyncio.sleep(4.0)

                except Exception as page_err:
                    self.stdout.write(self.style.ERROR(f"💥 حدث خطأ رئيسي بالصفحة {current_page}: {page_err}"))
                    self.failure = self.failure or f"خطأ أثناء جلب الصفحة {current_page} من ديل أب ({type(page_err).__name__})"
                    await asyncio.sleep(10.0)
                    current_page += 1

        self.stdout.write(self.style.SUCCESS(
            f"\n🎉 اكتملت المزامنة الضخمة! محفوظ في الديجانجو: {total_saved} | محدّث: {total_updated}"
        ))
        return {"saved": total_saved, "updated": total_updated}