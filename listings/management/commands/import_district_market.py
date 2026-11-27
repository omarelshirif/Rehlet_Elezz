"""Brings in what was read about the districts from two of the Authority's services that sit
behind the owner's own login: the licensed adverts now up in each district (the supply
service) and each district's newest recorded sale deals (the deals service).

Nothing pulls these: they are read through his browser while he is signed in, saved as a
file, and this command brings the file in. The services answer only a few searches at a
sitting, so a city is read over several sittings: a district in the file replaces what was
kept for that district, and a district the file leaves out keeps what it had.

The file is JSON:
    {"city": "الرياض",
     "supply": {"الملقا": [5950, "شقة"]},
     "deals": {"الملقا": [["فيلا", 8000000, 20000, 400]]}}
`supply`: the adverts up and the kind of unit most advertised. `deals`: newest first, each a
kind of unit, the deal's value, its price for a square metre and its area.
"""
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from listings import market_prices
from listings.models import DistrictDeal, DistrictSupply, SyncCity
from listings.sync_city import same_city

# A district's deals kept: one page of the service's list.
DEALS_KEPT = 10


class Command(BaseCommand):
    help = "إدخال المعروض المرخّص وآخر الصفقات المسجّلة للأحياء من ملف مقروء من خدمات الهيئة"

    def add_arguments(self, parser):
        parser.add_argument("file", help="ملف JSON بالأرقام المقروءة")

    def handle(self, *args, **options):
        try:
            with open(options["file"], encoding="utf-8") as handle:
                read = json.load(handle)
        except (OSError, ValueError) as error:
            raise CommandError(f"تعذرت قراءة الملف: {error}") from error
        supply = read.get("supply") if isinstance(read, dict) else None
        deals = read.get("deals") if isinstance(read, dict) else None
        if not isinstance(supply, dict) and not isinstance(deals, dict):
            raise CommandError("الملف ليس بالشكل المتوقع: supply أو deals")
        # Under the chosen city's own spelling, the one listings carry.
        chosen = SyncCity.objects.filter(is_selected=True).values_list("name", flat=True)
        city = next((name for name in chosen if same_city(name, str(read.get("city") or ""))), None)
        if city is None:
            raise CommandError("مدينة الملف ليست من المدن المختارة")

        now, skipped = timezone.now(), 0
        supplies, kept_deals = [], []
        for district, figures in (supply or {}).items():
            name = str(district).strip()[:100]
            try:
                ads, top = int(figures[0]), str(figures[1] or "").strip()[:30]
            except (IndexError, TypeError, ValueError):
                skipped += 1
                continue
            if not name or ads < 0:
                skipped += 1
                continue
            supplies.append(DistrictSupply(city=city, district=name, active_ads=ads, top_unit_type=top, fetched_at=now))
        for district, rows in (deals or {}).items():
            name, position = str(district).strip()[:100], 0
            for row in rows if isinstance(rows, list) else []:
                try:
                    unit_type, value, per_metre, area = str(row[0]).strip()[:30], float(row[1]), float(row[2]), float(row[3])
                except (IndexError, TypeError, ValueError):
                    skipped += 1
                    continue
                if not name or not unit_type or value <= 0 or per_metre <= 0 or area <= 0 or position >= DEALS_KEPT:
                    skipped += 1
                    continue
                kept_deals.append(DistrictDeal(
                    city=city, district=name, unit_type=unit_type, value=value, per_metre=per_metre, area=area,
                    position=position, fetched_at=now,
                ))
                position += 1
        if not supplies and not kept_deals:
            raise CommandError("لا توجد أرقام صالحة في الملف، لم يتغير شيء")
        with transaction.atomic():
            if supplies:
                DistrictSupply.objects.filter(city=city, district__in={row.district for row in supplies}).delete()
                DistrictSupply.objects.bulk_create(supplies)
            if kept_deals:
                DistrictDeal.objects.filter(city=city, district__in={row.district for row in kept_deals}).delete()
                DistrictDeal.objects.bulk_create(kept_deals)
        market_prices.forget()
        summary = (
            f"{city}: معروض أحياء: {len(supplies)} | صفقات: {len(kept_deals)}"
            f" | المحفوظ الآن: معروض {DistrictSupply.objects.filter(city=city).count()} حي،"
            f" صفقات {DistrictDeal.objects.filter(city=city).values('district').distinct().count()} حي"
        )
        if skipped:
            summary += f" | متروك: {skipped}"
        self.stdout.write(self.style.SUCCESS(f"🎉 أُدخل معروض الأحياء وآخر صفقاتها: {summary}"))
