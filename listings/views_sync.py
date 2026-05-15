import io
import traceback
import json
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.admin.views.decorators import staff_member_required
from django.core.management import call_command

@staff_member_required
@require_POST
def sync_task_view(request, task_type):
    
    allowed = {'ads', 'requests'}
    if task_type not in allowed:
        return JsonResponse({'success': False, 'error': 'نوع مهمة غير معروف'}, status=400)

    # قمنا بإزالة محاولة استخراج التواريخ من الـ Body لأننا لم نعد بحاجة إليها
    command_map = {
        'ads':      'sync_ads',
        'requests': 'sync_requests',
    }
    command = command_map[task_type]

    out = io.StringIO()
    try:
        # التعديل الجوهري هنا: استدعاء الأمر بدون date_from أو date_to
        # احتفظنا بـ stdout و stderr لعرض النتائج (اللوج) في الداشبورد
        call_command(command, stdout=out, stderr=out)
        
        log = out.getvalue()
        return JsonResponse({'success': True, 'log': log})
    except Exception as e:
        log = out.getvalue()
        error_detail = traceback.format_exc()
        return JsonResponse({
            'success': False,
            'error'  : str(e),
            'log'    : log + '\n' + error_detail,
        }, status=500)