import asyncio
import random
import httpx
from django.core.management.base import BaseCommand
from listings.models import PropertyRequest, Customer


USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


def get_random_headers(token: str) -> dict:
    ua         = random.choice(USER_AGENTS)
    is_chrome  = "Chrome" in ua
    is_firefox = "Firefox" in ua

    headers = {
        "authorization":   f"Bearer {token}",
        "accept":          "application/json, text/plain, */*",
        "accept-language": "ar-SA,ar;q=0.9,en-US;q=0.8,en;q=0.7",
        "accept-encoding": "gzip, deflate, br",
        "referer":         "https://dealapp.sa/ar/requests",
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
    help = 'مزامنة الطلبات من DealApp'

    TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiI2YTA4OTg3NjFkOTgzMGRiNjIyMmY0Y2IiLCJyb2xlIjoiQ0xJRU5UIiwic3RhdHVzIjoiQUNUSVZFIiwicGhvbmUiOiIrOTY2NTM4NTQ0MjY3IiwibmFtZSI6Ik1vaGFtZWQiLCJpYXQiOjE3Nzg5NDg5OTZ9.DEZWuu6hyttQctBgSW0UEk4QfJZxkCK2h_i86Ol-bIk"

    PURPOSE_MAP = {"BUY": "للبيع", "RENT": "للإيجار"}

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit", type=int, default=None,
            help="أقصى عدد طلبات يتم سحبها (افتراضيًا بدون حد أقصى)",
        )

    def handle(self, *args, **options):
        asyncio.run(self.fetch_and_sync(limit=options.get("limit")))

    async def fetch_and_sync(self, limit=None):
        total_saved   = 0
        total_updated = 0
        normal_page   = 1
        serious_page  = 1
        limit_reached = False

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            while True:
                self.stdout.write(f"📄 جاري سحب الصفحة {normal_page}...")
                data = await self.safe_fetch(client, normal_page, serious_page)

                if not data:
                    self.stdout.write(self.style.ERROR("🛑 فشل في جلب البيانات، إيقاف."))
                    break

                requests_list = data.get("data", [])
                if not requests_list:
                    self.stdout.write(self.style.WARNING("⚠️ لا توجد طلبات أخرى."))
                    break

                for item in requests_list:
                    ad_id = item.get("_id")
                    if not ad_id:
                        continue

                    try:
                        # ===== 1. بيانات العميل =====
                        client_info = item.get("client", {})
                        if not client_info:
                            continue

                        phone = str(client_info.get("phone") or client_info.get("id") or "").strip()
                        name  = str(client_info.get("name") or "عميل غير معروف").strip()

                        if not phone:
                            self.stdout.write(self.style.WARNING(f"⚠️ طلب {ad_id} بدون رقم هاتف، تم التخطي."))
                            continue

                        customer, _ = await Customer.objects.aupdate_or_create(
                            phone=phone,
                            defaults={
                                'name':          name,
                                'customer_type': 'buyer'
                            }
                        )

                        # ===== 2. نوع العقار والغرض =====
                        raw_purpose      = item.get("purpose", "")
                        purpose_ar       = self.PURPOSE_MAP.get(raw_purpose, "")
                        prop_type_data   = item.get("propertyType", {})
                        property_type_ar = prop_type_data.get("propertyType_ar", "") or prop_type_data.get("name_ar", "")
                        request_title    = f"مطلوب {property_type_ar} {purpose_ar}".strip()

                        # ===== 3. المساحة =====
                        rq       = item.get("relatedQuestions", {})
                        area_min = rq.get("minArea")
                        area_max = rq.get("maxArea")

                        if area_min and area_max and area_min != area_max:
                            area_str = f"{area_min} - {area_max} م²"
                        elif area_min or area_max:
                            area_str = f"{area_min or area_max} م²"
                        else:
                            area_str = ""

                        # ===== 4. السعر =====
                        price_type = item.get("priceType", "")
                        min_p      = item.get("minPrice") or 0
                        max_p      = item.get("maxPrice") or 0

                        if price_type == "MARKET" or (not min_p and not max_p):
                            price_display = "سعر السوق"
                            min_price_val = None
                            max_price_val = None
                        elif min_p and max_p and min_p != max_p:
                            price_display = f"{int(min_p):,} - {int(max_p):,} ريال"
                            min_price_val = min_p
                            max_price_val = max_p
                        else:
                            val           = min_p or max_p
                            price_display = f"{int(val):,} ريال"
                            min_price_val = val
                            max_price_val = val

                        # ===== 5. الأحياء والرابط =====
                        districts      = item.get("districts", [])
                        district_names = " - ".join([
                            d.get("name_ar", "") for d in districts
                            if isinstance(d, dict) and d.get("name_ar")
                        ])
                        link = f"https://dealapp.sa/ar/request-details/{ad_id}"

                        # ===== 6. الحفظ =====
                        obj, created = await PropertyRequest.objects.aupdate_or_create(
                            external_id=ad_id,
                            defaults={
                                'customer':      customer,
                                'title':         request_title,
                                'property_type': property_type_ar,
                                'purpose':       purpose_ar,
                                'city':          item.get("city", {}).get("name_ar", ""),
                                'district':      district_names,
                                'area':          area_str,
                                'price_display': price_display,
                                'min_price':     min_price_val,
                                'max_price':     max_price_val,
                                'link':          link,
                            }
                        )

                        if created:
                            total_saved += 1
                            self.stdout.write(self.style.SUCCESS(f"🆕 [حفظ] {request_title} | {name} | {price_display}"))
                        else:
                            total_updated += 1
                            self.stdout.write(self.style.WARNING(f"🟡 [تحديث] {request_title}"))

                        if limit is not None and (total_saved + total_updated) >= limit:
                            self.stdout.write(self.style.SUCCESS(f"🎯 وصلنا للحد الأقصى المطلوب ({limit})."))
                            limit_reached = True
                            break

                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f"❌ خطأ في الطلب {ad_id}: {e}"))

                if limit_reached:
                    break

                if not data.get("hasNextNormalPage"):
                    self.stdout.write("✅ وصلنا لآخر صفحة.")
                    break

                normal_page  = data.get("nextNormalPage", normal_page + 1)
                serious_page += 1
                await human_delay(8.0, 15.0)

        self.stdout.write(self.style.SUCCESS(
            f"🎉 اكتملت المزامنة! محفوظ: {total_saved} | محدّث: {total_updated}"
        ))

    async def safe_fetch(self, client, normal_page, serious_page, retry=0):
        url     = "https://api.dealapp.sa/production/request"
        params  = {
            "limit":       10,
            "mixRequests": "true",
            "normalPage":  normal_page,
            "seriousPage": serious_page,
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
                return await self.safe_fetch(client, normal_page, serious_page, retry + 1)

            if resp.status_code == 403:
                self.stdout.write(self.style.ERROR(
                    "🔒 403 Forbidden — التوكن انتهت صلاحيته، جدّد الـ Bearer Token."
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
                return await self.safe_fetch(client, normal_page, serious_page, retry + 1)
            self.stdout.write(self.style.ERROR("⏱️ Timeout متكرر، إيقاف."))
            return None

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"🌐 Connection Error: {e}"))
            return None