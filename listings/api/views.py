import queue
import threading

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import Count, Q, Sum, Value
from django.db.models.functions import Coalesce, NullIf
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from listings.alerts import NEW_MATCH_WINDOW, new_matches
from listings.background import SYNC_INTERVAL_SECONDS
from listings.matcher import refresh_latest_match, visible_match_q
from listings.models import Customer, Inquiry, Property, PropertyImage, PropertyMatch, PropertyRequest, SyncState
from listings.sync_runner import TASK_COMMANDS, claim_task, run_claimed_task

from .match_filters import filter_match_list, is_filtered, match_filter_options
from .pagination import NumberedPagination, sort_by
from .permissions import IsStaff
from .serializers import (
    CustomerSerializer,
    CustomTokenObtainPairSerializer,
    EmployeeCustomerUpdateSerializer,
    EmployeePropertyCreateSerializer,
    EmployeeInquirySerializer,
    EmployeePropertyRequestCreateSerializer,
    EmployeePropertyUpdateSerializer,
    EmployeeRequestUpdateSerializer,
    PropertyDetailSerializer,
    PropertyImageSerializer,
    PropertyImagesUploadSerializer,
    PropertyMatchSerializer,
    PropertyMatchStatusSerializer,
    PropertyRequestCreateSerializer,
    PropertyRequestSerializer,
    PropertySerializer,
    PublicInquiryCreateSerializer,
    PublicPropertyDetailSerializer,
    RegisterSerializer,
    SmartMatchRequestSerializer,
    staff_display_name,
)
from .throttles import LoginUsernameThrottle


def _filter_assigned(queryset, field, request):
    assigned = request.query_params.get('assigned')
    if assigned == 'me':
        return queryset.filter(**{field: request.user})
    if assigned == 'none':
        return queryset.filter(**{f'{field}__isnull': True})
    return queryset


def _remove_or_hide(instance):
    if instance.external_id:
        instance.hidden_by_staff = True
        instance.matched_at = None
        instance.save()
    else:
        instance.delete()


def _restore(model, pk):
    instance = get_object_or_404(model, pk=pk, hidden_by_staff=True)
    instance.hidden_by_staff = False
    instance.is_active = True
    instance.source_ended_at = None
    instance.source_checked_at = None  # Let the next check confirm it's still up.
    instance.matched_at = None
    instance.save()
    return Response(status=status.HTTP_204_NO_CONTENT)


def _cached_count(name, build_queryset):
    if not settings.COUNT_CACHE_SECONDS:
        return build_queryset().count()
    return cache.get_or_set(f'count:{name}', lambda: build_queryset().count(), settings.COUNT_CACHE_SECONDS)


def _visible_match_total():
    return _cached_count('visible_matches', lambda: PropertyMatch.objects.filter(visible_match_q()))


# ---------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------

class PropertyListAPIView(generics.ListAPIView):
    """GET /api/properties/ — replaces PropertyListView.
    Query params: source (agency|customers), q, min_price, max_price, purpose.
    """

    serializer_class = PropertySerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Property.objects.filter(is_active=True).prefetch_related('images').order_by('-image_count', '-id')

        source = self.request.query_params.get('source', 'agency')
        if source == 'agency':
            queryset = queryset.filter(is_agency_property=True)
        elif source == 'customers':
            queryset = queryset.filter(is_agency_property=False)

        query = self.request.query_params.get('q')
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(description__icontains=query)
                | Q(city__icontains=query)
                | Q(district__icontains=query)
            )

        purpose = self.request.query_params.get('purpose')
        if purpose:
            queryset = queryset.filter(purpose=purpose)

        district = self.request.query_params.get('district')
        if district:
            queryset = queryset.filter(district=district)

        property_type = self.request.query_params.get('property_type')
        if property_type:
            queryset = queryset.filter(property_type=property_type)

        # A listing with no price has no price_value, so a range leaves it out.
        for param, lookup in (('min_price', 'price_value__gte'), ('max_price', 'price_value__lte')):
            value = self.request.query_params.get(param)
            if value:
                try:
                    queryset = queryset.filter(**{lookup: int(value)})
                except ValueError:
                    pass

        return queryset


