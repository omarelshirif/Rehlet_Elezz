"""Puts several listing photos on this PC's clipboard as files, so one Ctrl+V in WhatsApp pastes
them all. A browser can only put a single image on the clipboard; the platform runs on the same
PC as the staff's browser, so the server can do it instead."""
import base64
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

from .image_cleaning import ready_to_share

MAX_PHOTOS = 30  # WhatsApp sends at most 30 photos and videos at once
FOLDER = os.path.join(tempfile.gettempdir(), "rehlet-copied-photos")
# The paths come in through the environment, not the command line, so no path is ever run as code.
SCRIPT = "Set-Clipboard -LiteralPath ($env:REHLET_PHOTOS -split [char]10)"


class ClipboardUnavailable(Exception):
    pass


def _fresh_folder():
    """Last time's copies are gone by now: whatever was pasted has been sent."""
    shutil.rmtree(FOLDER, ignore_errors=True)
    os.makedirs(FOLDER, exist_ok=True)
    return FOLDER


def copy_photos(images, videos=()):
    """Copies the photos, then the videos, in this order and returns how many made it. WhatsApp
    reads a pasted file by its name, and synced photos are often WebP saved under .jpg, so each
    photo is saved as a real JPEG first; videos go as they are. A photo goes without the
    advertiser's name and number on it, and one that is an advert doesn't go at all."""
    if sys.platform != "win32":
        raise ClipboardUnavailable("clipboard copy works on Windows only")
    folder = _fresh_folder()
    paths = []
    for number, image in enumerate(ready_to_share(images), start=1):
        try:
            with image.shown_file().open("rb") as handle, Image.open(handle) as picture:
                path = os.path.join(folder, f"photo-{number}.jpg")
                picture.convert("RGB").save(path, "JPEG", quality=90)
        except (OSError, ValueError):
            continue  # a missing or unreadable file is skipped, the rest still go
        paths.append(path)
    for number, video in enumerate(videos, start=1):
        suffix = os.path.splitext(video.video.name)[1].lower() or ".mp4"
        path = os.path.join(folder, f"video-{number}{suffix}")
        try:
            with video.video.open("rb") as source, open(path, "wb") as target:
                shutil.copyfileobj(source, target)
        except (OSError, ValueError):
            continue
        paths.append(path)
    if not paths:
        return 0
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command", SCRIPT],
        env={**os.environ, "REHLET_PHOTOS": "\n".join(paths)},
        capture_output=True, timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0:
        raise ClipboardUnavailable(result.stderr.decode(errors="replace")[:200])
    return len(paths)


# WhatsApp Web needs a few seconds to open the chat from a send link before it takes a paste.
PASTE_DELAY_SECONDS = 8
# Pastes only into WhatsApp Web in a browser, where the send link opened the customer's chat:
# never the WhatsApp app, which has some other chat open. Brought forward if it isn't in front,
# and if it still isn't, nothing is pasted anywhere. It never presses send.
PASTE_SCRIPT = r"""
Start-Sleep -Seconds ([int]$env:REHLET_PASTE_DELAY)
Add-Type -Namespace Rehlet -Name Window -MemberDefinition @'
[DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();
[DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(System.IntPtr window, System.Text.StringBuilder text, int length);
[DllImport("user32.dll")] public static extern int GetWindowThreadProcessId(System.IntPtr window, out int processId);
'@
$browsers = 'chrome', 'msedge', 'firefox', 'brave', 'opera', 'vivaldi'
function FrontIsWhatsappWeb {
    $window = [Rehlet.Window]::GetForegroundWindow()
    $text = New-Object System.Text.StringBuilder 512
    [void][Rehlet.Window]::GetWindowText($window, $text, 512)
    $owner = 0
    [void][Rehlet.Window]::GetWindowThreadProcessId($window, [ref]$owner)
    $process = Get-Process -Id $owner -ErrorAction SilentlyContinue
    ($text.ToString() -match 'WhatsApp') -and $process -and ($browsers -contains $process.ProcessName)
}
$shell = New-Object -ComObject WScript.Shell
if (-not (FrontIsWhatsappWeb)) {
    $web = Get-Process | Where-Object { ($browsers -contains $_.ProcessName) -and ($_.MainWindowTitle -match 'WhatsApp') } | Select-Object -First 1
    if ($web) { [void]$shell.AppActivate($web.Id); Start-Sleep -Milliseconds 600 }
}
if (FrontIsWhatsappWeb) { $shell.SendKeys('^v') }
"""


def encoded(script):
    """The script as PowerShell's -EncodedCommand takes it, so no quote in it is lost on the way."""
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def paste_into_whatsapp_later(delay=PASTE_DELAY_SECONDS):
    """Presses Ctrl+V in the WhatsApp window once the chat has had time to open. Runs on its own,
    so the click that asked for it doesn't wait."""
    if sys.platform != "win32":
        raise ClipboardUnavailable("pasting works on Windows only")
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-EncodedCommand", encoded(PASTE_SCRIPT)],
        env={**os.environ, "REHLET_PASTE_DELAY": str(int(delay))},
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
