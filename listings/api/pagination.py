from django.db.models import F
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class NumberedPagination(PageNumberPagination):
    """Page links with numbers need the number of pages, and lists let staff pick how many rows."""

    page_size_query_param = 'page_size'
    max_page_size = 100

    def page_details(self):
        return {
            'count': self.page.paginator.count,
            'total_pages': self.page.paginator.num_pages,
            'page_size': self.page.paginator.per_page,
            'next': self.get_next_link(),
            'previous': self.get_previous_link(),
        }

    def get_paginated_response(self, data):
        return Response({**self.page_details(), 'results': data})


def sort_by(queryset, request, options, default):
    """Orders by ?sort=<name> (or -<name> for descending), one of the names a list offers.
    Anything else gets the list's default. Empty values go last either way, and the id
    keeps rows with the same value in a stable order across pages."""
    sort = request.query_params.get('sort') or default
    name = sort.removeprefix('-')
    if name not in options:
        sort, name = default, default.removeprefix('-')
    descending = sort.startswith('-')
    fields = options[name]
    if not isinstance(fields, (list, tuple)):
        fields = [fields]
    order = []
    for field in fields:
        expression = F(field) if isinstance(field, str) else field
        order.append(expression.desc(nulls_last=True) if descending else expression.asc(nulls_last=True))
    return queryset.order_by(*order, '-id' if descending else 'id')
