"""Finds the listings that are one advert posted on several sources (see listings/duplicates.py)."""
from django.core.management.base import BaseCommand

from listings.duplicates import mark_duplicates
from listings.models import Property


class Command(BaseCommand):
    help = "يعلّم الإعلانات المكررة بين المصادر (نفس رقم الترخيص) فيظهر العقار مرة واحدة"

    def handle(self, *args, **options):
        marked, released = mark_duplicates()
        total = Property.objects.filter(duplicate_of__isnull=False, is_active=True).count()
        self.stdout.write(f"إعلانات مكررة مخفية: {total} | جديد: {marked} | رجع للظهور: {released}")
