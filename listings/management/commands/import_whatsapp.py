"""Adds what customers sent on WhatsApp: properties they offer, and properties they want.

    manage.py import_whatsapp            shows what it read, changes nothing
    manage.py import_whatsapp --apply    adds it

Offers become our own listings, with the customer's photos; requests become our own requests.
Importing the same chat again adds nothing twice: an offer already in gets only the photos it
was missing, and a customer who already has a request is left alone.
"""
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from listings.api.match_filters import districts_in
from listings.customers import note_name
from listings.models import Customer, Property, PropertyImage, PropertyRequest, PropertyVideo
from listings.videos import MAX_VIDEOS_PER_PROPERTY
from listings.whatsapp_import import (
    MAX_IMAGES, chat_paths, find_offers, find_request, masked, read_chat, usable_images, usable_videos,
)

CITY, REGION = "الرياض", "منطقة الرياض"


def known_districts():
    names = set(Property.objects.exclude(district__isnull=True).exclude(district="").values_list("district", flat=True))
    for text in PropertyRequest.objects.values_list("district", flat=True):
        names.update(districts_in(text))
    # Long names are usually an address squeezed into the field, not a district.
    return {name.strip() for name in names if name and len(name.strip()) <= 25 and not any(c.isdigit() for c in name)}


def offer_external_id(chat, offer):
    who = "".join(ch for ch in (chat.phone or chat.customer_label) if ch.isalnum())[-12:]
    return f"whatsapp-{who}-{offer.key}"


