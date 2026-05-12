import asyncio
import httpx
from datetime import datetime
from django.core.management.base import BaseCommand
from listings.models import PropertyRequest, Customer
from django.utils.dateparse import parse_datetime

class Command(BaseCommand):
    help = 'مزامنة الطلبات مع نظام انتظار ذكي واستخراج متقدم للبيانات'

    TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiI2OWRiOWIzYjUyYzc1YTQ1MTA5NTdjZmEiLCJyb2xlIjoiR1VFU1QiLCJzdGF0dXMiOiJERUFDVElWQVRFRCIsImlhdCI6MTc3NTk5OTgwM30.aOxAeOynlpYG8IZuBqVnKmnfn_a0peZ1tGOWHEdXxw0"
    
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
        total_saved = 0
        normal_page = 1
        serious_page = 1

        async with httpx.AsyncClient(headers=self.HEADERS, timeout=30.0) as client:
            while True:
                self.stdout.write(f"📄 جاري سحب الصفحة {normal_page}...", ending=" ")
                data = await self.safe_fetch(client, normal_page, serious_page)
                
                if not data:
                    self.stdout.write(self.style.ERROR("\n🛑 توقف السكربت: فشل في جلب البيانات."))
                    break

                requests_list = data.get("data", [])
                if not requests_list:
                    self.stdout.write(self.style.WARNING("\n⚠️ لا توجد طلبات أخرى."))
                    break

                for item in requests_list:
                    ad_id = item.get("_id", "Unknown")
                    try:
                        # 1. معالجة بيانات العميل
                        client_info = item.get("client", {})
                        if not client_info: continue
                        
                        phone = client_info.get("phone", client_info.get("id"))
                        name = client_info.get("name", "عميل غير معروف")

                        customer, _ = await Customer.objects.aupdate_or_create(
                            phone=str(phone).strip(),
                            defaults={'name': name, 'customer_type': 'buyer'}
                        )

                        # 2. استخراج الغرض ونوع العقار (المنطق الجديد)
                        raw_purpose = item.get("purpose", "")
                        purpose_ar = self.PURPOSE_MAP.get(raw_purpose, "")
                        
                        prop_type_data = item.get("propertyType", {})
                        property_type_ar = prop_type_data.get("propertyType_ar", "")
                        
                        # بناء العنوان الكامل (اسم الطلب)
                        request_title = f"مطلوب {property_type_ar} {purpose_ar}".strip()

                        # 3. استخراج المساحة (المنطق الجديد)
                        rq = item.get("relatedQuestions", {})
                        area_min, area_max = rq.get("minArea"), rq.get("maxArea")
                        area_str = f"{area_min} م" if area_min == area_max else f"{area_min} - {area_max} م" if (area_min and area_max) else f"{area_min or area_max or ''} م"

                        # 4. استخراج السعر (المنطق الجديد)
                        price_type = item.get("priceType", "")
                        min_p, max_p = item.get("minPrice", 0), item.get("maxPrice", 0)
                        
                        if price_type == "MARKET":
                            price_display = "سعر السوق"
                        elif min_p and max_p:
                            price_display = f"{int(min_p):,} - {int(max_p):,} ريال" if min_p != max_p else f"{int(min_p):,} ريال"
                        else:
                            price_display = "سعر السوق"

                        # 5. معالجة الأحياء والروابط
                        districts = item.get("districts", [])
                        district_names = " - ".join([d.get("name_ar", "") for d in districts if isinstance(d, dict)])
                        link = f"https://dealapp.sa/ar/request-details/{ad_id}"

                        # 6. الحفظ في قاعدة البيانات
                        await PropertyRequest.objects.aupdate_or_create(
                            external_id=ad_id,
                            defaults={
                                'customer': customer,
                                'title': request_title,
                                'property_type': property_type_ar,
                                'purpose': purpose_ar,
                                'city': item.get("city", {}).get("name_ar", ""),
                                'district': district_names,
                                'area': area_str,        # تأكد من وجود حقل المساحة في الموديل
                                'price_display': price_display, # تأكد من وجود حقل السعر (نصي) في الموديل
                                'link': link,            # تأكد من وجود حقل اللينك في الموديل
                                'created_at': parse_datetime(item.get("createdAt")) if item.get("createdAt") else None
                            }
                        )
                        total_saved += 1

                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f"\n❌ خطأ في الطلب {ad_id}: {e}"))

                self.stdout.write(self.style.SUCCESS(f"✅ {total_saved} طلب"))

                if not data.get("hasNextNormalPage"):
                    break
                
                normal_page = data.get("nextNormalPage", normal_page + 1)
                serious_page += 1
                await asyncio.sleep(1.5) # وقت انتظار ثابت بين الصفحات

        self.stdout.write(self.style.SUCCESS(f"🎉 المزامنة اكتملت! إجمالي المحفوظ: {total_saved}"))

    async def safe_fetch(self, client, normal_page, serious_page, retry=0):
        url = "https://api.dealapp.sa/production/request"
        params = {"limit": 10, "mixRequests": "true", "normalPage": normal_page, "seriousPage": serious_page}
        
        try:
            resp = await client.get(url, params=params)
            
            if resp.status_code == 200:
                return resp.json()
            
            # نظام الانتظار الجديد بناءً على الكود اللي بعته
            if resp.status_code == 429:
                wait_time = 5 * (retry + 1)
                self.stdout.write(self.style.WARNING(f"\n   ⏳ Rate limit - انتظار {wait_time} ثانية (محاولة {retry+1}/5)..."))
                await asyncio.sleep(wait_time)
                if retry < 5:
                    return await self.safe_fetch(client, normal_page, serious_page, retry + 1)
            
            self.stdout.write(self.style.ERROR(f"\n❌ خطأ API: {resp.status_code}"))
            return None
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"\n🌐 خطأ اتصال: {e}"))
            return None