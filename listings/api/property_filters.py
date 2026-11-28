"""Filters for lists of listings, the same way the smart matches list filters requests: several
can be on at once, and any one of the values chosen within a filter is enough."""
from collections import Counter

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count
from django.db.models.functions import Coalesce, TruncDate

from listings.districts import every_spelling_of
from listings.matcher import district_key

from .match_filters import _choices, _counted, _day, _number

PROPERTY_FILTERS = (
    'purpose', 'property_type', 'city', 'district', 'min_price', 'max_price', 'date_from', 'date_to',
)
# The filters that are a choice among the values the listings have, and the field each reads.
CHOICE_FILTERS = (('purpose', 'purposes'), ('property_type', 'types'), ('city', 'cities'), ('district', 'districts'))


def filter_property_list(queryset, params):
    """Returns the listings narrowed by whatever filters the address carries."""
    for field, _ in CHOICE_FILTERS:
        if chosen := _choices(params, field):
            if field == 'district':
                # The menu lists a district once; its listings may spell it two ways.
                chosen = every_spelling_of(chosen)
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
    """What each filter can be set to, with how many listings in the list have it. A district
    is listed once, under the spelling most of its listings use."""
    def build():
        def counted(field):
            return [
                row for row in queryset.order_by().values_list(field).annotate(n=Count('id'))
                if row[0] and str(row[0]).strip()
            ]

        def grouped(field):
            return _counted(sorted(counted(field), key=lambda row: -row[1]))

        def districts():
            spellings = {}
            for name, listings in counted('district'):
                spellings.setdefault(district_key(name), Counter())[name] = listings
            rows = [
                (names.most_common(1)[0][0], sum(names.values())) for key, names in spellings.items() if key
            ]
            return _counted(sorted(rows, key=lambda row: row[0]))

        return {name: districts() if field == 'district' else grouped(field) for field, name in CHOICE_FILTERS}

    if not settings.COUNT_CACHE_SECONDS or cache_key is None:
        return build()
    return cache.get_or_set(cache_key, build, settings.COUNT_CACHE_SECONDS)