class Command(BaseCommand):
    help = "يستورد العروض والطلبات من محادثات واتساب المصدّرة"

    def add_arguments(self, parser):
        root = Path(settings.BASE_DIR).parent
        parser.add_argument("--offers", default=str(root / "whatsapp ads"), help="فولدر محادثات العروض")
        parser.add_argument("--requests", default=str(root / "whatsapp requests"), help="فولدر محادثات الطلبات")
        parser.add_argument("--apply", action="store_true", help="أضف فعلاً (من غيره بيعرض بس)")

    def handle(self, *args, offers, requests, apply, **options):
        self.apply = apply
        self.known = known_districts()
        self.stdout.write("✅ إضافة فعلية" if apply else "👀 عرض فقط، مفيش حاجة هتتغير (ضيف --apply للإضافة)")
        self._offers(offers)
        self._requests(requests)

    def _customer(self, chat, customer_type):
        if not chat.phone:
            return None
        customer = Customer.objects.filter(phone=chat.phone).first()
        if customer and self.apply:
            note_name(customer, chat.customer_label, "whatsapp")
        if customer or not self.apply:
            return customer
        return Customer.objects.create(name=chat.customer_label, phone=chat.phone, customer_type=customer_type)

    def _offers(self, folder):
        paths = chat_paths(folder)
        self.stdout.write(f"\n🏠 العروض: {len(paths)} محادثة في {folder}")
        for path in paths:
            try:
                chat = read_chat(path)
            except (ValueError, OSError) as exc:
                self.stdout.write(self.style.ERROR(f"  ❌ {path.name}: {exc}"))
                continue
            offers = find_offers(chat, self.known)
            self.stdout.write(f"  📄 عميل {masked(chat.phone)}: {len(offers)} عرض، {len(chat.images)} ملف صور وفيديو")
            if not offers:
                self.stdout.write(self.style.WARNING("    ⚠️ مفيش رسالة فيها تفاصيل عقار واضحة، راجعها بنفسك"))
            for offer in offers:
                self._offer(chat, offer)

    def _offer(self, chat, offer):
        details = offer.details(self.known)
        photos = usable_images(chat, offer.images)
        videos = usable_videos(chat, offer.images, MAX_VIDEOS_PER_PROPERTY)
        shown = {k: v for k, v in details.items() if k != "description" and v}
        self.stdout.write(
            "    • " + " | ".join(f"{k}: {v}" for k, v in shown.items()) + f" | صور: {len(photos)} | فيديو: {len(videos)}"
        )
        missing = [label for key, label in (("district", "الحي"), ("price_display", "السعر"), ("property_type", "النوع")) if not details[key]]
        if missing:
            self.stdout.write(self.style.WARNING(f"    ⚠️ ناقص: {'، '.join(missing)}. هيتضاف وتقدر تكمّله من صفحة تعديل العقار"))
        external_id = offer_external_id(chat, offer)
        existing = Property.objects.filter(external_id=external_id).first()
        if existing:
            # Only what it has none of yet, so importing again never adds a second copy.
            new = photos if not existing.images.exists() else []
            new_videos = videos if not existing.videos.exists() else []
            added = "، ".join(filter(None, [new and f"هضيف {len(new)} صورة", new_videos and f"هضيف {len(new_videos)} فيديو"]))
            self.stdout.write(f"    ↩️ موجود قبل كده (رقم {existing.id})" + (f"، {added}" if added else ""))
            if self.apply:
                self._save_photos(existing, new[:MAX_IMAGES])
                self._save_videos(existing, new_videos)
            return
        if not self.apply:
            return
        with transaction.atomic():
            owner = self._customer(chat, "owner")
            prop = Property.objects.create(
                external_id=external_id, is_agency_property=True, owner=owner,
                title="", city=CITY, region=REGION, **details,
            )
            self._save_photos(prop, photos)
            self._save_videos(prop, videos)
        self.stdout.write(self.style.SUCCESS(f"    ✅ اتضاف عقار رقم {prop.id}: {prop.title}"))

    def _save_photos(self, prop, photos):
        for number, (name, data) in enumerate(photos, start=1):
            suffix = Path(name).suffix.lower() or ".jpg"
            PropertyImage.objects.create(property=prop, image=ContentFile(data, name=f"wa_{prop.id}_img_{number}{suffix}"))

    def _save_videos(self, prop, videos):
        for number, (name, data) in enumerate(videos, start=1):
            suffix = Path(name).suffix.lower() or ".mp4"
            PropertyVideo.objects.create(property=prop, video=ContentFile(data, name=f"wa_{prop.id}_video_{number}{suffix}"))

    def _requests(self, folder):
        paths = chat_paths(folder)
        self.stdout.write(f"\n🔎 الطلبات: {len(paths)} محادثة في {folder}")
        for path in paths:
            try:
                chat = read_chat(path)
            except (ValueError, OSError) as exc:
                self.stdout.write(self.style.ERROR(f"  ❌ {path.name}: {exc}"))
                continue
            customer = Customer.objects.filter(phone=chat.phone).first() if chat.phone else None
            if customer and customer.requests.exists():
                self.stdout.write(f"  ↩️ عميل {masked(chat.phone)}: عنده {customer.requests.count()} طلب عندنا بالفعل، مش هضيف طلب جديد")
                continue
            wanted = find_request(chat, self.known)
            if not wanted:
                self.stdout.write(self.style.WARNING(f"  ⚠️ عميل {masked(chat.phone)}: مش واضح هو عايز إيه، راجعها بنفسك"))
                continue
            shown = {k: v for k, v in wanted.items() if k != "staff_notes" and v}
            self.stdout.write(f"  📄 عميل {masked(chat.phone)}: " + " | ".join(f"{k}: {v}" for k, v in shown.items()))
            if not self.apply:
                continue
            with transaction.atomic():
                buyer = self._customer(chat, "tenant" if wanted["purpose"] == "للإيجار" else "buyer")
                if buyer is None:
                    buyer = Customer.objects.create(name=chat.customer_label or "عميل واتساب")
                request = PropertyRequest.objects.create(
                    customer=buyer, is_agency_request=True, city=CITY, region=REGION,
                    property_category=wanted["property_type"], title=f"مطلوب {wanted['property_type']} {wanted['purpose']}".strip(),
                    **wanted,
                )
            self.stdout.write(self.style.SUCCESS(f"    ✅ اتضاف طلب رقم {request.id}"))
