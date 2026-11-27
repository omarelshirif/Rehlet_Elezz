"""Sends a WhatsApp message from the platform itself, through a WhatsApp Web window it keeps open.

The window is a browser of its own, linked once to the agency number by scanning the code in it.
One message goes out per press of a send button, never by itself. This is not an official
WhatsApp interface: it works the page the way a person would, so a change to WhatsApp Web can
break it, and the number carries the risk WhatsApp attaches to automated sending.
"""
import logging
import queue
import threading
import time
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout

from django.conf import settings

from .clipboard import copy_photos
from .whatsapp import send_link

PROFILE_FOLDER = settings.BASE_DIR / "whatsapp-profile"
# What each send did, step by step, with no number or message text in it.
LOG_FILE = settings.BASE_DIR / "whatsapp-send.log"
log = logging.getLogger("whatsapp_web")
if not log.handlers:
    _handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(_handler)
    log.setLevel(logging.INFO)
    log.propagate = False
# The button that sends the previewed files, whichever language WhatsApp Web is in.
PREVIEW_SEND = 'div[role="button"][aria-label^="Send"], div[role="button"][aria-label^="إرسال"]'
COMPOSER = 'footer div[contenteditable="true"]'
# The newest message in the open chat; it changes when one more goes out.
LAST_SENT = "(() => { const all = document.querySelectorAll('#main [data-id]');"             " return all.length ? all[all.length - 1].dataset.id : ''; })()"
STATUS_ICONS = "[...new Set([...document.querySelectorAll('#main [data-icon]')].map(e => e.dataset.icon))].join(' ')"
STILL_SENDING = '#main [data-icon*="time"], #main [data-icon*="pending"]'
# Pasted files open a preview with a caption box of its own, outside the chat's footer.
PREVIEW_OPEN = "[...document.querySelectorAll('div[contenteditable=\"true\"]')]"                ".some(box => !box.closest('footer') && box.offsetParent !== null)"
# Keeps the page working while its window is minimized or behind another one.
BROWSER_ARGS = [
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
]
OPEN_CHAT_SECONDS = 60
LOGIN_SCREEN_SECONDS = 8
DIALOG_SECONDS = 15
SEND_ATTEMPTS = 20
PREVIEW_SECONDS = 40
UPLOAD_SECONDS = 120
# A press of the button waits this long for the whole send: less than the five minutes the website waits for an answer.
JOB_SECONDS = 270


class SendFailed(Exception):
    """The message did not go out; the text says why, for the employee."""


class NotLinked(SendFailed):
    """The window is showing the code to scan."""


def _open_chat(page, phone, message):
    """Opens the customer's chat with the message typed in, and says so only once it's ready."""
    page.goto(send_link(phone, message), wait_until="domcontentloaded", timeout=OPEN_CHAT_SECONDS * 1000)
    started = time.monotonic()
    login_since = dialog_since = None
    while time.monotonic() - started < OPEN_CHAT_SECONDS:
        if page.locator(COMPOSER).first.is_visible():
            return
        now = time.monotonic()
        login_since = (login_since or now) if page.locator("canvas").first.is_visible() else None
        dialog_since = (dialog_since or now) if page.locator('div[role="dialog"]').first.is_visible() else None
        if login_since and now - login_since > LOGIN_SCREEN_SECONDS:
            raise NotLinked("واتساب المنصة غير مربوط. امسح الكود الظاهر في نافذة واتساب المنصة من جوالك ثم أعد الإرسال.")
        if dialog_since and now - dialog_since > DIALOG_SECONDS:
            raise SendFailed("واتساب لم يفتح محادثة لهذا الرقم. تأكد أن الرقم صحيح وعليه واتساب.")
        page.wait_for_timeout(500)
    raise SendFailed("واتساب ويب لم يفتح المحادثة في الوقت المتوقع.")


def _press_send(page, what):
    """Presses Enter until one more message of ours shows in the chat. Enter on an empty box
    sends nothing, so pressing again while photos are still loading into their preview is safe."""
    before = page.evaluate(LAST_SENT)
    for _ in range(SEND_ATTEMPTS):
        page.keyboard.press("Enter")
        page.wait_for_timeout(1500)
        if page.evaluate(LAST_SENT) != before:
            return
    raise SendFailed(f"لم تتأكد المنصة أن {what} خرجت. راجع المحادثة في نافذة واتساب المنصة قبل إعادة الإرسال.")


