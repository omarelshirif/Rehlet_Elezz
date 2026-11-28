"""Filters for the list of customers, the same way the smart matches list filters requests."""
from django.db.models import Case, CharField, Count, F, Q, Value, When
from django.db.models.functions import TruncDate

from listings.customers import TYPE_OF_IDENTITY, reachable_q
from listings.models import Customer

from .match_filters import _choices, _counted, _day, _number

CUSTOMER_FILTERS = (
    'identity', 'source', 'customer_type', 'phone', 'count_min', 'count_max', 'date_from', 'date_to',
)
HARAJ, DEALAPP, DIRECT = 'haraj', 'dealapp', 'direct'
# Where the customer came from, read off the id their source gave them.
SOURCE = Case(
    When(Q(external_id__isnull=True) | Q(external_id=''), then=Value(DIRECT)),
    When(external_id__startswith='haraj', then=Value(HARAJ)),
    default=Value(DEALAPP),
    output_field=CharField(),
)
HAS_PHONE = reachable_q()
# The kind the pages show (customers.shown_type), for filtering and counting by it.
SHOWN_TYPE = Case(
    *(When(identity=identity, then=Value(kind)) for identity, kind in TYPE_OF_IDENTITY.items()),
    default=F('customer_type'),
    output_field=CharField(),
)


def filter_customer_list(queryset, params):
    """Returns the customers narrowed by whatever filters the address carries. The queryset
    must already carry `requests_count`."""
    if identities := _choices(params, 'identity'):
        # "none" is the customers whose source hasn't said what they are yet.
        queryset = queryset.filter(identity__in=['' if value == 'none' else value for value in identities])
    if sources := _choices(params, 'source'):
        queryset = queryset.annotate(source=SOURCE).filter(source__in=sources)
    if kinds := _choices(params, 'customer_type'):
        queryset = queryset.annotate(shown_type=SHOWN_TYPE).filter(shown_type__in=kinds)
    if params.get('phone') in ('yes', 'no'):
        queryset = queryset.filter(HAS_PHONE if params.get('phone') == 'yes' else ~HAS_PHONE)
    for name, lookup in (('count_min', 'requests_count__gte'), ('count_max', 'requests_count__lte')):
        number = _number(params, name)
        if number is not None:
            queryset = queryset.filter(**{lookup: number})
    date_from, date_to = _day(params, 'date_from'), _day(params, 'date_to')
    if date_from or date_to:
        queryset = queryset.annotate(added_day=TruncDate('created_at'))
        if date_from:
            queryset = queryset.filter(added_day__gte=date_from)
        if date_to:
            queryset = queryset.filter(added_day__lte=date_to)
    return queryset


def customer_filter_options():
    """What each filter can be set to, with how many customers have it."""
    def grouped(expression):
        rows = Customer.objects.order_by().annotate(choice=expression).values_list('choice').annotate(n=Count('id'))
        return sorted(rows, key=lambda row: -row[1])

    with_phone = Customer.objects.filter(HAS_PHONE).count()
    return {
        'identities': _counted((value or 'none', count) for value, count in grouped(F('identity'))),
        'sources': _counted(grouped(SOURCE)),
        'customer_types': _counted(grouped(SHOWN_TYPE)),
        'phones': [
            {'value': 'yes', 'count': with_phone},
            {'value': 'no', 'count': Customer.objects.count() - with_phone},
        ],
    }
