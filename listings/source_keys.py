"""The account keys the sources need, kept where employees can replace them.

A key is pasted on the sync page and stored in the database, so a new one takes effect at
the next run with no restart. It is write-only from then on: nothing here hands the value
to the API, a log line, an error message or a command's output. Only the code that calls
the source reads it, through get_key().

A new source that needs a key is added to SOURCES and nowhere else.
"""
import base64
import binascii
import json
from datetime import datetime, timezone as dt_timezone

from django.conf import settings
from django.utils import timezone

from .models import SourceKey

DEALAPP, HARAJ = "dealapp", "haraj"

# label: what the sync page calls the source. setting: where its key came from before the
# page had a field, still used until one is saved there. use: what the key is for. needed:
# whether anything reads the key; the page shows a source that needs none as a note, not a box.
SOURCES = {
    DEALAPP: {
        "label": "ديل أب", "setting": "DEALAPP_TOKEN", "needed": True,
        "use": "سحب الإعلانات والطلبات وأرقام العملاء من ديل أب",
    },
    HARAJ: {
        "label": "حراج", "setting": None, "needed": False,
        "use": "غير مستخدم: أرقام حراج تُسحب من نافذة «حراج المنصة» بعد تسجيل الدخول فيها، وسحب الإعلانات والطلبات يعمل بدونه",
    },
}
MAX_LENGTH = 4000


def _from_settings(source) -> str:
    setting = SOURCES[source]["setting"]
    return str(getattr(settings, setting, "") or "") if setting else ""


def get_key(source) -> str:
    """The key to send to the source: the one saved on the sync page, else the environment's."""
    saved = SourceKey.objects.filter(source=source).values_list("value", flat=True).first()
    return saved or _from_settings(source)


def clean_key(raw) -> str:
    """The pasted text as a key, or "" when it can't be one. People paste the whole header."""
    if not isinstance(raw, str):
        return ""
    value = raw.strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    return value if value and len(value) <= MAX_LENGTH and not any(char.isspace() for char in value) else ""


def save_key(source, value) -> None:
    SourceKey.objects.update_or_create(
        source=source, defaults={"value": value, "saved_at": timezone.now(), "refused_at": None},
    )


def delete_key(source) -> None:
    SourceKey.objects.filter(source=source).delete()


def mark_refused(source) -> None:
    """The source turned the key down: the sync page asks for a new one until one is saved."""
    SourceKey.objects.update_or_create(source=source, defaults={"refused_at": timezone.now()})


def expiry(value):
    """When a JWT key says it runs out, or None when the key isn't one or doesn't say."""
    parts = str(value or "").split(".")
    if len(parts) != 3:
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
        return datetime.fromtimestamp(int(payload["exp"]), tz=dt_timezone.utc)
    except (binascii.Error, ValueError, KeyError, TypeError, OverflowError, OSError):
        return None


def key_status(source, row=None) -> dict:
    """What the sync page may know about a key: whether there is one, never what it is."""
    saved = bool(row and row.value)
    value = (row.value if saved else "") or _from_settings(source)
    expires_at = expiry(value)
    return {
        "source": source,
        "label": SOURCES[source]["label"],
        "use": SOURCES[source]["use"],
        "needed": SOURCES[source]["needed"],
        # "page": saved on the sync page. "environment": still the one from the .env file.
        "origin": "page" if saved else ("environment" if value else None),
        "saved_at": row.saved_at if saved else None,
        "expires_at": expires_at,
        "expired": bool(expires_at and expires_at <= timezone.now()),
        "refused_at": row.refused_at if row else None,
    }


def all_statuses() -> list:
    rows = {row.source: row for row in SourceKey.objects.filter(source__in=SOURCES)}
    return [key_status(source, rows.get(source)) for source in SOURCES]
