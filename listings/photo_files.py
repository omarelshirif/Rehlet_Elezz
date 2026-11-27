"""Telling a downloaded photo from anything else. DealApp serves some photos (WebP ones) as
"application/octet-stream", so what the host calls the file isn't enough."""
from io import BytesIO

from PIL import Image

from listings.videos import looks_like_video


def is_photo(content_type, content):
    """Whether these bytes are a photo: the host says so, or it doesn't say and they open as one."""
    content_type = (content_type or "").lower()
    if content_type.startswith("image/"):
        return True
    if content_type.startswith(("video/", "text/", "application/json")) or looks_like_video(content[:16]):
        return False
    try:
        Image.open(BytesIO(content)).verify()
    except Exception:  # Pillow raises many kinds for bytes that aren't a picture
        return False
    return True
