import asyncio
import httpx
from django.core.management.base import BaseCommand
from listings.models import PropertyRequest, Customer

class Command(BaseCommand):
    help = 'مزامنة الطلبات من DealApp'

    TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiI2OWVhNWZkZjBlMzlkNDUxNzNiODgzODYiLCJyb2xlIjoiR1VFU1QiLCJzdGF0dXMiOiJERUFDVElWQVRFRCIsImlhdCI6MTc3Njk2NzY0N30.i-crBj8E-vaqD7psXMAXtWeiJnJtmbUgc-KF5de6Sd8"

    HEADERS = {
        "authorization": f"Bearer {TOKEN}",
        "accept": "application/json",
        "accept-language": "ar",
        "referer": "https://dealapp.sa/",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
    }

    PURPOSE_MAP = {"BUY": "للبيع", "RENT": "للإيجار"}

    def handle(self, *args, **options):
        asyncio.run(self.fetch_and_sync())

    async def fetch_and_sync(self):
        total_saved    = 0
        total_updated  = 0
        normal_page    = 1
        serious_page   = 1

        async with httpx.AsyncClient(headers=self.HEADERS, timeout=30.0) as client:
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
                        # ✅ created_at مش في defaults لأنه auto_now_add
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
                                'min_price':     min_price_val,   # ✅ للمطابقة الرقمية
                                'max_price':     max_price_val,   # ✅ للمطابقة الرقمية
                                'link':          link,
                            }
                        )

                        if created:
                            total_saved += 1
                            self.stdout.write(self.style.SUCCESS(f"🆕 [حفظ] {request_title} | {name} | {price_display}"))
                        else:
                            total_updated += 1
                            self.stdout.write(self.style.WARNING(f"🟡 [تحديث] {request_title}"))

                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f"❌ خطأ في الطلب {ad_id}: {e}"))

                # ===== Pagination =====
                if not data.get("hasNextNormalPage"):
                    self.stdout.write("✅ وصلنا لآخر صفحة.")
                    break

                normal_page  = data.get("nextNormalPage", normal_page + 1)
                serious_page += 1
                await asyncio.sleep(1.5)

        self.stdout.write(self.style.SUCCESS(
            f"🎉 اكتملت المزامنة! محفوظ: {total_saved} | محدّث: {total_updated}"
        ))

    async def safe_fetch(self, client, normal_page, serious_page, retry=0):
        url    = "https://api.dealapp.sa/production/request"
        params = {
            "limit":        10,
            "mixRequests":  "true",
            "normalPage":   normal_page,
            "seriousPage":  serious_page
        }
        try:
            resp = await client.get(url, params=params)

            if resp.status_code == 200:
                return resp.json()

            if resp.status_code == 429 and retry < 5:
                wait_time = 5 * (retry + 1)
                self.stdout.write(self.style.WARNING(f"⏳ Rate limit — انتظار {wait_time}s (محاولة {retry+1}/5)..."))
                await asyncio.sleep(wait_time)
                return await self.safe_fetch(client, normal_page, serious_page, retry + 1)

            self.stdout.write(self.style.ERROR(f"🚫 API Error: {resp.status_code} — {resp.text[:150]}"))
            return None

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"🌐 Connection Error: {e}"))
            return None