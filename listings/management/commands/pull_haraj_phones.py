"""Reads the numbers of the customers behind Haraj requests, a few each hour."""
import random
import time

from django.conf import settings
from django.core.management.base import BaseCommand

from listings.haraj_phones import presses_left, pull_post_phone, save_number, waiting_posts, window_needs_sign_in

# Spread over the day rather than all at once, the way an employee would work through them.
MOST_PER_RUN = 5
FAILURES_BEFORE_STOP = 3


class Command(BaseCommand):
    help = "Reads the numbers behind open Haraj requests through the platform's signed-in Haraj window."

    # Between two presses, as long as a person takes to read a post and move to the next.
    WAIT_SECONDS = (20, 60)

    def handle(self, *args, **options):
        if not settings.HARAJ_PULL_PHONES:
            self.stdout.write("سحب أرقام حراج التلقائي متوقف من الإعدادات.")
            return
        budget = min(presses_left(), MOST_PER_RUN)
        if not budget:
            self.stdout.write(f"📵 وصلنا لحد أرقام حراج اليومي ({settings.HARAJ_PHONE_DAILY_LIMIT}).")
            return
        posts = waiting_posts(budget)
        if not posts:
            self.stdout.write("كل طلبات حراج المفتوحة لها رقم أو سبق طلب رقمها.")
            return
        pulled = missed = failures = 0
        stopped = ""
        for index, (kind, row) in enumerate(posts):
            if index:
                time.sleep(random.uniform(*self.WAIT_SECONDS))
            phone, problem = pull_post_phone(row.external_id)
            if phone and save_number(kind, row, phone):
                pulled, failures = pulled + 1, 0
                continue
            missed += 1
            if window_needs_sign_in(problem):
                stopped = "نافذة حراج غير مسجّلة الدخول: سجّل دخول حراج فيها"
                break
            failures += 1
            if failures >= FAILURES_BEFORE_STOP:
                stopped = f"توقف بعد {failures} محاولات فاشلة متتالية ({problem[:80]})"
                break
        summary = f"أرقام حراج: {pulled} (لم يرجع: {missed})"
        self.stdout.write(f"{summary} | {stopped}" if stopped else summary)
