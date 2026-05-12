import asyncio
import httpx
from django.core.management.base import BaseCommand
from listings.models import Property
from django.utils.dateparse import parse_datetime

class Command(BaseCommand):
    help = 'مزامنة العروض مع جلب العنوان المكتوب في الموقع بدقة'

    TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiI2OWRiOWIzYjUyYzc1YTQ1MTA5NTdjZmEiLCJyb2xlIjoiR1VFU1QiLCJzdGF0dXMiOiJERUFDVElWQVRFRCIsImlhdCI6MTc3NTk5OTgwM30.aOxAeOynlpYG8IZuBqVnKmnfn_a0peZ1tGOWHEdXxw0"

    HEADERS = {
        "authorization": f"Bearer {TOKEN}",
        "accept": "application/json",
        "accept-language": "ar",
        "referer": "https://dealapp.sa/",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
    }

    PURPOSE_MAP = {"BUY": "للبيع", "SALE": "للبيع", "RENT": "للإيجار"}

    def build_title(self, item):
        """
        بناء العنوان بنفس طريقة الموقع:
        نوع العقار + النوع الفرعي (لو موجود) + الغرض
        مثال: شقة روف للبيع
        """
        parts = []

        # 1. نوع العقار الرئيسي → "شقة"
        prop_type = (
            item.get("propertyType", {}).get("name_ar")
            or item.get("propertyType", {}).get("propertyType_ar")
            or item.get("type_ar")
            or ""
        ).strip()
        if prop_type:
            parts.append(prop_type)

        # 2. النوع الفرعي → "روف" (الحقل اللي بيحمل التخصص)
        sub_type = (
            item.get("propertySubType", {}).get("name_ar")
            or item.get("subType", {}).get("name_ar")
            or item.get("subPropertyType", {}).get("name_ar")
            or item.get("subType_ar")
            or ""
        ).strip()
        if sub_type:
            parts.append(sub_type)

        # 3. الغرض → "للبيع" أو "للإيجار"
        purpose_raw = item.get("purpose", "")
        purpose_label = self.PURPOSE_MAP.get(purpose_raw, "")
        if purpose_label:
            parts.append(purpose_label)

        # لو اتجمعت الأجزاء رجّع العنوان المركب
        if parts:
            return " ".join(parts)

        # Fallback: لو مفيش حاجة خالص
        return item.get("title", "عقار").strip() or "عقار"

    def handle(self, *args, **options):
        asyncio.run(self.fetch_and_sync_ads())

    async def fetch_and_sync_ads(self):
        total_saved = 0
        current_page = 1

        async with httpx.AsyncClient(headers=self.HEADERS) as client:
            while True:
                self.stdout.write(f"📄 جاري فحص الصفحة {current_page}...")
                data = await self.safe_fetch(client, current_page)

                if not data or not isinstance(data, dict):
                    break

                ads_list = data.get("data", [])
                if not ads_list:
                    break

                for item in ads_list:
                    ad_id = item.get("_id")
                    if not ad_id:
                        continue

                    try:
                        purpose_raw = item.get("purpose", "")
                        contract_type = self.PURPOSE_MAP.get(purpose_raw, "غير محدد")

                        final_title = self.build_title(item)

                        raw_price = item.get("price", 0)
                        try:
                            clean_price = float(raw_price) if raw_price else 0.0
                        except:
                            clean_price = 0.0

                        raw_area = item.get("area", 0)
                        try:
                            clean_area = float(raw_area) if raw_area else 0.0
                        except:
                            clean_area = 0.0

                        obj, created = await Property.objects.aupdate_or_create(
                            external_id=ad_id,
                            defaults={
                                'title': final_title,
                                'price': clean_price,
                                'area_sqm': clean_area,
                                'city': item.get("city", {}).get("name_ar", ""),
                                'district': item.get("district", {}).get("name_ar", ""),
                                'contract_type': contract_type,
                                'ad_link': f"https://dealapp.sa/ar/ad-details/{ad_id}?page=1",
                                'created_at': parse_datetime(item.get("createdAt")) if item.get("createdAt") else None
                            }
                        )

                        status = "🆕 [حفظ]" if created else "🟡 [تحديث]"
                        style = self.style.SUCCESS if created else self.style.WARNING
                        self.stdout.write(style(f"{status} {final_title}"))

                        if created:
                            total_saved += 1

                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f"❌ خطأ في العرض {ad_id}: {e}"))

                if not data.get("hasNextPage"):
                    break

                current_page = data.get("nextPage", current_page + 1)
                await asyncio.sleep(1.5)

        self.stdout.write(self.style.SUCCESS(f"🎉 تم الانتهاء! إجمالي المحفوظ: {total_saved}"))

    async def safe_fetch(self, client, page, retry=0):
        url = "https://api.dealapp.sa/production/ad"
        try:
            resp = await client.get(url, params={"page": page, "limit": 10}, timeout=20.0)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 429 and retry < 5:
                await asyncio.sleep(10 * (retry + 1))
                return await self.safe_fetch(client, page, retry + 1)
            return None
        except:
            return None