from django.core.management.base import BaseCommand
from listings.models import Property

class Command(BaseCommand):
    help = 'تشغيل محرك المطابقة على كافة العقارات الموجودة حالياً'

    def handle(self, *args, **options):
        # 1. جلب كافة العقارات المسجلة
        all_properties = Property.objects.all()
        total = all_properties.count()
        
        self.stdout.write(f"🔄 جاري فحص {total} عقار للبحث عن طلبات تناسبهم...")

        # 2. استيراد الدالة من ملف matcher.py
        from listings.matcher import find_matches_for_property

        count = 0
        for prop in all_properties:
            # تشغيل منطق البحث عن طلبات لهذا العقار
            find_matches_for_property(prop)
            count += 1
            
            if count % 50 == 0:
                self.stdout.write(f"✅ تم معالجة {count} من {total}...")

        self.stdout.write(self.style.SUCCESS(f"🎉 تم الانتهاء! اذهب لجدول Property Matches لرؤية النتائج."))