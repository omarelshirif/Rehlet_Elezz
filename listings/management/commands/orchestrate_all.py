from django.core.management import BaseCommand, call_command
import time

class Command(BaseCommand):
    help = 'التحكم المركزي لتشغيل كافة عمليات المزامنة والمطابقة'

    def add_arguments(self, parser):
        parser.add_argument('--task', type=str, help='تحديد مهمة معينة لتشغيلها (ads, requests, data, matcher, all)')

    def handle(self, *args, **options):
        task = options.get('task', 'all')

        if task in ['ads', 'all']:
            self.stdout.write(self.style.WARNING("🚀 بدؤ مزامنة العروض..."))
            call_command('sync_ads', limit=20) #

        if task in ['requests', 'all']:
            self.stdout.write(self.style.WARNING("🚀 بدء مزامنة الطلبات..."))
            call_command('sync_requests') #

        if task in ['data', 'all']:
            self.stdout.write(self.style.WARNING("🚀 بدء استخراج بيانات المسؤولين والصور..."))
            # ملاحظة: sync_responsible_data يستخدم Playwright ويحتاج asyncio داخلياً
            call_command('sync_responsible_data') #

        if task in ['matcher', 'all']:
            self.stdout.write(self.style.WARNING("🚀 تشغيل محرك المطابقة..."))
            call_command('run_matcher') #

        self.stdout.write(self.style.SUCCESS("✅ اكتملت الدورة التشغيلية بنجاح."))