"""Fills what stored Haraj listings are missing from the licence paragraph their own stored
description ends with (see listings/haraj.py): price, area, rooms, street width, facade, age,
plan number, district and the place on the map. Nothing is asked of Haraj.

Only an empty field is filled: one that already holds a value, or that an employee corrected
by hand, is left exactly as it is. Without --apply it changes nothing and only says what it
would fill. Run by hand, once; the sync reads the paragraph itself from then on.
"""
from collections import Counter

from django.core.management.base import BaseCommand, CommandError

from listings.haraj import EXTERNAL_ID_PREFIX, licence_details, licence_fields
from listings.models import Property

FILLABLE = ("price_display", "area", "rooms", "street_width", "facade", "age", "plan_number", "district", "location_url")
LABELS = {
    "price_display": "السعر", "area": "المساحة", "rooms": "الغرف", "street_width": "عرض الشارع", "facade": "الواجهة",
    "age": "العمر", "plan_number": "رقم المخطط", "district": "الحي", "location_url": "الموقع على الخريطة",
}


def is_empty(listing, name):
    value = getattr(listing, name)
    # The sync writes "0" for a post that states no price.
    return value in (None, "") or (name == "price_display" and str(value).strip() == "0")


def missing_fields(listing, only=FILLABLE):
    """What the listing's own description can fill in it: {field: value}. `only` narrows it
    to the fields a run was allowed to fill."""
    stated = licence_fields(licence_details(listing.description), listing.property_type, listing.purpose)
    kept = set(listing.staff_edited_fields or ())
    return {name: stated[name] for name in only if name in stated and name not in kept and is_empty(listing, name)}


class Command(BaseCommand):
    help = "يملأ الحقول الفارغة في إعلانات حراج المخزّنة من فقرة «معلومات العقار حسب الرخصة» في وصفها"

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="اكتب التعديلات (بدونه يعرض ما سيُملأ فقط)")
        parser.add_argument("--all", action="store_true", help="يشمل الإعلانات المنتهية أيضًا")
        parser.add_argument(
            "--only", default="", help=f"الحقول المسموح بملئها فقط، بينها فاصلة. المتاح: {', '.join(FILLABLE)}",
        )

    def handle(self, *args, **options):
        only = tuple(name.strip() for name in options["only"].split(",") if name.strip()) or FILLABLE
        unknown = [name for name in only if name not in FILLABLE]
        if unknown:
            raise CommandError(f"حقول غير معروفة: {', '.join(unknown)}")
        listings = Property.objects.filter(external_id__startswith=EXTERNAL_ID_PREFIX).exclude(description="")
        if not options["all"]:
            listings = listings.filter(is_active=True)
        filled, touched = Counter(), 0
        for listing in listings.iterator(chunk_size=500):
            fields = missing_fields(listing, only)
            if not fields:
                continue
            touched += 1
            filled.update(list(fields))
            if options["apply"]:
                for name, value in fields.items():
                    setattr(listing, name, value)
                # Through save(), so the price's number is kept in step and matching sees the change.
                listing.save(update_fields=list(fields))
        parts = " | ".join(f"{LABELS[name]}: {filled[name]}" for name in FILLABLE if filled[name])
        verb = "مُلئت" if options["apply"] else "ستُملأ (تجربة، أضف --apply للكتابة)"
        self.stdout.write(f"إعلانات حراج {verb}: {touched}" + (f" | {parts}" if parts else ""))
