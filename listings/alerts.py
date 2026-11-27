"""Optional Telegram summary of new matches, off unless MATCH_ALERTS_TELEGRAM=True."""
import logging
from datetime import timedelta

import httpx
from django.conf import settings
from django.utils import timezone

from .matcher import visible_match_q
from .models import PropertyMatch

logger = logging.getLogger(__name__)

NEW_MATCH_WINDOW = timedelta(hours=24)
TOP_MATCHES_IN_DIGEST = 5


def new_matches(kind=None):
    """Good matches from the last day that nobody has followed up on yet, optionally only
    with one kind of listing (Property.listing_kind)."""
    matches = PropertyMatch.objects.filter(
        visible_match_q(),
        is_handled=False,
        created_at__gte=timezone.now() - NEW_MATCH_WINDOW,
    )
    return matches.filter(property__listing_kind=kind) if kind else matches


def _digest_text(matches, total):
    # Telegram is a third party, so this never carries customer names or phones.
    lines = [f"🔔 {total} توافق جديد في تركي الحربي", ""]
    for match in matches:
        prop = match.property
        lines.append(f"• {match.match_score}% | {prop.property_type} {prop.purpose} | {prop.district} | {prop.price_display} ريال")
    lines += ["", f"{settings.FRONTEND_URL}/employee/matches"]
    return "\n".join(lines)


def send_match_digest():
    """Send one summary of matches not yet reported. Returns how many it covered."""
    if not (settings.MATCH_ALERTS_TELEGRAM and settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID):
        return 0

    unreported = PropertyMatch.objects.filter(notified_at__isnull=True)
    # Turning alerts on shouldn't report everything found before that.
    now = timezone.now()
    unreported.filter(created_at__lt=now - NEW_MATCH_WINDOW).update(notified_at=now)

    pending = unreported.filter(visible_match_q(), is_handled=False)
    ids = list(pending.values_list("id", flat=True))
    if not ids:
        return 0

    top = pending.select_related("property").order_by("-match_score", "-id")[:TOP_MATCHES_IN_DIGEST]
    try:
        response = httpx.post(
            f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": settings.TELEGRAM_CHAT_ID, "text": _digest_text(top, len(ids))},
            timeout=15.0,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        # Log the type only: this exception's text includes the URL, and so the token.
        logger.warning("Telegram match digest failed: %s", type(exc).__name__)
        return 0

    for start in range(0, len(ids), 500):
        PropertyMatch.objects.filter(id__in=ids[start:start + 500]).update(notified_at=now)
    return len(ids)
