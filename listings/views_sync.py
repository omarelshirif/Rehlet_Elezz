import io
import queue
import threading
import traceback
from django.http import StreamingHttpResponse, JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.admin.views.decorators import staff_member_required
from django.core.management import call_command

class QueueWriter:
    def __init__(self, q):
        self.q = q
    def write(self, data):
        if data:
            self.q.put(data)
    def flush(self):
        pass

@staff_member_required
@require_POST
def sync_task_view(request, task_type):
    allowed = {'ads', 'requests', 'aqar'}
    if task_type not in allowed:
        return JsonResponse({'success': False, 'error': 'نوع مهمة غير معروف'}, status=400)

    command_map = {
        'ads':      'sync_ads',
        'requests': 'sync_requests',
        'aqar':     'sync_ads_aqar',
    }
    command = command_map[task_type]

    q = queue.Queue()
    writer = QueueWriter(q)

    def run_command():
        try:
            # تشغيل الأمر وضخ السجلات مباشرة في الـ Queue
            call_command(command, stdout=writer, stderr=writer)
        except Exception as e:
            writer.write(f"❌ خطأ داخلي أثناء التشغيل: {str(e)}\n{traceback.format_exc()}")
        finally:
            writer.write("__DONE__")  # إشارة للمتصفح بانتهاء السحب

    # تشغيل السحب في الخلفية لمنع تجميد السيرفر والسماح بالبث الحي
    threading.Thread(target=run_command, daemon=True).start()

    def event_stream():
        while True:
            data = q.get()
            if data == "__DONE__":
                break
            yield data

    response = StreamingHttpResponse(event_stream(), content_type='text/plain; charset=utf-8')
    response['X-Accel-Buffering'] = 'no'  # لتعطيل التخزين المؤقت في سيرفرات Nginx وعرض البيانات فوراً
    return response

@staff_member_required
@require_POST
def sync_view(request, type):
    return sync_task_view(request, task_type=type)