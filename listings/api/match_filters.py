"""Filters for the smart matches list. Several can be on at once: a request has to pass every
filter that's set, and any one of the values chosen within a filter."""
from collections import Counter
from datetime import date

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Exists, OuterRef, Q, Value
from django.db.models.functions import Coalesce, NullIf, TruncDate

from listings.customers import reachable_q
from listings.matcher import district_key, request_district_names, summary_fields, visible_match_q
from listings.models import Customer, Property, PropertyMatch

from .type_categories import by_category

IDENTITY_VALUES = {value for value, _ in Customer.IDENTITIES}
REQUEST_CATEGORY = Coalesce(NullIf('property_category', Value('')), 'property_type')


def districts_in(text):
    """The districts one field names, e.g. "الملقا - الياسمين": split the one way the matcher
    splits them, so a filter never reads a request's districts differently from its matches."""
    return request_district_names(text)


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


def our_request_ids():
    """The requests with a visible match to one of our own listings. Looked up from our listings,
    which are few, through the property index: asking each request about its own matches instead
    went through hundreds of thousands of them and took seconds."""
    ours = list(Property.objects.filter(is_agency_property=True).values_list('id', flat=True))
    if not ours:
        return []
    return list(
        PropertyMatch.objects.filter(visible_match_q(), property_id__in=ours)
        .order_by().values_list('request_id', flat=True).distinct()
    )


def matches_our_listing(ids=None):
    """Whether a request has a visible match with one of our own listings."""
    return Q(pk__in=our_request_ids() if ids is None else ids)


def filter_match_list(queryset, params, prefix="", our_ids=None):
    """Returns the queryset narrowed by whatever filters the address carries. `prefix` picks the
    stored numbers of one match list (see matcher.summary_fields): every listing, owners' or brokers'.
    `our_ids` saves looking up our_request_ids() again when the caller already has them."""
    _, best_field, count_field = summary_fields(prefix)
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

    if identities := [value for value in _choices(params, 'identity') if value in IDENTITY_VALUES]:
        queryset = queryset.filter(customer__identity__in=identities)

    if params.get('serious') == 'yes':
        queryset = queryset.filter(is_serious=True)
    # Still open at its source, or ended there: the staff's list of requests keeps both.
    if params.get('active') in ('yes', 'no'):
        queryset = queryset.filter(is_active=params.get('active') == 'yes')
    # Whether there is a number to send a match to.
    if params.get('phone') in ('yes', 'no'):
        reachable = reachable_q('customer__')
        queryset = queryset.filter(reachable if params.get('phone') == 'yes' else ~reachable)
    # Our own requests: taken by staff, sent from the site or from WhatsApp, not read off a source.
    if params.get('own') == 'yes':
        queryset = queryset.filter(is_agency_request=True)
    if params.get('ours') == 'yes':
        queryset = queryset.filter(matches_our_listing(our_ids))

    # Whether anything was sent to the customer for the request, from any of the three lists.
    sent = params.get('sent')
    if sent in ('yes', 'no'):
        anything_sent = Exists(PropertyMatch.objects.filter(request=OuterRef('pk'), is_sent_to_customer=True))
        queryset = queryset.filter(anything_sent if sent == 'yes' else ~anything_sent)

    for name, field, lookup in (
        ('score_min', best_field, 'gte'),
        ('score_max', best_field, 'lte'),
        ('count_min', count_field, 'gte'),
        ('count_max', count_field, 'lte'),
    ):
        number = _number(params, name)
        if number is not None:
            queryset = queryset.filter(**{f'{field}__{lookup}': number})
    return queryset


def is_filtered(params):
    return any(params.get(name) for name in (
        'type', 'category', 'city', 'district', 'date_from', 'date_to', 'sent', 'serious', 'identity', 'ours', 'own',
        'score_min', 'score_max', 'count_min', 'count_max',
    ))


def _counted(rows):
    return [{'value': value, 'count': count} for value, count in rows if value]


def match_filter_options(queryset, cache_key='match-filter-options'):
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
            'identities': grouped(Coalesce('customer__identity', Value(''))),
            'own_requests': queryset.order_by().filter(is_agency_request=True).count(),
        }

    if not settings.COUNT_CACHE_SECONDS or cache_key is None:
        return build()
    return cache.get_or_set(cache_key, build, settings.COUNT_CACHE_SECONDS)


REQUEST_FORM_OPTIONS_SECONDS = 600
# Sources sometimes put a street address or a misspelling where the district goes; a real
# district has more than a couple of listings.
MIN_LISTINGS_PER_DISTRICT = 3


def request_form_options():
    """What the request forms offer to choose from: the types, cities and districts our own
    listings have, since those are what a request gets matched against."""
    from listings.models import DistrictQuarterPrice, SyncCity
    from listings.sync_city import REGIONS

    def build():
        active = Property.objects.filter(is_active=True)
        types = Counter(active.exclude(property_type='').values_list('property_type', flat=True))
        districts = {}
        for city, text in active.exclude(city='').values_list('city', 'district'):
            districts.setdefault(city, Counter()).update(set(districts_in(text)))
        # A request is often for a district nothing is listed in yet: every district the
        # Authority's indicators name is offered too, whatever is listed there today.
        official = DistrictQuarterPrice.objects.order_by().values_list('city', 'district').distinct()
        for city, name in official:
            districts.setdefault(city, Counter())[name] += MIN_LISTINGS_PER_DISTRICT

        def one_spelling_each(names):
            # "أحد" and "احد" are one district to the matcher, so the menu lists it once,
            # under the spelling most listings use.
            groups = {}
            for name, listings in names.items():
                groups.setdefault(district_key(name), Counter())[name] = listings
            return sorted(
                spellings.most_common(1)[0][0] for key, spellings in groups.items()
                if key and sum(spellings.values()) >= MIN_LISTINGS_PER_DISTRICT
            )

        cities = sorted({*districts, *SyncCity.objects.filter(is_selected=True).values_list('name', flat=True)})
        return {
            'property_types': [name for name, _ in types.most_common() if name],
            # The same types under the ten broad kinds, for a menu shorter than seventy lines.
            'type_categories': [
                {'value': label, 'types': [name for name, _ in group.most_common() if name]}
                for label, group in by_category(types)
            ],
            'cities': [{'name': city, 'region': REGIONS.get(city, '')} for city in cities],
            'regions': sorted(set(REGIONS.values())),
            'districts': {city: one_spelling_each(names) for city, names in districts.items()},
        }

    return cache.get_or_set('request-form-options', build, REQUEST_FORM_OPTIONS_SECONDS)
