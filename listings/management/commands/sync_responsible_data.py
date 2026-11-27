import asyncio
import re
import json
import httpx
from playwright.async_api import async_playwright
from django.conf import settings
from listings.phones import normalize_phone
from django.core.management.base import BaseCommand
from django.core.files.base import ContentFile
from django.db.models import Count, Q
from listings.customers import note_name
from listings.models import Property, Customer, PropertyImage, PropertyRequest, PropertyMatch
from asgiref.sync import sync_to_async
from bs4 import BeautifulSoup

FAKE_NAMES = {
    "الاسم", "اسم صاحب الحساب", "اسم المعلن",
    "اسم مسؤول الإعلان", "غير معروف", "غير متوفر",
    "name", "", None
}

IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")

IMAGE_BLACKLIST_KEYWORDS = (
    "logo", "icon", "avatar", "flag", "banner",
    "placeholder", "spinner", "loading", "pixel",
    "tracking", "analytics", "ads", "advert",
)

MAX_IMAGES_PER_PROPERTY = 20

# ✅ كلمات وهمية للوصف — لو الوصف مجرد عنوان قسم مش محتوى
FAKE_DESCRIPTIONS = {
    "التفاصيل", "الوصف", "تفاصيل", "description", "details", "",
    "تواصل لا محدود مع الطلبات و الإعلانات",  # ✅ نص تسويقي وهمي
    "تواصل لا محدود",
}
PROPERTY_KEYWORDS = (
    "مساحة", "غرفة", "دور", "مجلس", "مطبخ", "موقف",
    "للبيع", "للإيجار", "للايجار", "شقة", "فيلا", "أرض",
    "عمارة", "مبنى", "صالة", "حمام", "بدروم", "ملحق",
    "تأسيس", "واجهة", "شارع", "حي", "موقع",
)


def is_valid_name(n):
    if not n or not isinstance(n, str):
        return False
    n = n.strip()
    return (
        n not in FAKE_NAMES
        and len(n) > 2
        and "deal" not in n.lower()
        and "http" not in n.lower()
        and "اسم" not in n
    )

def is_valid_phone(p):
    if not p or not isinstance(p, str):
        return False
    return "05" in p or "966" in p

def is_valid_description(d):
    if not d or not isinstance(d, str):
        return False
    d_stripped = d.strip()
    return (
        len(d_stripped) > 30
        and d_stripped not in FAKE_DESCRIPTIONS
        and any(kw in d_stripped for kw in PROPERTY_KEYWORDS)
    )


def is_valid_image_url(url):
    if not isinstance(url, str):
        return False
    url_lower = url.lower()
    has_valid_ext  = any(ext in url_lower for ext in IMAGE_EXTENSIONS)
    is_blacklisted = any(kw in url_lower for kw in IMAGE_BLACKLIST_KEYWORDS)
    is_reachable   = url.startswith("http") or url.startswith("/")
    return has_valid_ext and not is_blacklisted and is_reachable

def deep_search_json(data, target_keys):
    results = []
    if isinstance(data, dict):
        for k, v in data.items():
            if k in target_keys and v and isinstance(v, str) and len(v.strip()) > 2:
                results.append(v)
            elif isinstance(v, (dict, list)):
                results.extend(deep_search_json(v, target_keys))
    elif isinstance(data, list):
        for item in data:
            results.extend(deep_search_json(item, target_keys))
    return results