class PropertyFiltersAPIView(APIView):
    """GET /api/properties/filters/?source= — the districts and types that have listings."""

    permission_classes = [AllowAny]
    CACHE_SECONDS = 600

    def get(self, request):
        source = request.query_params.get('source')
        if source not in ('agency', 'customers', 'all'):
            source = 'agency'
        cache_key = f'property_filters:{source}'
        data = cache.get(cache_key)
        if data is None:
            listings = Property.objects.filter(is_active=True)
            if source != 'all':
                listings = listings.filter(is_agency_property=source == 'agency')
            data = {
                # order_by() because the model's default ordering would make distinct() see every row as unique.
                field: sorted(
                    value
                    for value in listings.exclude(**{f'{field}__isnull': True}).order_by().values_list(field, flat=True).distinct()
                    if value and value.strip()
                )
                for field in ('district', 'property_type')
            }
            cache.set(cache_key, data, self.CACHE_SECONDS)
        return Response({'districts': data['district'], 'property_types': data['property_type']})


class PropertyDetailAPIView(generics.RetrieveAPIView):
    queryset = Property.objects.filter(is_active=True).prefetch_related('images')
    serializer_class = PublicPropertyDetailSerializer
    permission_classes = [AllowAny]


class InquiryCreateAPIView(generics.CreateAPIView):
    queryset = Inquiry.objects.all()
    serializer_class = PublicInquiryCreateSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'public_inquiries'


class PropertyRequestCreateAPIView(generics.CreateAPIView):
    queryset = PropertyRequest.objects.all()
    serializer_class = PropertyRequestCreateSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'public_requests'


class RegisterAPIView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'register'

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        token_serializer = CustomTokenObtainPairSerializer(
            data={'username': user.username, 'password': request.data.get('password')}
        )
        token_serializer.is_valid(raise_exception=True)
        return Response(token_serializer.validated_data, status=status.HTTP_201_CREATED)


class LoginAPIView(TokenObtainPairView):
    serializer_class = CustomTokenObtainPairSerializer
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle, LoginUsernameThrottle]
    throttle_scope = 'login'


