"""How much of each source's daily number limit is used, for the sync page."""
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .haraj import EXTERNAL_ID_PREFIX
from .models import HarajContactPress, PropertyRequest
from .phones import pulled_today

NO_NUMBER = Q(customer__phone__isnull=True) | Q(customer__phone="")


def _open_requests():
    return PropertyRequest.objects.filter(is_active=True, hidden_by_staff=False)


def phone_pull_statuses():
    """One row per source that hands numbers out on asking. `used` is what counts against the
    limit in the last 24 hours, `found` how many of those gave a number, `waiting` the customers
    with an open request and no number who haven't been asked about yet."""
    day_ago = timezone.now() - timedelta(hours=24)
    dealapp_found = pulled_today().count()
    haraj_presses = HarajContactPress.objects.filter(asked_at__gte=day_ago)
    haraj_waiting = (
        _open_requests().filter(NO_NUMBER, external_id__startswith=EXTERNAL_ID_PREFIX)
        .exclude(external_id__in=HarajContactPress.objects.values("external_id"))
    )
    return [
        {
            "source": "dealapp", "label": "ديل أب",
            "automatic": settings.DEALAPP_PULL_PHONES,
            "limit": settings.DEALAPP_PHONE_DAILY_LIMIT,
            # DealApp is asked only for customers who take calls or WhatsApp, so each ask gives a number.
            "used": dealapp_found, "found": dealapp_found,
            "waiting": (
                _open_requests().filter(NO_NUMBER, link__contains="dealapp.sa", phone_asked_at__isnull=True)
                .values("customer_id").distinct().count()
            ),
        },
        {
            "source": "haraj", "label": "حراج",
            "automatic": settings.HARAJ_PULL_PHONES,
            "limit": settings.HARAJ_PHONE_DAILY_LIMIT,
            "used": haraj_presses.count(), "found": haraj_presses.filter(found=True).count(),
            "waiting": haraj_waiting.values("customer_id").distinct().count(),
        },
    ]