class Command(BaseCommand):
    help = 'سحب شامل للاسم، الرقم، والصور — للعقارات اللي عندها مطابقة فقط'

    async def download_images(self, prop, image_urls):
        existing_count = await sync_to_async(
            lambda: PropertyImage.objects.filter(property=prop).count()
        )()
        remaining_slots = MAX_IMAGES_PER_PROPERTY - existing_count
        if remaining_slots <= 0:
            self.stdout.write(f"📸 العقار وصل للحد الأقصى من الصور ({MAX_IMAGES_PER_PROPERTY}).")
            return

        urls_to_download = image_urls[:remaining_slots]

        async with httpx.AsyncClient() as client:
            for url in urls_to_download:
                try:
                    if not url.startswith('http'):
                        url = f"https://dealapp.sa{url}"
                    res = await client.get(url, timeout=30.0)
                    if res.status_code == 200:
                        file_name = url.split('/')[-1].split('?')[0]
                        if not any(file_name.endswith(ext) for ext in IMAGE_EXTENSIONS):
                            file_name += ".jpg"
                        def save_img():
                            img = PropertyImage(property=prop)
                            img.image.save(file_name, ContentFile(res.content), save=True)
                        await sync_to_async(save_img)()
                except:
                    pass

    async def send_match_alert(self, request_obj, property_obj):
        message = (
            f"🚨 تطابق عقاري جديد!\n\n"
            f"👤 العميل: {request_obj.customer.name}\n"
            f"📱 رقم العميل: {request_obj.customer.phone}\n"
            f"🏠 طلب العميل: {request_obj.property_type} في {request_obj.city}\n\n"
            f"✅ العقار المطابق: {property_obj.title}\n"
            f"💰 السعر: {property_obj.price_display or 'غير محدد'} ر.س\n"
            f"📍 الرابط: {property_obj.link or 'غير متوفر'}"
        )

        async with httpx.AsyncClient() as client:
            telegram_token   = settings.TELEGRAM_BOT_TOKEN
            telegram_chat_id = settings.TELEGRAM_CHAT_ID

            if telegram_token:
                try:
                    telegram_url = f"https://api.telegram.org/bot{telegram_token}/sendMessage"
                    await client.post(telegram_url, json={"chat_id": telegram_chat_id, "text": message}, timeout=10.0)
                    self.stdout.write(self.style.SUCCESS(f"📲 إشعار تليجرام → {request_obj.customer.name}"))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"⚠️ فشل تليجرام: {e}"))

            whatsapp_token  = "ضع_توكن_الواتساب_هنا"
            phone_number_id = "ضع_رقم_الهوية_هنا"
            recipient_phone = "ضع_رقمك_هنا"

            if whatsapp_token != "ضع_توكن_الواتساب_هنا":
                try:
                    whatsapp_url = f"https://graph.facebook.com/v17.0/{phone_number_id}/messages"
                    headers = {"Authorization": f"Bearer {whatsapp_token}", "Content-Type": "application/json"}
                    payload = {
                        "messaging_product": "whatsapp",
                        "to": recipient_phone,
                        "type": "text",
                        "text": {"body": message}
                    }
                    await client.post(whatsapp_url, headers=headers, json=payload, timeout=10.0)
                    self.stdout.write(self.style.SUCCESS(f"📲 إشعار واتساب → {request_obj.customer.name}"))
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"⚠️ فشل واتساب: {e}"))

    async def check_and_create_matches(self, prop):
        def matching_logic():
            filters = Q(city=prop.city)
            if prop.property_type:
                filters &= Q(property_type=prop.property_type)
            if prop.purpose:
                filters &= Q(purpose=prop.purpose)
            if prop.price_display:
                try:
                    price_num = float(str(prop.price_display).replace(",", "").strip())
                    filters &= Q(min_price__lte=price_num) & Q(max_price__gte=price_num)
                except (ValueError, AttributeError):
                    pass

            matching_requests = PropertyRequest.objects.filter(filters)
            new_matches = []
            for request in matching_requests:
                match, created = PropertyMatch.objects.get_or_create(
                    request=request,
                    property=prop,
                    defaults={'match_score': 100}
                )
                if created:
                    new_matches.append(request)
            return new_matches

        matched_requests = await sync_to_async(matching_logic)()
        if matched_requests:
            self.stdout.write(self.style.SUCCESS(f"🎯 {len(matched_requests)} طلب مطابق!"))
            for req in matched_requests:
                await self.send_match_alert(req, prop)
        else:
            self.stdout.write(f"🔍 لا توجد طلبات مطابقة.")

    async def run_scraper(self):
        def get_properties():
            empty_vals = ["", None, "غير متوفر", "اسم صاحب الحساب", "الاسم"]

            return list(
                Property.objects.annotate(img_count=Count('images'))
                .filter(matches__isnull=False)
                .filter(
                    Q(advertiser_name__in=empty_vals) |
                    Q(advertiser_phone__in=empty_vals) |
                    Q(description__isnull=True) |
                    Q(description="") |
                    Q(description="التفاصيل") |  # ✅ أعد سحب اللي فيها وصف وهمي
                    Q(img_count=0)
                )
                .exclude(link="")
                .exclude(link__isnull=True)
                .distinct()
            )

        properties_to_update = await sync_to_async(get_properties)()

        if not properties_to_update:
            self.stdout.write(self.style.SUCCESS("✅ كل العقارات محدثة."))
            return

        self.stdout.write(self.style.WARNING(f"📊 إجمالي العقارات ذات المطابقة: {len(properties_to_update)}"))

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                viewport={'width': 1280, 'height': 720}
            )
            page = await context.new_page()

            captured_data = {"name": "", "phone": "", "images": [], "description": ""}

            async def handle_response(response):
                if "application/json" in response.headers.get("content-type", ""):
                    try:
                        json_data = await response.json()

                        names = deep_search_json(json_data, [
                            "responsibleEmployeeName", "advertiserName", "fullName"
                        ])
                        phones = deep_search_json(json_data, [
                            "responsibleEmployeePhoneNumber", "phoneNumber", "phone"
                        ])

                        # ✅ شيلنا "details" و "text" — كانوا بيجيبوا عناوين مش محتوى
                        descriptions = deep_search_json(json_data, [
                            "description", "content", "body", "adDescription"
                        ])
                        # ✅ فلتر: بس النصوص الطويلة الحقيقية
                        descriptions = [d for d in descriptions if is_valid_description(d)]

                        valid_names = [n for n in names if is_valid_name(n)]
                        if valid_names and not captured_data["name"]:
                            captured_data["name"] = valid_names[0]

                        valid_phones = [ph for ph in phones if is_valid_phone(ph)]
                        if valid_phones and not captured_data["phone"]:
                            captured_data["phone"] = valid_phones[0]

                        if descriptions and not captured_data["description"]:
                            captured_data["description"] = descriptions[0]

                        imgs = deep_search_json(json_data, ["images", "pictures", "media"])
                        if imgs:
                            valid_imgs = [i for i in imgs if is_valid_image_url(i)]
                            captured_data["images"].extend(valid_imgs)
                    except:
                        pass

            page.on("response", handle_response)

            for prop in properties_to_update:
                link = prop.link
                if not link:
                    continue

                self.stdout.write(f"\n🌐 جاري فتح الرابط: {link}")
                captured_data["name"]        = ""
                captured_data["phone"]       = ""
                captured_data["images"]      = []
                captured_data["description"] = ""

                try:
                    await page.goto(link, timeout=60000, wait_until="domcontentloaded")
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(4)

                    try:
                        await page.locator("button:has-text('رقم'), button:has-text('إظهار')").first.click(timeout=2000)
                        await asyncio.sleep(2)
                    except:
                        pass

                    if not captured_data["description"]:
                        try:
                            # 1. ننتظر حتى يتواجد أي عنصر h4 يحتوي على الكلاس المطلوب
                            # استخدمنا CSS selector يتجاهل الـ _ngcontent
                            selector = "h4.typographyTextSmLd5Normal"
                            await page.wait_for_selector(selector, timeout=10000, state="attached")

                            # 2. تنفيذ كود Javascript داخل المتصفح لسحب النص وتنظيفه
                            description_clean = await page.evaluate('''
                                () => {
                                    const el = document.querySelector('h4.typographyTextSmLd5Normal');
                                    if (!el) return null;
                                    
                                    // innerText في المتصفح بيحول الـ <br> لسطور جديدة تلقائياً
                                    // وإحنا هنحول السطور الجديدة لمسافات عشان ندمج الكلام
                                    let text = el.innerText;
                                    return text.replace(/\\n/g, ' ').replace(/\\s+/g, ' ').trim();
                                }
                            ''')

                            if description_clean and is_valid_description(description_clean):
                                captured_data["description"] = description_clean
                                self.stdout.write(self.style.SUCCESS(f"📝 تم سحب الوصف بنجاح: {description_clean[:50]}..."))
                            else:
                                # محاولة أخيرة لو الكلاس نفسه اتغير (البحث بالتاغ h4 فقط)
                                self.stdout.write(self.style.WARNING("⚠️ محاولة البحث عن أي h4 يحتوي على نص عقاري..."))
                                description_clean = await page.evaluate('''
                                    () => {
                                        const h4s = Array.from(document.querySelectorAll('h4'));
                                        const target = h4s.find(h => h.innerText.includes('شقه') || h.innerText.includes('أرض') || h.innerText.includes('حي'));
                                        return target ? target.innerText.replace(/\\n/g, ' ').replace(/\\s+/g, ' ').trim() : null;
                                    }
                                ''')
                                if description_clean:
                                    captured_data["description"] = description_clean
                                    self.stdout.write(self.style.SUCCESS("🎯 تم العثور على الوصف عبر البحث الذكي"))

                        except Exception as e:
                            self.stdout.write(self.style.ERROR(f"💥 خطأ في سحب الوصف: {e}"))

                    name        = captured_data.get("name", "").strip()
                    phone       = captured_data.get("phone", "").strip()
                    description = captured_data.get("description", "").strip()

                    if not is_valid_name(name):
                        name = ""
                    if not is_valid_phone(phone):
                        phone = ""
                    if not is_valid_description(description):
                        description = ""

                    self.stdout.write(f"📡 Network → الاسم: '{name}' | الرقم: '{phone}'")

                    if not name or not phone:
                        html = await page.content()
                        json_blocks = re.findall(
                            r'<script[^>]*type="application/json"[^>]*>(.*?)</script>',
                            html, re.DOTALL
                        )
                        for block in json_blocks:
                            try:
                                data = json.loads(block)
                                if not name:
                                    names = deep_search_json(data, ["responsibleEmployeeName", "advertiserName", "fullName"])
                                    valid_names = [n for n in names if is_valid_name(n)]
                                    if valid_names:
                                        name = valid_names[0]
                                if not phone:
                                    phones = deep_search_json(data, ["responsibleEmployeePhoneNumber", "phoneNumber", "phone"])
                                    valid_phones = [ph for ph in phones if is_valid_phone(ph)]
                                    if valid_phones:
                                        phone = valid_phones[0]
                            except:
                                pass

                    if not captured_data["images"]:
                        dom_images = await page.evaluate(
                            "Array.from(document.querySelectorAll('img')).map(i => i.src)"
                        )
                        captured_data["images"] = [
                            img for img in dom_images if is_valid_image_url(img)
                        ]

                    if name or phone:
                        prop.advertiser_name  = name  if name  else prop.advertiser_name
                        prop.advertiser_phone = phone if phone else prop.advertiser_phone
                        if description:
                            prop.description = description

                        if phone:
                            def get_or_create_customer(c_phone, c_name):
                                customer, created = Customer.objects.get_or_create(
                                    phone=normalize_phone(c_phone),
                                    defaults={
                                        'name': c_name if c_name else 'عميل غير معروف',
                                        'customer_type': 'owner'
                                    }
                                )
                                if not created and not is_valid_name(customer.name) and is_valid_name(c_name):
                                    customer.name = c_name
                                    customer.save()
                                elif not created and is_valid_name(c_name):
                                    note_name(customer, c_name, 'listing')
                                return customer

                            customer_obj = await sync_to_async(get_or_create_customer)(phone, name)
                            prop.owner = customer_obj  # type: ignore[assignment]

                        await prop.asave()
                        self.stdout.write(self.style.SUCCESS(
                            f"✨ تم الحفظ: '{name}' | '{phone}' | وصف: {'✅' if description else '❌'}"
                        ))

                        await self.check_and_create_matches(prop)

                    else:
                        self.stdout.write(self.style.WARNING(f"⚠️ لم يُستخرج بيانات: {link}"))

                    images_to_download = list(dict.fromkeys(captured_data["images"]))
                    has_images = await sync_to_async(
                        lambda: PropertyImage.objects.filter(property=prop).exists()
                    )()

                    if images_to_download and not has_images:
                        self.stdout.write(f"📸 جاري تحميل الصور ({min(len(images_to_download), MAX_IMAGES_PER_PROPERTY)} من {len(images_to_download)})...")
                        await self.download_images(prop, images_to_download)
                        self.stdout.write(self.style.SUCCESS("🖼️ تم حفظ الصور بنجاح."))

                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"💥 خطأ: {e}"))

                await asyncio.sleep(2)

            await browser.close()

    def handle(self, *args, **options):
        asyncio.run(self.run_scraper())