"""Sends a WhatsApp message from the platform itself, through a WhatsApp Web window it keeps open.

The window is a browser of its own, linked once to the agency number by scanning the code in it.
One message goes out per press of a send button, never by itself. This is not an official
WhatsApp interface: it works the page the way a person would, so a change to WhatsApp Web can
break it, and the number carries the risk WhatsApp attaches to automated sending.
"""
import logging
import queue
import re
import threading
import time
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from logging.handlers import RotatingFileHandler

from django.conf import settings
from django.utils import timezone

from .clipboard import copy_photos
from .whatsapp import send_link

PROFILE_FOLDER = settings.BASE_DIR / "whatsapp-profile"
# What each send did, step by step. Never the message's text, and of the customer's number
# only its last three digits: enough to tell two sends apart, not enough to be the number.
LOG_FILE = settings.BASE_DIR / "whatsapp-send.log"
log = logging.getLogger("whatsapp_web")
# Not while the tests run: their made-up sends don't belong in the file.
if not log.handlers and not settings.TESTING:
    # A megabyte is months of sends; the file before it is kept beside it as ".1".
    _handler = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(_handler)
    log.setLevel(logging.INFO)
    log.propagate = False

_ADDRESS = re.compile(r"\S*(?:https?://|web\.whatsapp\.com|phone=|text=)\S*", re.IGNORECASE)
_DIGIT_RUN = re.compile(r"\d{7,}")


def masked(phone) -> str:
    """The number as the log may hold it: "…567"."""
    digits = re.sub(r"\D", "", str(phone or ""))
    return f"…{digits[-3:]}" if digits else "…"


def safe_error(error) -> str:
    """An error as the log and the employee may see it: its kind and its first line, with any
    address taken out. The browser's own errors quote the address it was opening, and that
    address holds the customer's number and the whole message."""
    first_line = (str(error).strip().splitlines() or [""])[0]
    text = _ADDRESS.sub("[address]", first_line)
    text = _DIGIT_RUN.sub(lambda found: masked(found.group()), text)
    return f"{type(error).__name__}: {text[:120]}".rstrip(": ")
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


class TextOnlySent(SendFailed):
    """The message's text reached the customer and its photos or videos did not. Whoever
    called must record the listing as sent: pressing send again would send the text twice.
    The files alone can be sent afterwards with send_now(phone, "", images, videos)."""

    text_sent = True


class StillSending(SendFailed):
    """The wait ran out while the window was still working on the send, so nobody knows yet
    whether it went. The result reaches the `on_late_result` given to send_now when it ends."""


NOT_LINKED = "واتساب المنصة غير مربوط. امسح الكود الظاهر في نافذة واتساب المنصة من جوالك ثم أعد الإرسال."
LINKED, NEEDS_SCAN, UNKNOWN = "linked", "needs_scan", "unknown"
# What the last send learned about the window, for whoever wants to show it before a send.
_link = {"state": UNKNOWN, "checked_at": None}


def _note_link(state):
    _link.update(state=state, checked_at=timezone.now())


def link_status() -> dict:
    """{"state": "linked" | "needs_scan" | "unknown", "checked_at": when that was seen}: whether
    the window was linked to the agency number the last time it was used. It asks the window
    nothing, so it is "unknown" until the first send after the platform starts."""
    return dict(_link)


def _showing_code(page) -> bool:
    """Whether the window is already sitting on the code to scan. Looked at before a chat is
    opened: an unlinked window must not be handed an address that holds a customer's number."""
    try:
        on_whatsapp = "web.whatsapp.com" in page.url
        return on_whatsapp and page.locator("canvas").first.is_visible() and not page.locator(COMPOSER).first.is_visible()
    except Exception:
        return False  # Can't tell: opening the chat finds out the long way.


def _open_chat(page, phone, message):
    """Opens the customer's chat with the message typed in, and says so only once it's ready."""
    if _showing_code(page):
        raise NotLinked(NOT_LINKED)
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
            raise NotLinked(NOT_LINKED)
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