class LogoutAPIView(APIView):
    """POST /api/auth/logout/ — ends the session for good: without this, a copied refresh
    token would keep working for its full 7 days after the user signed out."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        try:
            RefreshToken(request.data.get('refresh', '')).blacklist()
        except TokenError:
            pass  # Already expired, already revoked or never valid: the outcome is the same.
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Employee (staff-only)
# ---------------------------------------------------------------------------

# What each staff list can be sorted by (?sort=name or -name). A synced row the source
# hasn't dated yet sorts by the day it was added, the date the page shows for it.
REQUEST_DATE = Coalesce('requested_at', 'created_at')
REQUEST_COLUMNS = {
    'date': REQUEST_DATE,
    'customer': 'customer__name',
    'type': 'request_type',
    'category': Coalesce(NullIf('property_category', Value('')), 'property_type'),
    'district': 'district',
}
REQUEST_SORTS = {
    **REQUEST_COLUMNS,
    'purpose': 'purpose',
    'price': Coalesce('max_price', 'min_price'),
    'assigned': Coalesce(NullIf('assigned_to__first_name', Value('')), 'assigned_to__username'),
}
MATCH_LIST_SORTS = {**REQUEST_COLUMNS, 'score': ['best_match_score', 'latest_match_at'], 'count': 'visible_matches'}
PROPERTY_SORTS = {
    'added': 'id',
    'date': Coalesce('listed_at', 'created_at'),
    'price': 'price_value',
    'area': 'area',
}
REQUEST_MATCH_SORTS = {
    'score': 'match_score',
    'date': Coalesce('property__listed_at', 'property__created_at'),
    'price': 'property__price_value',
    'area': 'property__area',
}


class EmployeeDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        return Response({
            'total_customers_count': Customer.objects.count(),
            'agency_properties_count': Property.objects.filter(is_agency_property=True, hidden_by_staff=False).count(),
            'customer_properties_count': Property.objects.filter(is_agency_property=False, is_active=True).count(),
            'smart_matches_count': _visible_match_total(),
            'total_requests_count': PropertyRequest.objects.filter(is_active=True).count(),
            'today': timezone.localdate(),
        })


class EmployeeRequestsAPIView(generics.ListCreateAPIView):
    """GET lists requests, POST adds one (preserving the Arabic purpose-parsing logic)."""

    permission_classes = [IsAuthenticated, IsStaff]

    def get_queryset(self):
        hidden = self.request.query_params.get('hidden') == '1'
        queryset = (
            PropertyRequest.objects.filter(hidden_by_staff=hidden)
            .select_related('customer', 'assigned_to')
        )
        queryset = sort_by(queryset, self.request, REQUEST_SORTS, '-date')
        query = self.request.query_params.get('q')
        if query:
            queryset = queryset.filter(
                Q(customer__name__icontains=query)
                | Q(customer__phone__icontains=query)
                | Q(district__icontains=query)
                | Q(property_type__icontains=query)
                | Q(title__icontains=query)
            )
        return _filter_assigned(queryset, 'assigned_to', self.request)

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return EmployeePropertyRequestCreateSerializer
        return PropertyRequestSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_request = serializer.save()
        return Response(PropertyRequestSerializer(new_request).data, status=status.HTTP_201_CREATED)


class EmployeeRequestDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    """View, edit or remove a request. A synced request is hidden instead of deleted,
    because the next sync would otherwise bring it back."""

    permission_classes = [IsAuthenticated, IsStaff]
    queryset = PropertyRequest.objects.filter(hidden_by_staff=False).select_related('customer', 'assigned_to')
    http_method_names = ['get', 'patch', 'delete', 'options']

    def get_serializer_class(self):
        return EmployeeRequestUpdateSerializer if self.request.method == 'PATCH' else PropertyRequestSerializer

    def perform_destroy(self, instance):
        _remove_or_hide(instance)


class EmployeeRequestRestoreAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]

    def post(self, request, pk):
        return _restore(PropertyRequest, pk)


class EmployeeCustomersListAPIView(generics.ListAPIView):
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated, IsStaff]

    def get_queryset(self):
        queryset = Customer.objects.annotate(requests_count=Count('requests')).order_by('-id')
        query = self.request.query_params.get('q')
        if query:
            queryset = queryset.filter(Q(name__icontains=query) | Q(phone__icontains=query) | Q(email__icontains=query))
        return queryset


class EmployeeCustomerDetailAPIView(generics.UpdateAPIView):
    serializer_class = EmployeeCustomerUpdateSerializer
    permission_classes = [IsAuthenticated, IsStaff]
    queryset = Customer.objects.all()
    http_method_names = ['patch', 'options']


class EmployeeStaffListAPIView(APIView):
    """GET /api/employee/staff/ — who work can be assigned to."""

    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        staff = User.objects.filter(is_staff=True, is_active=True).order_by('username')
        return Response([{'id': user.id, 'name': staff_display_name(user)} for user in staff])


class EmployeeInquiriesAPIView(generics.ListAPIView):
    serializer_class = EmployeeInquirySerializer
    permission_classes = [IsAuthenticated, IsStaff]

    def get_queryset(self):
        queryset = Inquiry.objects.select_related('customer', 'property').order_by('-created_at')
        query = self.request.query_params.get('q')
        if query:
            queryset = queryset.filter(
                Q(customer__name__icontains=query)
                | Q(customer__phone__icontains=query)
                | Q(property__title__icontains=query)
                | Q(message__icontains=query)
            )
        return queryset


class EmployeeInquiryDetailAPIView(generics.UpdateAPIView):
    """PATCH /api/employee/inquiries/<id>/ — update the follow-up status."""

    serializer_class = EmployeeInquirySerializer
    permission_classes = [IsAuthenticated, IsStaff]
    queryset = Inquiry.objects.select_related('customer', 'property')
    http_method_names = ['patch', 'options']


class EmployeePropertiesAPIView(generics.ListCreateAPIView):
    """GET lists properties (optionally ?type=customer|agency), POST adds one with images."""

    permission_classes = [IsAuthenticated, IsStaff]
    parser_classes = [MultiPartParser, FormParser]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return EmployeePropertyCreateSerializer
        return PropertySerializer

    def get_queryset(self):
        hidden = self.request.query_params.get('hidden') == '1'
        queryset = (
            Property.objects.filter(hidden_by_staff=hidden)
            .select_related('manager')
            .prefetch_related('images')
        )
        queryset = sort_by(queryset, self.request, PROPERTY_SORTS, '-added')
        query = self.request.query_params.get('q')
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(district__icontains=query)
                | Q(external_id__icontains=query)
                | Q(advertiser_name__icontains=query)
                | Q(advertiser_phone__icontains=query)
            )
        queryset = _filter_assigned(queryset, 'manager', self.request)
        filter_type = self.request.query_params.get('type')
        if filter_type == 'customer':
            queryset = queryset.filter(is_agency_property=False)
        elif filter_type == 'agency':
            queryset = queryset.filter(is_agency_property=True)
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_property = serializer.save()
        return Response(
            PropertyDetailSerializer(new_property, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class EmployeePropertyDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    """View, edit or remove a property. A synced listing is hidden instead of deleted,
    because the next sync would otherwise bring it back."""

    queryset = Property.objects.filter(hidden_by_staff=False).select_related('manager', 'owner').prefetch_related('images')
    permission_classes = [IsAuthenticated, IsStaff]
    http_method_names = ['get', 'patch', 'delete', 'options']

    def get_serializer_class(self):
        return EmployeePropertyUpdateSerializer if self.request.method == 'PATCH' else PropertyDetailSerializer

    def perform_destroy(self, instance):
        _remove_or_hide(instance)


class EmployeePropertyRestoreAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]

    def post(self, request, pk):
        return _restore(Property, pk)


def _mark_images_edited(prop):
    """Sync won't re-download photos an employee chose to manage."""
    if prop.external_id and 'images' not in prop.staff_edited_fields:
        Property.objects.filter(pk=prop.pk).update(staff_edited_fields=[*prop.staff_edited_fields, 'images'])


