"""Filters for the smart matches list. Several can be on at once: a request has to pass every
filter that's set, and any one of the values chosen within a filter."""
import re
from collections import Counter
from datetime import date

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Value
from django.db.models.functions import Coalesce, NullIf, TruncDate

# Requests ask for several districts in one field, e.g. "الملقا - الياسمين".
DISTRICT_SEPARATOR = re.compile(r"\s+-\s+|[،,]")
REQUEST_CATEGORY = Coalesce(NullIf('property_category', Value('')), 'property_type')


def districts_in(text):
    return [name.strip() for name in DISTRICT_SEPARATOR.split(text or '') if name.strip()]


def _choices(params, name):
    """A comma-separated list of chosen values; values never contain commas (see districts_in)."""
    return [value.strip() for value in (params.get(name) or '').split(',') if value.strip()]


def _number(params, name):
    try:
        return int(params.get(name, ''))
    except ValueError:
        return None


def _day(params, name):
    try:
        return date.fromisoformat(params.get(name, ''))
    except ValueError:
        return None


def filter_match_list(queryset, params):
    """Returns the queryset narrowed by whatever filters the address carries."""
    if types := _choices(params, 'type'):
        queryset = queryset.filter(request_type__in=types)
    if categories := _choices(params, 'category'):
        queryset = queryset.annotate(category_shown=REQUEST_CATEGORY).filter(category_shown__in=categories)
    if cities := _choices(params, 'city'):
        queryset = queryset.filter(city__in=cities)
    if wanted := set(_choices(params, 'district')):
        # Compared name by name, so "الروضة" doesn't also pick up a request for "الروضة الشمالية".
        ids = [pk for pk, text in queryset.values_list('id', 'district') if wanted.intersection(districts_in(text))]
        queryset = queryset.filter(id__in=ids)

    date_from, date_to = _day(params, 'date_from'), _day(params, 'date_to')
    if date_from or date_to:
        # The date the list shows: the customer's own, or the day it was added when the source had none.
        queryset = queryset.annotate(request_day=TruncDate(Coalesce('requested_at', 'created_at')))
        if date_from:
            queryset = queryset.filter(request_day__gte=date_from)
        if date_to:
            queryset = queryset.filter(request_day__lte=date_to)

    for name, field, lookup in (
        ('score_min', 'best_match_score', 'gte'),
        ('score_max', 'best_match_score', 'lte'),
        ('count_min', 'visible_matches', 'gte'),
        ('count_max', 'visible_matches', 'lte'),
    ):
        number = _number(params, name)
        if number is not None:
            queryset = queryset.filter(**{f'{field}__{lookup}': number})
    return queryset


def is_filtered(params):
    return any(params.get(name) for name in (
        'type', 'category', 'city', 'district', 'date_from', 'date_to',
        'score_min', 'score_max', 'count_min', 'count_max',
    ))


def _counted(rows):
    return [{'value': value, 'count': count} for value, count in rows if value]


def match_filter_options(queryset):
    """What each filter can be set to, with how many requests in the list have it."""
    def build():
        def grouped(expression):
            rows = queryset.order_by().annotate(choice=expression).values_list('choice').annotate(n=Count('id'))
            return _counted(sorted(rows, key=lambda row: -row[1]))

        districts = Counter()
        for text in queryset.values_list('district', flat=True):
            districts.update(set(districts_in(text)))
        return {
            'types': grouped(Coalesce('request_type', Value(''))),
            'categories': grouped(REQUEST_CATEGORY),
            'cities': grouped(Coalesce('city', Value(''))),
            'districts': _counted(sorted(districts.items(), key=lambda row: row[0])),
        }

    if not settings.COUNT_CACHE_SECONDS:
        return build()
    return cache.get_or_set('match-filter-options', build, settings.COUNT_CACHE_SECONDS)
