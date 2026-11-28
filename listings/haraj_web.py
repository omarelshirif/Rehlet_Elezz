"""Reads the number behind one Haraj post from a Haraj window the platform keeps open.

Haraj hands a post's number only to an account signed in in a browser that presses "تواصل";
the account's key replayed from outside that browser is turned away. So the platform has a
browser of its own, signed in to Haraj once by the user and otherwise kept out of sight, and
for each post asked about it opens the post there, presses the button and reads what Haraj answers. One post
per press, never by itself. It works the page the way a person would, so a change to Haraj's
site can break it, and each number is recorded on the signed-in account.
"""
import queue
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout

from django.conf import settings

from .clipboard import encoded

PROFILE_FOLDER = settings.BASE_DIR / "haraj-profile"
# Where the window sits while nobody needs to see it, and what keeps its page working there.
HIDDEN_WINDOW = [
    "--window-position=-3000,-3000",
    "--window-size=1366,900",
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
]
# A post's page: Haraj puts 11 before the post's id in its links.
POST_URL = "https://haraj.com.sa/11{}/"
CONTACT_BUTTON = "تواصل"
# What Haraj's answer to the button is named in its address.
CONTACT_ANSWER = "queryName=postContact"
SIGN_IN_WORDS = "تسجيل الدخول"
# The heading of the box Haraj opens over the page when a signed-out visitor presses the button.
SIGN_IN_BOX = "تسجيل الدخول أو إنشاء حساب"
# The words alone can be on a post's own page, so the box counts only once Haraj has had this
# long to answer and hasn't.
SIGN_IN_GRACE_SECONDS = 4
PAGE_SECONDS = 45
ANSWER_SECONDS = 15
# A press of the button waits this long for the whole job, the page's loading included.
JOB_SECONDS = 90


# Takes the window off the taskbar as well. It stays the same real Chrome, signed in as the
# user: only Windows stops showing it. Found by the profile folder its process was started with.
HIDE_WINDOW_SCRIPT = r"""
$ids = (Get-CimInstance Win32_Process -Filter "name='chrome.exe'" | Where-Object { $_.CommandLine -like '*haraj-profile*' }).ProcessId
Add-Type -Namespace Rehlet -Name Shown -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr window, int command);
'@
Get-Process -Id $ids -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } |
    ForEach-Object { [void][Rehlet.Shown]::ShowWindow($_.MainWindowHandle, 0) }
"""


def _hide_from_taskbar():
    if sys.platform != "win32":
        return
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded(HIDE_WINDOW_SCRIPT)],
            capture_output=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        pass  # Still past the edge of the screen; only its taskbar button stays.


class ContactFailed(Exception):
    """No number came back; the text says why, for the employee."""

    # Whether the contact button was pressed and Haraj answered, which Haraj records.
    pressed = False
    # Whether the post's page opened and had no contact button: the post is gone from Haraj.
    unavailable = False


class NotSignedIn(ContactFailed):
    """The window isn't signed in to Haraj."""


SIGN_IN_FIRST = "سجّل دخول حراج في نافذة كروم التي فُتحت الآن على هذا الجهاز، ثم اضغط الزر مرة أخرى."
POST_GONE = "المنشور غير متاح على حراج الآن (ربما حُذف)."


