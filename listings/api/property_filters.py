"""Filters for lists of listings, the same way the smart matches list filters requests: several
can be on at once, and any one of the values chosen within a filter is enough."""
from collections import Counter

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.db.models.functions import Coalesce, TruncDate

from listings.districts import every_spelling_of
from listings.matcher import MONTHLY_RENT_CEILING, district_key, shown_to_visitors_q
from listings.models import Property

from .match_filters import _choices, _counted, _day, _number
from .type_categories import by_category, category_of

PROPERTY_FILTERS = (
    'purpose', 'property_type', 'category', 'city', 'district', 'min_price', 'max_price', 'date_from', 'date_to',
    'min_area', 'max_area', 'min_rooms', 'min_bathrooms', 'rent_period',
)
# The filters that are a choice among the values the listings have, and the field each reads.
CHOICE_FILTERS = (('purpose', 'purposes'), ('property_type', 'types'), ('city', 'cities'), ('district', 'districts'))
CHOICE_FIELDS = tuple(field for field, _ in CHOICE_FILTERS)
RANGE_FILTERS = (
    # A listing with no price has no price_value, so a range leaves it out; the same for the rest.
    ('min_price', 'price_value__gte'), ('max_price', 'price_value__lte'),
    ('min_area', 'area__gte'), ('max_area', 'area__lte'),
    ('min_rooms', 'rooms__gte'), ('min_bathrooms', 'bathrooms__gte'),
)

RENT_PURPOSES = ('للإيجار', 'للايجار', 'إيجار', 'ايجار')
# Rent by the day or the month is what the source says; "annual" can't be taken at its word
# (it is Aqar's default), so the amount decides, as the card's own "/ شهريًا" does
# (matcher.rent_period_of).
SAID_PERIODS = ('daily', 'monthly')
RENT_PERIODS = {
    'daily': Q(rent_period='daily'),
    'monthly': Q(rent_period='monthly') | (~Q(rent_period__in=SAID_PERIODS) & Q(price_value__lt=MONTHLY_RENT_CEILING)),
    'annual': ~Q(rent_period__in=SAID_PERIODS) & Q(price_value__gte=MONTHLY_RENT_CEILING),
}


def public_listings(source=None):
    """What the site shows visitors: listings still up, with photos or a video unless they're
    land, and each advert once however many sources it was pulled from."""
    queryset = Property.objects.filter(shown_to_visitors_q())
    if source == 'agency':
        return queryset.filter(is_agency_property=True)
    if source == 'customers':
        return queryset.filter(is_agency_property=False)
    return queryset


def _types_in(categories):
    """Every type listings carry that belongs to one of these broad kinds."""
    types = Property.objects.exclude(property_type__isnull=True).order_by().values_list('property_type', flat=True)
    return [value for value in types.distinct() if value and category_of(value) in categories]


def _chosen(params):
    """{field: the values chosen for it} for the choice filters that are on. A broad kind
    stands for its types, and a district for every way its listings spell it."""
    chosen = {field: set(values) for field in CHOICE_FIELDS if (values := _choices(params, field))}
    if 'district' in chosen:
        chosen['district'] = set(every_spelling_of(chosen['district']))
    if categories := set(_choices(params, 'category')):
        chosen['category'] = set(_types_in(categories))
    return chosen


def _filter_measures(queryset, params):
    """The filters that are a range or a period, not a choice among the listings' own values."""
    for name, lookup in RANGE_FILTERS:
        number = _number(params, name)
        if number is not None:
            queryset = queryset.filter(**{lookup: number})

    if period := RENT_PERIODS.get(params.get('rent_period') or ''):
        queryset = queryset.filter(period, purpose__in=RENT_PURPOSES, price_value__isnull=False)

    date_from, date_to = _day(params, 'date_from'), _day(params, 'date_to')
    if date_from or date_to:
        # The date the list shows: the source's own, or the day it was added when it had none.
        queryset = queryset.annotate(listed_day=TruncDate(Coalesce('listed_at', 'created_at')))
        if date_from:
            queryset = queryset.filter(listed_day__gte=date_from)
        if date_to:
            queryset = queryset.filter(listed_day__lte=date_to)
    return queryset


def filter_property_list(queryset, params):
    """Returns the listings narrowed by whatever filters the address carries."""
    for name, values in _chosen(params).items():
        queryset = queryset.filter(**{f"{'property_type' if name == 'category' else name}__in": values})
    return _filter_measures(queryset, params)


def _by_count(counter):
    return _counted(sorted(counter.items(), key=lambda row: (-row[1], row[0])))


def _district_options(counter):
    """A district is listed once, under the spelling most of its listings use."""
    spellings = {}
    for name, listings in counter.items():
        spellings.setdefault(district_key(name), Counter())[name] = listings
    rows = [(names.most_common(1)[0][0], sum(names.values())) for key, names in spellings.items() if key]
    return _counted(sorted(rows, key=lambda row: row[0]))


def _category_options(counter):
    """The types under the broad kind each belongs to."""
    return [
        {'value': label, 'count': sum(types.values()), 'types': _by_count(types)}
        for label, types in by_category(counter)
    ]


def property_filter_options(queryset, cache_key, params=None):
    """What each filter can be set to, with how many listings in the list have it. With
    `params`, the counts are of the listings the other filters leave: each filter's own
    choice is set aside for its own menu, so the rest of its choices stay on offer.

    One read for all of it: the listings by purpose, type, city and district, with the
    ranges applied in the database and the choices counted here."""
    def build():
        chosen = _chosen(params) if params else {}
        rows = list(
            (_filter_measures(queryset, params) if params else queryset)
            .order_by().values_list(*CHOICE_FIELDS).annotate(n=Count('id'))
        )

        def counted(field, *set_aside):
            """How many listings have each value of the field, among those every other choice keeps."""
            kept = [
                (CHOICE_FIELDS.index('property_type' if name == 'category' else name), values)
                for name, values in chosen.items() if name not in (field, *set_aside)
            ]
            place = CHOICE_FIELDS.index(field)
            counter = Counter()
            for *values, listings in rows:
                value = values[place]
                if not value or not str(value).strip():
                    continue
                if all(values[index] in wanted for index, wanted in kept):
                    counter[value] += listings
            return counter

        return {
            'purposes': _by_count(counted('purpose')),
            'types': _by_count(counted('property_type')),
            'cities': _by_count(counted('city')),
            'districts': _district_options(counted('district')),
            # A type is a choice inside its kind, so the kinds are counted with both set aside.
            'categories': _category_options(counted('property_type', 'category')),
        }

    if not settings.COUNT_CACHE_SECONDS or cache_key is None:
        return build()
    return cache.get_or_set(cache_key, build, settings.COUNT_CACHE_SECONDS)
