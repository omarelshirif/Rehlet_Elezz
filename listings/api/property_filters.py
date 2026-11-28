"""Filters for lists of listings, the same way the smart matches list filters requests: several
can be on at once, and any one of the values chosen within a filter is enough."""
from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Exists, OuterRef
from django.db.models.functions import Coalesce, TruncDate

from listings.models import PropertyVideo

from .match_filters import _choices, _counted, _day, _number

PROPERTY_FILTERS = (
    'purpose', 'property_type', 'city', 'district', 'min_price', 'max_price', 'date_from', 'date_to',
)
# The filters that are a choice among the values the listings have, and the field each reads.
CHOICE_FILTERS = (('purpose', 'purposes'), ('property_type', 'types'), ('city', 'cities'), ('district', 'districts'))


def has_video():
    """Whether a listing has a video. A condition for a filter, or a value to annotate."""
    return Exists(PropertyVideo.objects.filter(property=OuterRef('pk')))


def filter_property_list(queryset, params):
    """Returns the listings narrowed by whatever filters the address carries."""
    for field, _ in CHOICE_FILTERS:
        if chosen := _choices(params, field):
            queryset = queryset.filter(**{f'{field}__in': chosen})

    # A listing with no price has no price_value, so a range leaves it out.
    for name, lookup in (('min_price', 'price_value__gte'), ('max_price', 'price_value__lte')):
        number = _number(params, name)
        if number is not None:
            queryset = queryset.filter(**{lookup: number})

    date_from, date_to = _day(params, 'date_from'), _day(params, 'date_to')
    if date_from or date_to:
        # The date the list shows: the source's own, or the day it was added when it had none.
        queryset = queryset.annotate(listed_day=TruncDate(Coalesce('listed_at', 'created_at')))
        if date_from:
            queryset = queryset.filter(listed_day__gte=date_from)
        if date_to:
            queryset = queryset.filter(listed_day__lte=date_to)
    return queryset


def property_filter_options(queryset, cache_key):
    """What each filter can be set to, with how many listings in the list have it."""
    def build():
        def grouped(field, by_name=False):
            rows = [
                row for row in queryset.order_by().values_list(field).annotate(n=Count('id'))
                if row[0] and str(row[0]).strip()
            ]
            return _counted(sorted(rows, key=(lambda row: row[0]) if by_name else (lambda row: -row[1])))

        return {name: grouped(field, by_name=field == 'district') for field, name in CHOICE_FILTERS}

    if not settings.COUNT_CACHE_SECONDS or cache_key is None:
        return build()
    return cache.get_or_set(cache_key, build, settings.COUNT_CACHE_SECONDS)
