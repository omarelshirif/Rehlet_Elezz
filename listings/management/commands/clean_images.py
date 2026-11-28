"""Checks listing photos for an advertiser's name, number or logo, a batch with every hourly
cycle (IMAGE_CLEANING_PER_HOUR of them): our own listings first, then the ones with matches
staff see, then the rest. The photos themselves are never changed (see listings/image_cleaning.py).

--retry-unreadable, run by hand, reads again the photos an earlier run could not read."""
from collections import Counter

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from listings.image_cleaning import check_images
from listings.image_reader import ReaderUnavailable
from listings.matcher import visible_match_q
from listings.models import PropertyImage, PropertyMatch
from listings.sync_runner import result_line

# Photos read side by side, then saved together: one write to the database per round.
ROUND = 800
WORKERS = 4


def waiting_photo_ids(limit):
    """Up to `limit` unchecked photos, the ones most likely to be shown or sent first."""
    unchecked = PropertyImage.objects.filter(clean_status=PropertyImage.UNCHECKED).exclude(image="").exclude(image=None)
    matched = PropertyMatch.objects.filter(visible_match_q()).values("property_id")
    tiers = (
        unchecked.filter(property__is_agency_property=True),
        unchecked.filter(property_id__in=matched),
        unchecked.filter(property__is_active=True),
        unchecked,
    )
    picked = {}
    for tier in tiers:
        if len(picked) >= limit:
            break
        # Newest first. A photo already picked by an earlier tier comes up again here, so more
        # than what is still needed is asked for.
        for pk in tier.order_by("-id").values_list("id", flat=True)[:limit]:
            picked.setdefault(pk)
            if len(picked) >= limit:
                break
    return list(picked)


def unreadable_photo_ids(limit):
    """Up to `limit` photos an earlier run could not read, newest first."""
    unreadable = PropertyImage.objects.filter(clean_status=PropertyImage.UNREADABLE).exclude(image="").exclude(image=None)
    return list(unreadable.order_by("-id").values_list("id", flat=True)[:limit])


class Command(BaseCommand):
    help = "يفحص صور الإعلانات ويزيل بيانات المعلن من نسخة منها، مع بقاء الأصل"

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, help="أقصى عدد صور في هذه المرة (الافتراضي من الإعدادات)")
        parser.add_argument("--workers", type=int, default=WORKERS, help="عدد القارئات التي تعمل معًا")
        parser.add_argument("--retry-unreadable", action="store_true", help="أعد قراءة الصور التي تعذرت قراءتها من قبل")

    def handle(self, *args, **options):
        if not settings.IMAGE_CLEANING_ENABLED:
            self.stdout.write("فحص الصور متوقف من الإعدادات.")
            return
        limit = settings.IMAGE_CLEANING_PER_HOUR if options["limit"] is None else options["limit"]
        if limit <= 0:
            self.stdout.write("الفحص التلقائي للصور متوقف: تُفحص الصورة عند إرسالها فقط.")
            return
        retrying = options.get("retry_unreadable")
        status = PropertyImage.UNREADABLE if retrying else PropertyImage.UNCHECKED
        ids = unreadable_photo_ids(limit) if retrying else waiting_photo_ids(limit)
        found = Counter()
        skipped = 0
        for start in range(0, len(ids), ROUND):
            images = PropertyImage.objects.filter(id__in=ids[start:start + ROUND], clean_status=status)
            try:
                checked = check_images(images, workers=max(options["workers"], 1))
            except ReaderUnavailable as error:
                if not found:
                    raise CommandError(f"قارئ النصوص في ويندوز غير متاح ({error})") from error
                self.stdout.write(f"توقف القارئ في منتصف الفحص ({error})")
                break
            except DatabaseError:
                # A sync held the database too long: these photos stay unchecked for the next run.
                skipped += len(images)
                continue
            found.update(image.clean_status for image in checked)
        left = PropertyImage.objects.filter(clean_status=PropertyImage.UNCHECKED).count()
        self.stdout.write(result_line(
            "فحص الصور", f"فُحص {sum(found.values())}", f"أزيلت بيانات المعلن من {found[PropertyImage.CLEANED]}",
            f"إعلانات أُخفيت {found[PropertyImage.ADVERT]}", f"تعذرت قراءته {found[PropertyImage.UNREADABLE]}",
            f"الباقي {left}", skipped and f"تأجل لانشغال قاعدة البيانات {skipped}",
        ))
