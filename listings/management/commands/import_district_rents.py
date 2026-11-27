"""Brings in the districts' rents read from the Authority's detailed rent indicator.

That service sits behind the owner's own login, so nothing pulls it: it is read through his
browser while he is signed in, saved as a file, and this command replaces the city's rents
with what the file holds.

The file is JSON:
    {"city": "الرياض", "period_from": "2025-11", "period_to": "2026-10",
     "districts": {"الملقا": [["شقة", 17000, 50900], ["فيلا", 483, 172700]]}}
each row a kind of home, its contracts over the year and their average rent for a year.
"""
import json
import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from listings import market_prices
from listings.models import DistrictRent, SyncCity
from listings.sync_city import same_city

MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


class Command(BaseCommand):
    help = "إدخال متوسط إيجارات الأحياء المقروءة من المؤشر التفصيلي (شبكة إيجار) من ملف"

    def add_arguments(self, parser):
        parser.add_argument("file", help="ملف JSON بالأرقام المقروءة")

    def handle(self, *args, **options):
        try:
            with open(options["file"], encoding="utf-8") as handle:
                read = json.load(handle)
        except (OSError, ValueError) as error:
            raise CommandError(f"تعذرت قراءة الملف: {error}") from error
        districts = read.get("districts") if isinstance(read, dict) else None
        months = (read.get("period_from"), read.get("period_to")) if isinstance(read, dict) else (None, None)
        if not isinstance(districts, dict) or not all(isinstance(month, str) and MONTH.match(month) for month in months):
            raise CommandError("الملف ليس بالشكل المتوقع: districts و period_from و period_to")
        # Under the chosen city's own spelling, the one listings carry.
        chosen = SyncCity.objects.filter(is_selected=True).values_list("name", flat=True)
        city = next((name for name in chosen if same_city(name, str(read.get("city") or ""))), None)
        if city is None:
            raise CommandError("مدينة الملف ليست من المدن المختارة")

        now, rows, skipped = timezone.now(), {}, 0
        for district, kinds in districts.items():
            name = str(district).strip()[:100]
            for kind in kinds if isinstance(kinds, list) else []:
                try:
                    unit_type, contracts, average = str(kind[0]).strip(), int(kind[1]), float(kind[2])
                except (IndexError, TypeError, ValueError):
                    skipped += 1
                    continue
                if not name or unit_type not in market_prices.RENT_KIND_LABELS or contracts <= 0 or average <= 0:
                    skipped += 1
                    continue
                rows[(name, unit_type)] = DistrictRent(
                    city=city, district=name, unit_type=unit_type, contracts=contracts, average_yearly=average,
                    period_from=months[0], period_to=months[1], fetched_at=now,
                )
        if not rows:
            raise CommandError("لا توجد أرقام صالحة في الملف، لم يتغير شيء")
        with transaction.atomic():
            DistrictRent.objects.filter(city=city).delete()
            DistrictRent.objects.bulk_create(rows.values())
        market_prices.forget()
        named = len({name for name, _ in rows})
        summary = f"{city}: أحياء: {named} | أرقام: {len(rows)}"
        if skipped:
            summary += f" | متروك: {skipped}"
        self.stdout.write(self.style.SUCCESS(f"🎉 أُدخلت إيجارات الأحياء من شبكة إيجار: {summary}"))