def _contact(page, post_id):
    answers = []

    def keep(response):
        if CONTACT_ANSWER in response.url:
            answers.append(response)

    page.on("response", keep)
    try:
        page.goto(POST_URL.format(post_id), wait_until="domcontentloaded", timeout=PAGE_SECONDS * 1000)
        button = page.get_by_role("button", name=CONTACT_BUTTON, exact=True).first
        try:
            button.wait_for(state="visible", timeout=PAGE_SECONDS * 1000)
        except Exception:
            gone = ContactFailed(POST_GONE)
            gone.unavailable = True
            raise gone from None
        # A person reads the post before reaching for the button.
        page.wait_for_timeout(random.randint(1500, 4000))
        button.click()
        pressed_at = time.monotonic()
        while not answers and time.monotonic() - pressed_at < ANSWER_SECONDS:
            # Signed out, the button opens the sign-in box and asks Haraj nothing.
            waited = time.monotonic() - pressed_at
            if waited >= SIGN_IN_GRACE_SECONDS and page.get_by_text(SIGN_IN_BOX, exact=True).first.is_visible():
                raise NotSignedIn(SIGN_IN_FIRST)
            page.wait_for_timeout(300)
        if not answers:
            raise ContactFailed("حراج لم يرد على طلب الرقم.")
        try:
            contact = (answers[0].json().get("data") or {}).get("postContact") or {}
        except Exception:
            raise ContactFailed("رد غير مفهوم من حراج.") from None
        mobile = str(contact.get("contactMobile") or "").strip()
        if mobile:
            return mobile
        said = str(contact.get("contactText") or "").strip()
        if SIGN_IN_WORDS in said:
            raise NotSignedIn(SIGN_IN_FIRST)
        # Haraj's own words, unless they hold a number.
        words = f"لم يُعِد حراج رقمًا: {said[:120]}" if said and not any(char.isdigit() for char in said) else ""
        refused = ContactFailed(words or "لم يُعِد حراج رقمًا لهذا المنشور.")
        refused.pressed = True
        raise refused
    finally:
        page.remove_listener("response", keep)


class _Window:
    """The one Haraj browser, worked from a single thread since the browser allows no other.

    It runs out of sight. It shows itself only when Haraj wants a sign-in, on the post that was
    asked about, and goes back out of sight after the first number it reads once signed in.
    """

    def __init__(self):
        self.jobs = queue.Queue()
        self.thread = None
        self.lock = threading.Lock()

    def submit(self, post_id):
        future = Future()
        with self.lock:
            if not (self.thread and self.thread.is_alive()):
                self.thread = threading.Thread(target=self._run, name="haraj-web", daemon=True)
                self.thread.start()
        self.jobs.put((future, post_id))
        return future

    def _run(self):
        from playwright.sync_api import Error, sync_playwright

        with sync_playwright() as playwright:
            context = page = None
            visible = False

            def close():
                nonlocal context, page
                if context:
                    try:
                        context.close()
                    except Error:
                        pass
                context = page = None

            while True:
                future, post_id = self.jobs.get()
                try:
                    if page is None or page.is_closed():
                        close()
                        context = self._open(playwright, visible)
                        page = context.pages[0] if context.pages else context.new_page()
                        if not visible:
                            _hide_from_taskbar()
                    number = _contact(page, post_id)
                    if visible:
                        # Signed in now: the next post is read out of sight again.
                        close()
                        visible = False
                    future.set_result(number)
                except NotSignedIn as error:
                    if not visible:
                        # Nobody can sign in to a browser they can't see: show it, on this post.
                        try:
                            close()
                            visible = True
                            context = self._open(playwright, visible)
                            page = context.pages[0] if context.pages else context.new_page()
                            page.goto(POST_URL.format(post_id), wait_until="domcontentloaded", timeout=PAGE_SECONDS * 1000)
                        except Error:
                            close()
                    future.set_exception(error)
                except ContactFailed as error:
                    future.set_exception(error)
                except Error as error:
                    close()
                    future.set_exception(ContactFailed(f"تعذر تشغيل نافذة حراج: {str(error)[:150]}"))
                except Exception as error:  # the thread must outlive any one post
                    future.set_exception(ContactFailed(f"خطأ غير متوقع في نافذة حراج: {type(error).__name__}"))

    @staticmethod
    def _open(playwright, visible):
        from playwright.sync_api import Error

        # Out of sight means past the edge of the screen, not headless: a headless browser tells
        # every site it is one, and this is the user's own signed-in account.
        options = {"headless": False, "no_viewport": True, "args": [] if visible else HIDDEN_WINDOW}
        try:
            return playwright.chromium.launch_persistent_context(str(PROFILE_FOLDER), channel="chrome", **options)
        except Error:
            return playwright.chromium.launch_persistent_context(str(PROFILE_FOLDER), **options)


_window = _Window()


def contact_number(post_id):
    """The number Haraj shows for this post. Raises ContactFailed with the reason otherwise."""
    try:
        return _window.submit(post_id).result(timeout=JOB_SECONDS)
    except FutureTimeout:
        raise ContactFailed("نافذة حراج أخذت وقتًا أطول من المتوقع. حاول مرة أخرى.") from None
