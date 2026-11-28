"""Puts right the rows the platform review of 2026-11-28 found left behind.
Safe to run again: a row that is already right is left alone.

1. Saving the edit form marked every field as corrected by staff, the empty ones too, so the
   sync stopped filling them. An empty field is taken off a listing's or request's list of
   corrected fields (a correction is never "leave it empty for ever").
2. Aqar's sync wrote a street, an address or a piece of the advert's text where the district
   goes. Those are replaced by the district in them, or emptied, and matched again.
3. A photo the check for advertiser details could not read was shown like any other. It is
   hidden now, like an advert, and the listings that hold one are counted again so that one
   left with nothing to show leaves the site and the matches.
"""
from django.core.management.base import BaseCommand

from listings.districts import clean_district
from listings.matcher import recount_advert_photos
from listings.models import Property, PropertyImage, PropertyRequest

# Not fields of the record: marks that staff manage its photos or videos themselves.
MEDIA_MARKS = {"images", "videos"}
AQAR_ID = r"^[0-9]+$"


class Command(BaseCommand):
    help = "يصحح الحقول المثبّتة وهي فارغة وقيم الحي التي ليست أحياء"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="اعرض ما سيتغير دون حفظ")

    def handle(self, *args, dry_run=False, **options):
        released = sum(self._release_empty_fields(model, dry_run) for model in (Property, PropertyRequest))
        cleaned, emptied = self._clean_districts(dry_run)
        recounted = self._recount_unread_photos(dry_run)
        note = " (تجربة، لم يُحفظ شيء)" if dry_run else ""
        self.stdout.write(
            f"حقول فارغة رجعت تتحدث من المصدر: {released} | أحياء صُحّحت: {cleaned} | أحياء أُفرغت: {emptied}"
            f" | عقارات أُعيد عدّ صورها المخفية: {recounted}{note}"
        )

    def _release_empty_fields(self, model, dry_run):
        released = 0
        for row in model.objects.exclude(staff_edited_fields=[]):
            kept = [
                field for field in row.staff_edited_fields
                if field in MEDIA_MARKS or getattr(row, field, None) not in (None, "")
            ]
            if kept != row.staff_edited_fields:
                released += len(row.staff_edited_fields) - len(kept)
                if not dry_run:
                    model.objects.filter(pk=row.pk).update(staff_edited_fields=kept)
        return released

    def _recount_unread_photos(self, dry_run):
        """How many listings hold a photo that could not be read; each is counted again."""
        unread = PropertyImage.objects.filter(clean_status=PropertyImage.UNREADABLE)
        listings = list(unread.order_by().values_list("property_id", flat=True).distinct())
        if not dry_run:
            recount_advert_photos(listings)
        return len(listings)

    def _clean_districts(self, dry_run):
        cleaned = emptied = 0
        rows = (
            Property.objects.filter(external_id__regex=AQAR_ID)
            .exclude(district__isnull=True).exclude(district="")
            .values_list("id", "district", "staff_edited_fields")
        )
        for pk, district, edited in rows.iterator():
            right = clean_district(district)
            if right == district or "district" in edited:
                continue
            cleaned, emptied = cleaned + bool(right), emptied + (not right)
            if not dry_run:
                # update() skips signals, so queue the row for matching here.
                Property.objects.filter(pk=pk).update(district=right, matched_at=None)
        return cleaned, emptied
