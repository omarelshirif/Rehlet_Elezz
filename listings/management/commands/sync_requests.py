import asyncio
import httpx
from django.core.management.base import BaseCommand
from listings.models import PropertyRequest, Customer
from django.utils.dateparse import parse_datetime

class Command(BaseCommand):
    help = 'مزامنة الطلبات مع فحص دقيق للبيانات'

    TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiI2OWRiOWIzYjUyYzc1YTQ1MTA5NTdjZmEiLCJyb2xlIjoiR1VFU1QiLCJzdGF0dXMiOiJERUFDVElWQVRFRCIsImlhdCI6MTc3NTk5OTgwM30.aOxAeOynlpYG8IZuBqVnKmnfn_a0peZ1tGOWHEdXxw0"
    HEADERS = {
        "authorization": f"Bearer {TOKEN}",
        "accept": "application/json",
        "accept-language": "ar",
        "referer": "https://dealapp.sa/",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
    }

    def handle(self, *args, **options):
        asyncio.run(self.fetch_and_sync())

    async def fetch_and_sync(self):
        normal_page = 1
        serious_page = 1
        total_saved = 0
        
        async with httpx.AsyncClient(headers=self.HEADERS, timeout=30) as client:
            while True:
                data = await self.safe_fetch(client, normal_page, serious_page)
                if not data: break

                items = data.get("data", [])
                if not items:
                    self.stdout.write(self.style.WARNING(f"⚠️ الصفحة {normal_page} لا تحتوي على بيانات (data list empty)"))
                    break

                for item in items:
                    # 1. جلب بيانات المستخدم بمرونة (نبحث في user أو client)
                    user_data = item.get("user") or item.get("client") or {}
                    
                    # 2. جلب المعرف الفريد (نبحث عنه في عدة أماكن لضمان عدم التخطي)
                    ext_user_id = user_data.get("_id") or user_data.get("id")
                    
                    if not ext_user_id:
                        # إذا لم نجد ID، سنستخدم الهاتف كمعرف بديل مؤقت لكي لا نضيع البيانات
                        ext_user_id = user_data.get("phone")
                    
                    if not ext_user_id:
                        self.stdout.write(self.style.ERROR(f"❌ تم تخطي عنصر في صفحة {normal_page}: لا يوجد معرف للمستخدم"))
                        continue

                    # 3. إنشاء/تحديث العميل
                    customer, created = await Customer.objects.aupdate_or_create(
                        external_id=ext_user_id,
                        defaults={
                            'name': user_data.get("name", "عميل ديل"),
                            'phone': user_data.get("phone", ""),
                            'customer_type': 'buyer'
                        }
                    )

                    # 4. حفظ الطلب
                    req_id = item.get("_id") or item.get("id")
                    if req_id:
                        prop_type_ar = item.get("propertyType", {}).get('propertyType_ar', 'عقار')
                        purpose = "للبيع" if item.get("purpose") == "BUY" else "للإيجار"
                        districts = item.get("districts", [])
                        district_names = " - ".join([d.get("name_ar", "") for d in districts if isinstance(d, dict)])

                        await PropertyRequest.objects.aupdate_or_create(
                            external_id=req_id,
                            defaults={
                                'customer': customer,
                                'property_type': prop_type_ar,
                                'purpose': purpose,
                                'city': item.get("city", {}).get("name_ar", ""),
                                'district': district_names,
                                'min_price': item.get("minPrice"),
                                'max_price': item.get("maxPrice"),
                                'created_at': parse_datetime(item.get("createdAt")) if item.get("createdAt") else None
                            }
                        )
                        total_saved += 1
                        if total_saved % 10 == 0:
                            self.stdout.write(self.style.SUCCESS(f"✅ تم حفظ {total_saved} طلب حتى الآن..."))

                if not data.get("hasNextNormalPage"): break
                normal_page = data.get("nextNormalPage", normal_page + 1)
                serious_page += 1
                await asyncio.sleep(0.5)

        self.stdout.write(self.style.SUCCESS(f"🎉 المهمة اكتملت! إجمالي المحفوظ: {total_saved}"))

    async def safe_fetch(self, client, normal_page, serious_page, retry=0):
        url = "https://api.dealapp.sa/production/request"
        params = {"limit": 10, "mixRequests": "true", "normalPage": normal_page, "seriousPage": serious_page}
        try:
            resp = await client.get(url, params=params)
            if resp.status_code == 429:
                await asyncio.sleep(10)
                return await self.safe_fetch(client, normal_page, serious_page, retry + 1)
            return resp.json() if resp.status_code == 200 else None
        except: return None