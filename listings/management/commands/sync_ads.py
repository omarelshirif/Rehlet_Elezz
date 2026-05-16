import asyncio
import random
import httpx
from django.core.management.base import BaseCommand
from listings.models import Property


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


def extract_property_type(title: str) -> str:
    if not title:
        return ""
    return title.strip().split()[0]


def get_random_headers(token: str) -> dict:
    ua         = random.choice(USER_AGENTS)
    is_chrome  = "Chrome" in ua
    is_firefox = "Firefox" in ua

    headers = {
        "authorization":   f"Bearer {token}",
        "accept":          "application/json, text/plain, */*",
        "accept-language": "ar-SA,ar;q=0.9,en-US;q=0.8,en;q=0.7",
        "accept-encoding": "gzip, deflate, br",
        "referer":         "https://dealapp.sa/ar/ads",
        "origin":          "https://dealapp.sa",
        "user-agent":      ua,
        "connection":      "keep-alive",
        "cache-control":   "no-cache",
        "pragma":          "no-cache",
    }

    if is_chrome:
        headers.update({
            "sec-ch-ua":          '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
            "sec-ch-ua-mobile":   "?0",
            "sec-ch-ua-platform": '"Windows"' if "Windows" in ua else '"macOS"',
            "sec-fetch-dest":     "empty",
            "sec-fetch-mode":     "cors",
            "sec-fetch-site":     "same-site",
        })
    elif is_firefox:
        headers.update({
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "te":             "trailers",
        })

    return headers


async def human_delay(min_sec: float = 1.5, max_sec: float = 4.5):
    delay = random.uniform(min_sec, max_sec)
    if random.random() < 0.15:
        delay += random.uniform(3.0, 7.0)
    await asyncio.sleep(delay)