class EmployeePropertyImagesAPIView(APIView):
    """POST /api/employee/properties/<id>/images/ — add photos to a property."""

    permission_classes = [IsAuthenticated, IsStaff]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk):
        prop = get_object_or_404(Property, pk=pk, hidden_by_staff=False)
        serializer = PropertyImagesUploadSerializer(data=request.data, context={'property': prop})
        serializer.is_valid(raise_exception=True)
        for image in serializer.validated_data['images']:
            PropertyImage.objects.create(property=prop, image=image)
        _mark_images_edited(prop)
        return Response(
            PropertyImageSerializer(prop.images.order_by('id'), many=True, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class EmployeePropertyImageDetailAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]

    def delete(self, request, pk, image_pk):
        image = get_object_or_404(PropertyImage, pk=image_pk, property_id=pk)
        prop = image.property
        image.delete()
        _mark_images_edited(prop)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MatchListPagination(NumberedPagination):
    page_size = 25


class EmployeeSmartMatchesAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]
    pagination_class = MatchListPagination

    def get(self, request):
        # Best uncontacted match first. Stored values, so the cost is this page and not
        # every match there is.
        listed = PropertyRequest.objects.filter(is_active=True, latest_match_at__isnull=False)
        filtered = filter_match_list(listed, request.query_params)
        requests_with_matches = sort_by(
            filtered.select_related('customer', 'assigned_to'), request, MATCH_LIST_SORTS, '-score'
        )
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(requests_with_matches, request, view=self)

        since = timezone.now() - NEW_MATCH_WINDOW
        counts = {
            row['request_id']: row
            for row in PropertyMatch.objects.filter(visible_match_q(), request__in=page)
            .order_by()
            .values('request_id')
            .annotate(
                total=Count('id'),
                pending=Count('id', filter=Q(is_handled=False)),
                new=Count('id', filter=Q(is_handled=False, created_at__gte=since)),
            )
        }
        for item in page:
            row = counts.get(item.id, {})
            item.total_matches = row.get('total', 0)
            item.pending_matches = row.get('pending', 0)
            item.new_matches = row.get('new', 0)

        return Response({
            **paginator.page_details(),
            'matches': SmartMatchRequestSerializer(page, many=True).data,
            'total_matches_found': (
                filtered.aggregate(total=Sum('visible_matches'))['total'] or 0
                if is_filtered(request.query_params) else _visible_match_total()
            ),
            'filter_options': match_filter_options(listed),
        })


class EmployeeAlertsAPIView(APIView):
    """GET /api/employee/alerts/ — the number on the navigation badge."""

    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        since = timezone.now() - NEW_MATCH_WINDOW
        return Response({
            'new_matches': _cached_count('new_matches', new_matches),
            'new_requests': _cached_count(
                'new_requests', lambda: PropertyRequest.objects.filter(is_active=True, created_at__gte=since)
            ),
            'new_properties': _cached_count(
                'new_properties', lambda: Property.objects.filter(is_active=True, created_at__gte=since)
            ),
            'new_customers': _cached_count('new_customers', lambda: Customer.objects.filter(created_at__gte=since)),
            # Waiting for a reply however old, since each one is a customer asking.
            'new_inquiries': Inquiry.objects.filter(status='new').count(),
            # Includes an expired DealApp token: the sync fails and says why on the panel.
            'failed_syncs': SyncState.objects.filter(status=SyncState.FAILED).count(),
        })


