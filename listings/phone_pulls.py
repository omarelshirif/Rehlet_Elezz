"""How much of each source's daily number limit is used, for the sync page, and what counts
against DealApp's.

DealApp records every ask for a number as this account contacting the request, whether or not
a number comes back. The day's limit therefore counts asks. Two fields carry that between them:
the customer's `phone_pulled_at` is when DealApp was last asked about them (which is what
`phones.pulled_today()` counts), and the request's `phone_asked_at` keeps the hourly pass from
asking about it again.
"""
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .customers import reachable_q, unreachable_q
from .haraj import EXTERNAL_ID_PREFIX
from .models import Customer, HarajContactPress, PropertyRequest
from .phones import is_under_review, pulled_today

NO_NUMBER = unreachable_q("customer__")
# Answers that say DealApp did not take the contact at all: nothing was recorded on the account.
NOT_TAKEN = (401, 403, 429)


def counts_as_ask(response) -> bool:
    """Whether DealApp took a contact call that brought no number: it answered, and not with a
    server error, a rate limit, a refused key or its review notice. Those are tried again;
    an ask that was taken is one of the day's and is not repeated."""
    return (
        response is not None and response.status_code < 500
        and response.status_code not in NOT_TAKEN and not is_under_review(response)
    )


def record_ask(external_id):
    """An ask DealApp took for this request without a number we could keep (none came, or it is
    another customer's): it counts against the day's limit, and the request is not asked about again."""
    now = timezone.now()
    PropertyRequest.objects.filter(external_id=external_id).update(phone_asked_at=now)
    Customer.objects.filter(requests__external_id=external_id).filter(
        Q(phone__isnull=True) | Q(phone="")
    ).update(phone_pulled_at=now)


def _open_requests():
    return PropertyRequest.objects.filter(is_active=True, hidden_by_staff=False)


def phone_pull_statuses():
    """One row per source that hands numbers out on asking. `used` is what counts against the
    limit in the last 24 hours, `found` how many of those gave a number, `waiting` the customers
    with an open request and no number who haven't been asked about yet."""
    day_ago = timezone.now() - timedelta(hours=24)
    dealapp_asked = pulled_today()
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
            # Every ask DealApp took is used up, and only some of them gave a number.
            "used": dealapp_asked.count(),
            "found": dealapp_asked.filter(reachable_q()).count(),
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
