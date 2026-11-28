"""Puts right the rows two bugs left behind, found in the platform review of 2026-11-28.
Safe to run again: a row that is already right is left alone.

1. Saving the edit form marked every field as corrected by staff, the empty ones too, so the
   sync stopped filling them. An empty field is taken off a listing's or request's list of
   corrected fields (a correction is never "leave it empty for ever").
2. Aqar's sync wrote a street, an address or a piece of the advert's text where the district
   goes. Those are replaced by the district in them, or emptied, and matched again.
"""
from django.core.management.base import BaseCommand

from listings.districts import clean_district
from listings.models import Property, PropertyRequest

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
        note = " (تجربة، لم يُحفظ شيء)" if dry_run else ""
        self.stdout.write(
            f"حقول فارغة رجعت تتحدث من المصدر: {released} | أحياء صُحّحت: {cleaned} | أحياء أُفرغت: {emptied}{note}"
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
