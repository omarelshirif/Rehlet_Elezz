import asyncio
import re
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup
from django.core.management.base import BaseCommand
from listings.models import Property

class Command(BaseCommand):
    help = 'تحديث بيانات مسؤول الإعلان للعقارات الموجودة في قاعدة البيانات'

    def re_get(self, html, pattern):
        m = re.search(pattern, html)
        return m.group(1) if m else ""

    def extract_responsible_info(self, html):
        """استخراج البيانات باستخدام نفس منطق الكود الخاص بك"""
        # جلب البيانات من الـ JSON المخفي في الصفحة كما في ملفك الأصلي
        name = self.re_get(html, r'"responsibleEmployeeName":"([^"]+)"')
        phone = self.re_get(html, r'"responsibleEmployeePhoneNumber":"([^"]+)"')
        ad_id_internal = self.re_get(html, r'"_id":"([^"]+)"')
        
        return name, phone, ad_id_internal

    async def run_scraper(self):
        # 1. جلب العقارات التي ليس لها بيانات مسؤول من قاعدة البيانات
        # سنفترض أن الحقل هو advertiser_name و advertiser_phone
        properties_to_update = Property.objects.filter(advertiser_name__in=["", None]).exclude(ad_link="")
        
        if not properties_to_update.exists():
            self.stdout.write(self.style.SUCCESS("لا توجد عقارات تحتاج لتحديث البيانات حالياً."))
            return

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False) # اتركها False لمتابعة العملية
            context = await browser.new_context(
                permissions=["geolocation"],
                geolocation={"latitude": 24.7136, "longitude": 46.6753},
                locale="ar-SA",
            )
            page = await context.new_page()

            properties_to_update = Property.objects.filter(advertiser_name__in=["", None]).exclude(ad_link="")
            for prop in properties_to_update:
                prop: Property = prop
                current_link = prop.ad_link
                if not current_link:
                    self.stdout.write(self.style.WARNING(f"⚠️ العقار رقم {prop.pk} ليس له رابط، تم تخطيه."))
                    continue

                self.stdout.write(f"🔍 فحص الرابط: {current_link}")
    
                try:
                    await page.goto(current_link, timeout=60000)
                    await page.wait_for_load_state("domcontentloaded")
                    await page.wait_for_timeout(5000)
        
                    html = await page.content()
                    name, phone, internal_id = self.extract_responsible_info(html)

                    if name or phone:
                        prop.advertiser_name = name
                        prop.advertiser_phone = phone
                        await prop.asave()
                        self.stdout.write(self.style.SUCCESS(f"✅ تم تحديث المسؤول: {name}"))

                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"❌ خطأ في الرابط {current_link}: {e}"))
                
                await asyncio.sleep(1) # تأخير بسيط لتجنب الحظر

            await browser.close()

    def handle(self, *args, **options):
        self.stdout.write("🚀 بدء عملية مزامنة بيانات المسؤولين...")
        asyncio.run(self.run_scraper())