def _send_pasted_files(page):
    """Pastes the files on the clipboard into the open chat and sends them. They have gone once
    their preview has closed."""
    page.locator(COMPOSER).first.click()
    page.keyboard.press("Control+V")
    # Asked again and again: WhatsApp's page refuses the browser's own way of waiting for a condition.
    deadline = time.monotonic() + PREVIEW_SECONDS
    while not page.evaluate(PREVIEW_OPEN):
        if time.monotonic() > deadline:
            raise SendFailed("الرسالة خرجت لكن الصور لم تُلصق في المحادثة. أرسل الصور من الرابط اليدوي.")
        page.wait_for_timeout(500)
    log.info("preview opened")
    # Nothing happens until the files have loaded into the preview, so it is tried again.
    for attempt in range(SEND_ATTEMPTS):
        page.wait_for_timeout(2000)
        if not page.evaluate(PREVIEW_OPEN):
            log.info("preview closed after %s tries", attempt)
            return
        button = page.locator(PREVIEW_SEND).last
        if button.count():
            button.click()
        else:
            page.keyboard.press("Enter")
        log.info("try %s: %s", attempt + 1, "clicked send" if button.count() else "pressed Enter")
    raise SendFailed("الرسالة خرجت لكن الصور بقيت في المعاينة. اضغط إرسال عليها في نافذة واتساب المنصة.")


def _send(page, phone, message, images, videos):
    log.info("send started: %s photos, %s videos", len(images), len(videos))
    _open_chat(page, phone, message)
    page.locator(COMPOSER).first.click()
    _press_send(page, "الرسالة")
    log.info("text sent")
    sent_files = 0
    if images or videos:
        # The same way an employee does it: the files go on the clipboard and are pasted in the chat.
        sent_files = copy_photos(images, videos)
        log.info("files on clipboard: %s", sent_files)
        if sent_files:
            _send_pasted_files(page)
            log.info("icons after files: %s", page.evaluate(STATUS_ICONS))
            # The next send reloads the page, so each file gets a moment to upload first.
            page.wait_for_timeout(min(sent_files, 30) * 1000)
    # The window stays on this chat, so a slow upload carries on after this gives up waiting.
    deadline = time.monotonic() + UPLOAD_SECONDS
    while page.locator(STILL_SENDING).count() and time.monotonic() < deadline:
        page.wait_for_timeout(1000)
    return sent_files


class _Window:
    """The one WhatsApp Web window, worked from a single thread since the browser allows no other."""

    def __init__(self):
        self.jobs = queue.Queue()
        self.thread = None
        self.lock = threading.Lock()

    def submit(self, *job):
        future = Future()
        with self.lock:
            if not (self.thread and self.thread.is_alive()):
                self.thread = threading.Thread(target=self._run, name="whatsapp-web", daemon=True)
                self.thread.start()
        self.jobs.put((future, job))
        return future

    def _run(self):
        from playwright.sync_api import Error, sync_playwright

        with sync_playwright() as playwright:
            context = page = None
            while True:
                future, job = self.jobs.get()
                try:
                    if page is None or page.is_closed():
                        if context:
                            try:
                                context.close()
                            except Error:
                                pass
                        context = self._open(playwright)
                        page = context.pages[0] if context.pages else context.new_page()
                    future.set_result(_send(page, *job))
                    log.info("send finished")
                except SendFailed as error:
                    log.info("send failed: %s", error)
                    future.set_exception(error)
                except Error as error:
                    log.info("browser error: %s", str(error)[:300])
                    future.set_exception(SendFailed(f"تعذر تشغيل واتساب المنصة: {str(error)[:150]}"))
                except Exception as error:  # the thread must outlive any one message
                    log.info("unexpected error: %s: %s", type(error).__name__, str(error)[:300])
                    future.set_exception(SendFailed(f"خطأ غير متوقع في واتساب المنصة: {str(error)[:150]}"))

    @staticmethod
    def _open(playwright):
        from playwright.sync_api import Error

        options = {"headless": False, "no_viewport": True, "args": BROWSER_ARGS}
        try:
            # Real Chrome plays the videos WhatsApp previews; the bundled browser is the fallback.
            return playwright.chromium.launch_persistent_context(str(PROFILE_FOLDER), channel="chrome", **options)
        except Error:
            return playwright.chromium.launch_persistent_context(str(PROFILE_FOLDER), **options)


_window = _Window()


def send_now(phone, message, images=(), videos=()):
    """Sends the message, then the photos and videos, and returns how many files went. Raises
    SendFailed with the reason when the message didn't go out."""
    future = _window.submit(phone, message, list(images), list(videos))
    try:
        return future.result(timeout=JOB_SECONDS)
    except FutureTimeout:
        raise SendFailed("الإرسال أخذ وقتًا أطول من المتوقع. راجع المحادثة في نافذة واتساب المنصة.") from None