def _send_files(page, images, videos):
    """Sends the photos and videos into the open chat and returns how many went."""
    if not (images or videos):
        return 0
    # The same way an employee does it: the files go on the clipboard and are pasted in the chat.
    sent_files = copy_photos(images, videos)
    log.info("files on clipboard: %s", sent_files)
    if sent_files:
        _send_pasted_files(page)
        log.info("icons after files: %s", page.evaluate(STATUS_ICONS))
        # The next send reloads the page, so each file gets a moment to upload first.
        page.wait_for_timeout(min(sent_files, 30) * 1000)
    return sent_files


def _send(page, phone, message, images, videos):
    """With a message: its text, then the files. With none: the files alone, for a send whose
    text already went out."""
    log.info(
        "send started to %s: %s photos, %s videos%s",
        masked(phone), len(images), len(videos), "" if message else ", no text",
    )
    _open_chat(page, phone, message)
    _note_link(LINKED)
    page.locator(COMPOSER).first.click()
    if message:
        _press_send(page, "الرسالة")
        log.info("text sent")
    try:
        sent_files = _send_files(page, images, videos)
    except Exception as error:
        if not message:
            raise
        # The text is with the customer whatever happened next: said apart from a send that
        # never went, so the next press doesn't send the text again.
        log.info("text sent, files failed: %s", safe_error(error))
        files_failed = "الرسالة خرجت لكن الصور لم تُرسل. أرسل الصور وحدها."
        raise TextOnlySent(str(error) if isinstance(error, SendFailed) else files_failed) from None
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
                # A press whose wait ran out before its turn came was called off: it must
                # not go out later with nobody told.
                if not future.set_running_or_notify_cancel():
                    log.info("send called off before it started")
                    continue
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
                    if isinstance(error, NotLinked):
                        _note_link(NEEDS_SCAN)
                    # Our own messages: they name no number and quote no text.
                    log.info("send failed (%s): %s", type(error).__name__, error)
                    future.set_exception(error)
                except Error as error:
                    log.info("browser error: %s", safe_error(error))
                    future.set_exception(SendFailed(f"تعذر تشغيل واتساب المنصة ({safe_error(error)})"))
                except Exception as error:  # the thread must outlive any one message
                    log.info("unexpected error: %s", safe_error(error))
                    future.set_exception(SendFailed(f"خطأ غير متوقع في واتساب المنصة ({safe_error(error)})"))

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


def send_now(phone, message, images=(), videos=(), on_late_result=None):
    """Sends the message, then the photos and videos, and returns how many files went. An
    empty message sends the files alone, for a send whose text already went out.

    What it raises tells the caller what reached the customer:
    - TextOnlySent: the text did and the files didn't. Record the listing as sent.
    - NotLinked: nothing did; the window needs its code scanned.
    - StillSending: the wait ran out with the send under way. `on_late_result(files, error)`
      is then called from the window's thread when it ends: `files` is how many went when it
      succeeded, `error` the SendFailed (TextOnlySent included) when it didn't.
    - any other SendFailed: nothing was confirmed sent."""
    future = _window.submit(phone, message, list(images), list(videos))
    try:
        return future.result(timeout=JOB_SECONDS)
    except FutureTimeout:
        # Still waiting its turn behind another send: called off, so it never goes out unrecorded.
        if future.cancel():
            raise SendFailed("واتساب المنصة مشغول بإرسال آخر، فلم تُرسل هذه الرسالة. أعد المحاولة بعد قليل.") from None
        if on_late_result is not None:
            future.add_done_callback(lambda done: _report_late(done, on_late_result))
        raise StillSending(
            "الإرسال أخذ وقتًا أطول من المتوقع. راجع المحادثة في نافذة واتساب المنصة قبل إعادة الإرسال."
        ) from None


def _report_late(done, on_late_result):
    error = done.exception()
    try:
        on_late_result(None if error else done.result(), error)
    except Exception:  # The window's thread must outlive whatever the caller does with the result.
        log.info("late result could not be recorded")
