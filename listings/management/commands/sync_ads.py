import asyncio
import httpx
from django.core.management.base import BaseCommand
from listings.models import Property
from django.utils.dateparse import parse_datetime


def extract_property_type(title: str) -> str:
    """أول كلمة من العنوان = نوع العقار"""
    if not title:
        return ""
    return title.strip().split()[0]


class Command(BaseCommand):
    help = 'مزامنة العروض من DealApp'

    TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJfaWQiOiI2OWVhNWZkZjBlMzlkNDUxNzNiODgzODYiLCJyb2xlIjoiR1VFU1QiLCJzdGF0dXMiOiJERUFDVElWQVRFRCIsImlhdCI6MTc3Njk2NzY0N30.i-crBj8E-vaqD7psXMAXtWeiJnJtmbUgc-KF5de6Sd8"

    HEADERS = {
        "authorization": f"Bearer {TOKEN}",
        "accept": "application/json",
        "accept-language": "ar",
        "referer": "https://dealapp.sa/",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
    }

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

        purpose_raw = item.get("purpose", "")
        purpose_label = self.PURPOSE_MAP.get(purpose_raw, "")
        if purpose_label:
            parts.append(purpose_label)

        if parts:
            return " ".join(parts)

        return item.get("title", "عقار").strip() or "عقار"

    def handle(self, *args, **options):
        asyncio.run(self.fetch_and_sync_ads())

    async def fetch_and_sync_ads(self):
        total_saved = 0
        total_updated = 0
        current_page = 1

        async with httpx.AsyncClient(headers=self.HEADERS) as client:
            while True:
                self.stdout.write(f"📄 جاري فحص الصفحة {current_page}...")
                data = await self.safe_fetch(client, current_page)

                if not data or not isinstance(data, dict):
                    self.stdout.write(self.style.ERROR("❌ لم يتم استلام بيانات، إيقاف."))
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

                        # ✅ price_display حقل CharField → نخزن كـ string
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

                        # ✅ الحقول مطابقة للموديل بالظبط
                        obj, created = await Property.objects.aupdate_or_create(
                            external_id=ad_id,
                            defaults={
                                'title':         final_title,
                                'property_type': extract_property_type(final_title),  # ✅ أول كلمة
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

                # ✅ شرط إيقاف الـ pagination الصحيح
                if not data.get("hasNextPage"):
                    self.stdout.write("✅ وصلنا لآخر صفحة.")
                    break

                current_page = data.get("nextPage", current_page + 1)
                await asyncio.sleep(1.5)

        self.stdout.write(self.style.SUCCESS(
            f"🎉 تم الانتهاء! محفوظ: {total_saved} | محدّث: {total_updated}"
        ))

    async def safe_fetch(self, client, page, retry=0):
        url = "https://api.dealapp.sa/production/ad"
        try:
            resp = await client.get(url, params={"page": page, "limit": 10}, timeout=20.0)

            if resp.status_code == 200:
                return resp.json()

            if resp.status_code == 429 and retry < 5:
                wait = 10 * (retry + 1)
                self.stdout.write(self.style.WARNING(f"⏳ Rate limit، انتظار {wait}s..."))
                await asyncio.sleep(wait)
                return await self.safe_fetch(client, page, retry + 1)

            self.stdout.write(self.style.ERROR(f"🚫 API Error: {resp.status_code} - {resp.text[:150]}"))
            return None

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"📡 Connection Error: {e}"))
            return None