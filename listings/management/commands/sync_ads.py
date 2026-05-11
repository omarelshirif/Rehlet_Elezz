import asyncio
import httpx
import re
from django.core.management.base import BaseCommand
from listings.models import Property
from django.contrib.auth.models import User

class Command(BaseCommand):
    help = 'سحب العروض مع تصحيح رابط الإعلان واستخراج بيانات المسؤول'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=10, help='عدد العروض المطلوب سحبها')

    TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiI2OWRiOWIzYjUyYzc1YTQ1MTA5NTdjZmEiLCJyb2xlIjoiR1VFU1QiLCJzdGF0dXMiOiJERUFDVElWQVRFRCIsImlhdCI6MTc3NTk5OTgwM30.aOxAeOynlpYG8IZuBqVnKmnfn_a0peZ1tGOWHEdXxw0"
    
    HEADERS = {
        "authorization": f"Bearer {TOKEN}",
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "accept-language": "ar",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36"
    }

    def re_get(self, html, pattern):
        m = re.search(pattern, html)
        return m.group(1) if m else ""

    async def fetch_ad_details_from_html(self, client, ad_id):
        # تم تصحيح الرابط ليكون بالصيغة المطلوبة
        correct_link = f"https://dealapp.sa/ar/ad-details/{ad_id}?page=1"
        try:
            response = await client.get(correct_link, follow_redirects=True)
            if response.status_code == 200:
                html = response.text
                resp_name = self.re_get(html, r'"responsibleEmployeeName":"([^"]+)"')
                resp_phone = self.re_get(html, r'"responsibleEmployeePhoneNumber":"([^"]+)"')
                
                return {
                    "name": resp_name or "غير معروف",
                    "phone": resp_phone or "لا يوجد رقم"
                }
        except Exception:
            pass
        return {"name": "خطأ في السحب", "phone": ""}

    async def handle_async(self, limit):
        api_url = "https://api.dealapp.sa/production/ad"
        page = 1
        saved_count = 0
        admin_user = await User.objects.afirst()

        async with httpx.AsyncClient(headers=self.HEADERS, timeout=30) as client:
            while saved_count < limit:
                self.stdout.write(f"📄 جاري فحص الصفحة {page}...")
                params = {"limit": 10, "page": page}
                
                try:
                    response = await client.get(api_url, params=params)
                    data = response.json()
                    items = data.get("data", [])
                    if not items: break

                    for item in items:
                        if saved_count >= limit: break
                        
                        ad_id = item.get("_id")
                        if not ad_id: continue

                        # استخراج بيانات المسؤول باستخدام الرابط الصحيح
                        self.stdout.write(f"🔍 استخراج بيانات المسؤول للعقار {ad_id}...")
                        adv_info = await self.fetch_ad_details_from_html(client, ad_id)

                        # حفظ البيانات
                        prop, created = await Property.objects.aupdate_or_create(
                            external_id=ad_id,
                            defaults={
                                'title': item.get('propertyType', {}).get('propertyType_ar', 'عقار'),
                                'price': item.get("price", 0),
                                'city': item.get("city", {}).get("name_ar", ""),
                                'district': item.get("district", {}).get("name_ar", ""),
                                'contract_type': "للبيع" if item.get("purpose") in ["BUY", "SALE"] else "للإيجار",
                                # تخزين الرابط بالصيغة الصحيحة
                                'ad_link': f"https://dealapp.sa/ar/ad-details/{ad_id}?page=1",
                                'advertiser_name': adv_info['name'],
                                'advertiser_phone': adv_info['phone'],
                                'manager': admin_user,
                            }
                        )
                        saved_count += 1
                        self.stdout.write(self.style.SUCCESS(f"✅ تم حفظ: {prop.title} | المسؤول: {adv_info['name']}"))

                    if not data.get("hasNextPage"): break
                    page += 1
                    await asyncio.sleep(1.5)

                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"❌ حدث خطأ: {e}"))
                    break

    def handle(self, *args, **options):
        limit = options['limit']
        asyncio.run(self.handle_async(limit))