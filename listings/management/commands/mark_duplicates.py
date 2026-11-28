"""Finds the listings that are one advert posted on several sources (see listings/duplicates.py)."""
from django.core.management.base import BaseCommand

from listings.duplicates import mark_duplicates
from listings.models import Property
from listings.sync_runner import result_line


class Command(BaseCommand):
    help = "يعلّم الإعلانات المكررة بين المصادر (نفس رقم الترخيص) فيظهر العقار مرة واحدة"

    def handle(self, *args, **options):
        marked, released = mark_duplicates()
        total = Property.objects.filter(duplicate_of__isnull=False, is_active=True).count()
        self.stdout.write(result_line(
            "الإعلانات المكررة بين المصادر", f"المخفي منها {total}", f"جديد {marked}", f"عاد إلى الظهور {released}",
        ))