class Command(BaseCommand):
    help = 'مزامنة العروض من DealApp'

    # التوكن الصحيح والمحدث بدون أي زيادات ضارة
    TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiI2YTA4OTg3NjFkOTgzMGRiNjIyMmY0Y2IiLCJyb2xlIjoiQ0xJRU5UIiwic3RhdHVzIjoiQUNUSVZFIiwicGhvbmUiOiIrOTY2NTM4NTQ0MjY3IiwibmFtZSI6Ik1vaGFtZWQiLCJpYXQiOjE3Nzg5NDg5OTZ9.DEZWuu6hyttQctBgSW0UEk4QfJZxkCK2h_i86Ol-bIk"

    PURPOSE_MAP = {"BUY": "للبيع", "SALE": "للبيع", "RENT": "للإيجار"}

    def build_title(self, item):
        parts = []

        prop_type = (
            item.get("propertyType", {}).get("name_ar")
            or item.get("propertyType", {}).get("propertyType_ar")
            or item.get("type_ar")
            or ""
        ).strip()
        if prop_type:
            parts.append(prop_type)

        sub_type = (
            item.get("propertySubType", {}).get("name_ar")
            or item.get("subType", {}).get("name_ar")
            or item.get("subPropertyType", {}).get("name_ar")
            or item.get("subType_ar")
            or ""
        ).strip()
        if sub_type:
            parts.append(sub_type)

        purpose_label = self.PURPOSE_MAP.get(item.get("purpose", ""), "")
        if purpose_label:
            parts.append(purpose_label)

        return " ".join(parts) if parts else (item.get("title", "عقار").strip() or "عقار")

    def handle(self, *args, **options):
        asyncio.run(self.fetch_and_sync_ads())

    async def fetch_and_sync_ads(self):
        total_saved   = 0
        total_updated = 0
        current_page  = 1  # العودة لنظام تتبع الصفحة الفردي المتوافق مع رابط الإعلانات

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            while True:
                self.stdout.write(f"📄 جاري فحص الصفحة {current_page}...")
                data = await self.safe_fetch(client, current_page)

                if not data:
                    self.stdout.write(self.style.ERROR("🛑 فشل في جلب البيانات، إيقاف."))
                    break

                ads_list = data.get("data", [])
                if not ads_list:
                    self.stdout.write(self.style.WARNING("⚠️ الصفحة فارغة، إيقاف."))
                    break

                for item in ads_list:
                    ad_id = item.get("_id")
                    if not ad_id:
                        continue

                    try:
                        final_title = self.build_title(item)

                        raw_price = item.get("price", 0)
                        try:
                            price_val = f"{float(raw_price):,.0f}" if raw_price else "0"
                        except (ValueError, TypeError):
                            price_val = "0"

                        raw_area = item.get("area", 0)
                        try:
                            clean_area = float(raw_area) if raw_area else None
                        except (ValueError, TypeError):
                            clean_area = None

                        obj, created = await Property.objects.aupdate_or_create(
                            external_id=ad_id,
                            defaults={
                                'title':         final_title,
                                'property_type': extract_property_type(final_title),
                                'price_display': price_val,
                                'area':          clean_area,
                                'city':          item.get("city", {}).get("name_ar", ""),
                                'district':      item.get("district", {}).get("name_ar", ""),
                                'purpose':       self.PURPOSE_MAP.get(item.get("purpose", ""), "غير محدد"),
                                'link':          f"https://dealapp.sa/ar/ad-details/{ad_id}?page=1",
                            }
                        )

                        if created:
                            total_saved += 1
                            self.stdout.write(self.style.SUCCESS(f"🆕 [حفظ] {final_title} | {price_val} ر.س"))
                        else:
                            total_updated += 1
                            self.stdout.write(self.style.WARNING(f"🟡 [تحديث] {final_title}"))

                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f"❌ خطأ في العرض {ad_id}: {e}"))

                # التحقق من وجود صفحة تالية بناءً على الرد الفعلي لإعلانات السيرفر
                if not data.get("hasNextPage"):
                    self.stdout.write("✅ وصلنا لآخر صفحة.")
                    break

                current_page = data.get("nextPage", current_page + 1)
                await human_delay(8.0, 15.0)

        self.stdout.write(self.style.SUCCESS(
            f"🎉 اكتملت المزامنة! محفوظ: {total_saved} | محدّث: {total_updated}"
        ))

    async def safe_fetch(self, client, page, retry=0):
        url     = "https://api.dealapp.sa/production/ad"
        
        # المعاملات الرسمية والمسموحة فقط من قِبل سيرفر الإعلانات لتفادي خطأ 400
        params  = {
            "limit": 10,
            "page":  page
        }
        headers = get_random_headers(self.TOKEN)

        await asyncio.sleep(random.uniform(1.5, 3.5))

        try:
            resp = await client.get(url, params=params, headers=headers)

            if resp.status_code == 200:
                return resp.json()

            if resp.status_code == 429 and retry < 5:
                base_wait = (2 ** retry) * 3
                jitter    = random.uniform(1.0, 4.0)
                wait_time = base_wait + jitter

                retry_after = resp.headers.get("Retry-After")
                if retry_after:
                    try:
                        wait_time = max(wait_time, float(retry_after))
                    except ValueError:
                        pass

                self.stdout.write(self.style.WARNING(
                    f"⏳ Rate limit — انتظار {wait_time:.1f}s (محاولة {retry+1}/5)..."
                ))
                await asyncio.sleep(wait_time)
                return await self.safe_fetch(client, page, retry + 1)

            if resp.status_code in [401, 403]:
                self.stdout.write(self.style.ERROR(
                    f"🔒 Error {resp.status_code} — التوكن انتهت صلاحيته أو غير صحيح، جدّد الـ Bearer Token."
                ))
                return None

            self.stdout.write(self.style.ERROR(
                f"🚫 API Error: {resp.status_code} — {resp.text[:150]}"
            ))
            return None

        except httpx.TimeoutException:
            if retry < 3:
                wait = random.uniform(5.0, 10.0)
                self.stdout.write(self.style.WARNING(f"⏱️ Timeout — إعادة المحاولة بعد {wait:.1f}s..."))
                await asyncio.sleep(wait)
                return await self.safe_fetch(client, page, retry + 1)
            self.stdout.write(self.style.ERROR("⏱️ Timeout متكرر، إيقاف."))
            return None

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"🌐 Connection Error: {e}"))
            return None