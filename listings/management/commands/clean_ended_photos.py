"""Says how much disk the photos of listings that ended at their source take, and deletes them
only when told to.

A listing counts when it ended at its source at least --days ago (90 unless said), came from
a source (ours and the ones staff added by hand are never touched), was not hidden by an
employee, and none of its matches was ever sent to a customer: what a customer was sent stays
so the conversation can be followed. A listing that comes back at its source gets its photos
again from the next sync, which downloads them for a listing that has none.

Without --delete nothing is removed: the command only reports. It is run by hand and belongs
to no schedule.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Exists, OuterRef
from django.utils import timezone

from listings.models import Property, PropertyImage, PropertyMatch

DEFAULT_DAYS = 90
# Ended yesterday may be a source's bad day: nothing this recent is ever deleted.
FEWEST_DAYS = 30
CHUNK = 500


def ended_listings(days):
    """The listings whose photos may go: ended at their source `days` ago or more."""
    sent = PropertyMatch.objects.filter(property=OuterRef("pk"), is_sent_to_customer=True)
    return (
        Property.objects.filter(
            is_active=False, source_ended_at__lt=timezone.now() - timedelta(days=days),
            is_agency_property=False, owner_accepted=False, hidden_by_staff=False,
        )
        .exclude(external_id__isnull=True).exclude(external_id="")
        .filter(~Exists(sent))
    )


def _size(file):
    """The file's size on disk, or 0 when there is no file behind the row."""
    if not file or not file.name:
        return 0
    try:
        return file.storage.size(file.name)
    except (OSError, NotImplementedError, ValueError):
        return 0


class Command(BaseCommand):
    help = "يحسب المساحة التي تأخذها صور الإعلانات المنتهية، ويحذفها فقط مع --delete"

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=DEFAULT_DAYS, help="الإعلانات المنتهية منذ هذا العدد من الأيام أو أكثر")
        parser.add_argument("--delete", action="store_true", help="احذف الصور فعلًا (بدونه يعرض الحجم فقط)")

    def handle(self, *args, **options):
        days = options["days"]
        if days < FEWEST_DAYS:
            raise CommandError(f"أقل مدة مسموحة {FEWEST_DAYS} يومًا.")
        listings = ended_listings(days)
        # The ids first: rows are deleted while the list is walked.
        ids = list(PropertyImage.objects.filter(property__in=listings).values_list("id", flat=True))
        count = size = removed = 0
        for start in range(0, len(ids), CHUNK):
            for photo in PropertyImage.objects.filter(id__in=ids[start:start + CHUNK]):
                count += 1
                size += _size(photo.image) + _size(photo.cleaned_image)
                if options["delete"]:
                    # One at a time: deleting the row is what removes its files and keeps the
                    # listing's photo counts right (see listings/signals.py).
                    photo.delete()
                    removed += 1
        megabytes = size / (1024 * 1024)
        summary = f"إعلانات منتهية منذ {days} يومًا أو أكثر: {listings.count()} | صورها: {count} | الحجم: {megabytes:,.1f} ميجا"
        if options["delete"]:
            self.stdout.write(f"{summary} | حُذفت: {removed}")
        else:
            self.stdout.write(f"{summary} | لم يُحذف شيء (تجربة: أضف --delete للحذف)")
