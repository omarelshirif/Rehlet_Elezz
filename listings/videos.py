"""Which videos a listing can take: what WhatsApp and browsers play, at a size WhatsApp sends."""
from pathlib import Path

MAX_VIDEOS_PER_PROPERTY = 5
# WhatsApp sends a video of up to about 100 MB as a video, not as a document.
MAX_VIDEO_BYTES = 100 * 1024 * 1024
VIDEO_EXTENSIONS = (".mp4", ".mov", ".m4v", ".3gp", ".webm")


def looks_like_video(head: bytes) -> bool:
    """MP4, MOV, M4V and 3GP start with an 'ftyp' box; WebM with the Matroska signature."""
    return head[4:8] == b"ftyp" or head[:4] == b"\x1a\x45\xdf\xa3"


def video_problem(name: str, size: int, head: bytes) -> str | None:
    """Why this file can't be a listing's video, in Arabic, or None when it can."""
    if Path(name or "").suffix.lower() not in VIDEO_EXTENSIONS:
        return f'نوع الملف "{name}" غير مدعوم. استخدم فيديو MP4 أو MOV.'
    if size > MAX_VIDEO_BYTES:
        return f'حجم الفيديو "{name}" أكبر من {MAX_VIDEO_BYTES // (1024 * 1024)} ميجا.'
    if not looks_like_video(head):
        return f'الملف "{name}" ليس فيديو سليمًا.'
    return None