class EmployeeMatchStatusAPIView(generics.UpdateAPIView):
    """PATCH /api/employee/matches/<id>/ — mark a match as contacted or sent."""

    serializer_class = PropertyMatchStatusSerializer
    permission_classes = [IsAuthenticated, IsStaff]
    queryset = PropertyMatch.objects.all()
    http_method_names = ['patch', 'options']

    def perform_update(self, serializer):
        match = serializer.save()
        refresh_latest_match([match.request_id])


class EmployeeRequestMatchesAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]
    # Sorted best first, and nobody works past the top ones on a single page.
    MAX_MATCHES_SHOWN = 100

    def get(self, request, pk):
        property_request = get_object_or_404(PropertyRequest.objects.select_related('customer', 'assigned_to'), id=pk)
        all_matches = PropertyMatch.objects.filter(request=property_request)
        visible_matches = all_matches.filter(visible_match_q())
        show_all = request.query_params.get('show') == 'all'
        match_records = (
            (all_matches if show_all else visible_matches)
            .select_related('request__customer', 'property')
            .prefetch_related('property__images')
        )
        match_records = sort_by(match_records, request, REQUEST_MATCH_SORTS, '-score')
        return Response({
            'property_request': PropertyRequestSerializer(property_request).data,
            'total_matches': match_records.count(),
            'hidden_matches': all_matches.count() - visible_matches.count(),
            'matches': PropertyMatchSerializer(
                match_records[:self.MAX_MATCHES_SHOWN], many=True, context={'request': request}
            ).data,
        })


# ---------------------------------------------------------------------------
# Sync trigger + live log streaming
# ---------------------------------------------------------------------------

class QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, data):
        if data:
            self.q.put(data)

    def flush(self):
        pass


class SyncStatusAPIView(APIView):
    """GET /api/employee/sync/status/ — what each sync task is doing, for the panel."""

    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        states = {state.task: state for state in SyncState.objects.all()}
        tasks = []
        for task in TASK_COMMANDS:
            state = states.get(task)
            tasks.append({
                'task': task,
                'status': state.status if state else SyncState.IDLE,
                'last_started_at': state.last_started_at if state else None,
                'last_success_at': state.last_success_at if state else None,
                'last_message': state.last_message if state else '',
            })
        backup = states.get('backup_data')
        return Response({
            'backup': {
                'status': backup.status if backup else SyncState.IDLE,
                'last_success_at': backup.last_success_at if backup else None,
                'last_message': backup.last_message if backup else '',
            },
            'background_enabled': settings.BACKGROUND_SYNC_ENABLED,
            'interval_minutes': SYNC_INTERVAL_SECONDS // 60,
            'tasks': tasks,
            'pending_matches': (
                Property.objects.filter(matched_at__isnull=True).count()
                + PropertyRequest.objects.filter(matched_at__isnull=True).count()
            ),
        })


class SyncTaskAPIView(APIView):
    """POST /api/employee/sync/<task_type>/ — triggers a data-sync management command
    and streams its stdout/stderr live, same mechanism as the old views_sync.py.

    Different task types can run in parallel, each on its own request and thread.
    The same task can't run twice at once, including when the background scheduler
    already started it."""

    permission_classes = [IsAuthenticated, IsStaff]

    def post(self, request, task_type):
        if task_type not in TASK_COMMANDS:
            return Response({'success': False, 'error': 'نوع مهمة غير معروف'}, status=status.HTTP_400_BAD_REQUEST)

        if not claim_task(task_type):
            return Response(
                {'success': False, 'error': 'هذه المهمة قيد التشغيل بالفعل'},
                status=status.HTTP_409_CONFLICT,
            )

        q = queue.Queue()
        writer = QueueWriter(q)

        def run_command():
            try:
                run_claimed_task(task_type, stdout=writer)
            finally:
                writer.write('__DONE__')

        threading.Thread(target=run_command, daemon=True).start()

        def event_stream():
            while True:
                data = q.get()
                if data == '__DONE__':
                    break
                yield data

        response = StreamingHttpResponse(event_stream(), content_type='text/plain; charset=utf-8')
        response['X-Accel-Buffering'] = 'no'
        return response
