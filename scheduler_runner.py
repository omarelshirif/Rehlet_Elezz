import schedule
import time
import subprocess
import sys

def run_command(task_name):
    print(f"⏰ الحالية: {time.strftime('%Y-%m-%d %H:%M:%S')} - جاري تشغيل {task_name}")
    # تشغيل أمر الدجانغو من خلال subprocess
    subprocess.run([sys.executable, "manage.py", "orchestrate_all", "--task", task_name])

# --- برمجة المواعيد (Schedule) ---

# 1. تحديث العروض والطلبات كل ساعتين
schedule.every(2).hours.do(run_command, task_name="ads")
schedule.every(2).hours.do(run_command, task_name="requests")

# 2. استخراج البيانات التفصيلية (التي تفتح المتصفح) مرة كل 6 ساعات لتجنب الحظر
schedule.every(6).hours.do(run_command, task_name="data")

# 3. تشغيل محرك المطابقة والإشعارات كل ساعة
schedule.every().hour.do(run_command, task_name="matcher")

# 4. دورة كاملة وشاملة في الساعة 3 فجراً يومياً
schedule.every().day.at("03:00").do(run_command, task_name="all")

print("⚙️ محرك المواعيد يعمل الآن... لا تغلق هذه النافذة.")
while True:
    schedule.run_pending()
    time.sleep(60) # فحص كل دقيقة