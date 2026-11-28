import queue
import re
import subprocess
import threading

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Q, Sum, Value, When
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

from listings import source_keys
from listings.alerts import NEW_MATCH_WINDOW, new_matches
from listings.background import SYNC_INTERVAL_SECONDS
from listings.dealapp_phones import pull_request_phone
from listings.haraj_phones import is_haraj, pull_post_phone
from listings.customers import claim_phone
from listings.clipboard import MAX_PHOTOS, ClipboardUnavailable, copy_photos, paste_into_whatsapp_later
from listings.matcher import has_video, recount_advert_photos, worth_showing_q, MIN_VISIBLE_SCORE, refresh_latest_match, summary_fields, visible_match_q
from listings.models import (
    Customer, CustomerName, Inquiry, Property, PropertyImage, PropertyMatch, PropertyRequest, PropertyVideo,
    SyncCity, SyncState,
)
from listings.market_prices import district_reference
from listings.phone_pulls import phone_pull_statuses
from listings.phones import phone_search_text, pulled_today
from listings.sync_city import MAX_SELECTED_CITIES
from listings.sync_runner import ALL_COMMANDS, TASK_COMMANDS, claim_task, run_claimed_task
from listings.whatsapp import MAX_LISTINGS_PER_MESSAGE, message_for, send_link
from listings.whatsapp_web import NotLinked, SendFailed, send_now

from .match_filters import filter_match_list, match_filter_options, our_request_ids, request_form_options
from .customer_filters import customer_filter_options, filter_customer_list
from .property_filters import filter_property_list, property_filter_options
from .pagination import NumberedPagination, sort_by
from .permissions import IsStaff
from .serializers import (
    CustomerFileSerializer,
    CustomerSerializer,
    CustomTokenObtainPairSerializer,
    EmployeeCustomerUpdateSerializer,
    EmployeePropertyCreateSerializer,
    EmployeeInquirySerializer,
    EmployeePropertyRequestCreateSerializer,
    EmployeePropertyDetailSerializer,
    EmployeePropertyUpdateSerializer,
    EmployeeRequestUpdateSerializer,
    PropertyDetailSerializer,
    PropertyImageSerializer,
    StaffPropertyImageSerializer,
    PropertyVideoSerializer,
    PropertyVideosUploadSerializer,
    PropertyImagesUploadSerializer,
    PropertyMatchSerializer,
    PropertyMatchStatusSerializer,
    PropertyRequestCreateSerializer,
    PropertyRequestMatchSerializer,
    PropertyRequestSerializer,
    PropertySerializer,
    PublicInquiryCreateSerializer,
    PublicPropertyDetailSerializer,
    RegisterSerializer,
    SmartMatchRequestSerializer,
    staff_display_name,
)
from .throttles import LoginUsernameThrottle


def _phone_q(field, query):
    """A search of a phone field that also finds a number typed the way it is said: numbers
    are stored as +9665…, and "05…" is what a caller's number looks like on a screen."""
    found = Q(**{f'{field}__icontains': query})
    digits = phone_search_text(query)
    return found | Q(**{f'{field}__icontains': digits}) if digits else found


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
    # Matches with public ads, as on the smart matches page; owners' and brokers' have their own pages.
    return _cached_count(
        'visible_matches', lambda: PropertyMatch.objects.filter(visible_match_q(), property__listing_kind=Property.AD)
    )


# ---------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------

def _public_listings(source):
    """What the site shows visitors: listings still up, with photos or a video unless they're
    land, and each advert once however many sources it was pulled from."""
    queryset = Property.objects.filter(worth_showing_q(), is_active=True, duplicate_of__isnull=True)
    if source == 'agency':
        return queryset.filter(is_agency_property=True)
    if source == 'customers':
        return queryset.filter(is_agency_property=False)
    return queryset


class PropertyListAPIView(generics.ListAPIView):
    """GET /api/properties/ — replaces PropertyListView.
    Query params: source (agency|customers), q, min_price, max_price, purpose.
    """

    serializer_class = PropertySerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = _public_listings(self.request.query_params.get('source', 'agency'))
        queryset = queryset.annotate(has_video=has_video()).prefetch_related('images').order_by('-image_count', '-id')

        query = self.request.query_params.get('q')
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(description__icontains=query)
                | Q(city__icontains=query)
                | Q(district__icontains=query)
            )

        return filter_property_list(queryset, self.request.query_params)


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
            listings = _public_listings(source)
            options = property_filter_options(listings, f'public-property-filter-options:{source}')
            data = {
                # The same districts the filter offers: each once, however its listings spell it.
                'district': [row['value'] for row in options['districts']],
                # order_by() because the model's default ordering would make distinct() see every row as unique.
                'property_type': sorted(
                    value
                    for value in listings.exclude(property_type__isnull=True).order_by().values_list('property_type', flat=True).distinct()
                    if value and value.strip()
                ),
                'filter_options': options,
            }
            cache.set(cache_key, data, self.CACHE_SECONDS)
        return Response({
            'districts': data['district'], 'property_types': data['property_type'],
            'filter_options': data['filter_options'],
        })


class PropertyDetailAPIView(generics.RetrieveAPIView):
    queryset = Property.objects.filter(is_active=True).prefetch_related('images', 'videos')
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
# Whether there is a number to send a match to: seven requests in ten come from a source that hides it.
HAS_PHONE = Case(When(customer__phone__isnull=False, then=Value(1)), default=Value(0), output_field=IntegerField())


def match_list_sorts(prefix=''):
    latest, best, count = summary_fields(prefix)
    return {
        **REQUEST_COLUMNS, 'score': [best, latest], 'count': count,
        # The list's own order: the customers who can be reached first, best match first among them.
        'reach': [HAS_PHONE, best, latest],
    }


# Separate match lists for public ads (the default), owners' listings and brokers' listings (?kind=).
MATCH_LIST_KINDS = {'': ('', Property.AD), 'owner': ('owner_', Property.OWNER), 'broker': ('broker_', Property.BROKER)}
# The same split for the employee property lists.
PROPERTY_KINDS = {'': Property.AD, 'owner': Property.OWNER, 'broker': Property.BROKER}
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
        by_kind = dict(
            Property.objects.filter(is_agency_property=False, is_active=True)
            .order_by().values_list('listing_kind').annotate(total=Count('id'))
        )
        return Response({
            'total_customers_count': Customer.objects.count(),
            'customers_with_phone_count': Customer.objects.exclude(phone__isnull=True).exclude(phone='').count(),
            'agency_properties_count': Property.objects.filter(is_agency_property=True, hidden_by_staff=False).count(),
            'customer_properties_count': sum(by_kind.values()),
            # The same listings as customer_properties_count, by where an employee finds them.
            'listings_by_kind': {kind: by_kind.get(kind, 0) for kind in (Property.AD, Property.OWNER, Property.BROKER)},
            'smart_matches_count': _visible_match_total(),
            'total_requests_count': PropertyRequest.objects.filter(is_active=True).count(),
            'serious_requests_count': PropertyRequest.objects.filter(is_active=True, is_serious=True).count(),
            # Numbers DealApp handed over in the last 24 hours, against the automatic daily limit.
            'phone_pulls': {'used': pulled_today().count(), 'limit': settings.DEALAPP_PHONE_DAILY_LIMIT},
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
                | _phone_q('customer__phone', query)
                | Q(district__icontains=query)
                | Q(property_type__icontains=query)
                | Q(title__icontains=query)
            )
        queryset = filter_match_list(queryset, self.request.query_params)
        return _filter_assigned(queryset, 'assigned_to', self.request)

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        hidden = request.query_params.get('hidden') == '1'
        # What the filters offer comes from the whole list, not from the page or the filtered rows.
        response.data['filter_options'] = match_filter_options(
            PropertyRequest.objects.filter(hidden_by_staff=hidden), f'request-filter-options:{int(hidden)}',
        )
        return response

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


class EmployeeRequestPullPhoneAPIView(APIView):
    """POST /api/employee/requests/<id>/pull-phone/ — asks DealApp for the customer's number.
    DealApp records it as the account contacting the request, so it is asked for once."""

    permission_classes = [IsAuthenticated, IsStaff]

    def post(self, request, pk):
        item = get_object_or_404(PropertyRequest.objects.select_related('customer'), pk=pk, hidden_by_staff=False)
        customer = item.customer
        if customer.phone:
            return Response({'phone': customer.phone})
        if is_haraj(item.external_id):
            phone, problem = pull_post_phone(item.external_id)
        elif re.fullmatch(r'[0-9a-f]{24}', item.external_id or ''):
            phone, problem = pull_request_phone(item.external_id)
        else:
            return Response({'detail': 'الطلب ليس من ديل أب ولا حراج'}, status=status.HTTP_400_BAD_REQUEST)
        if not phone:
            return Response({'detail': problem}, status=status.HTTP_502_BAD_GATEWAY)
        # The number is who the customer is: one that's already on file means the same person.
        holder = claim_phone(customer, phone, pulled=True)
        if holder is None:
            other = Customer.objects.get(phone=phone)
            return Response(
                {'detail': f'الرقم {phone} مسجّل للعميل "{other.name}" من مصدر آخر'}, status=status.HTTP_409_CONFLICT,
            )
        return Response({'phone': holder.phone})


class EmployeePropertyPullPhoneAPIView(APIView):
    """POST /api/employee/properties/<id>/pull-phone/ — asks Haraj for the advertiser's number,
    the way its contact button does, in the platform's own signed-in Haraj window."""

    permission_classes = [IsAuthenticated, IsStaff]

    def post(self, request, pk):
        item = get_object_or_404(Property, pk=pk)
        if item.advertiser_phone:
            return Response({'phone': item.advertiser_phone})
        if not is_haraj(item.external_id):
            return Response({'detail': 'الإعلان ليس من حراج'}, status=status.HTTP_400_BAD_REQUEST)
        phone, problem = pull_post_phone(item.external_id)
        if not phone:
            return Response({'detail': problem}, status=status.HTTP_502_BAD_GATEWAY)
        Property.objects.filter(pk=item.pk).update(advertiser_phone=phone)
        return Response({'phone': phone})


class EmployeeCustomersListAPIView(generics.ListAPIView):
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated, IsStaff]

    def get_queryset(self):
        queryset = Customer.objects.annotate(requests_count=Count('requests')).order_by('-id')
        query = self.request.query_params.get('q')
        if query:
            # A customer is also found by a name they came with before.
            by_other_name = CustomerName.objects.filter(name__icontains=query).values('customer_id')
            queryset = queryset.filter(
                Q(name__icontains=query) | _phone_q('phone', query) | Q(email__icontains=query)
                | Q(pk__in=by_other_name)
            )
        return filter_customer_list(queryset, self.request.query_params)

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        seconds = settings.COUNT_CACHE_SECONDS
        response.data['filter_options'] = (
            cache.get_or_set('customer-filter-options', customer_filter_options, seconds)
            if seconds else customer_filter_options()
        )
        return response


class EmployeeCustomerDetailAPIView(generics.RetrieveUpdateAPIView):
    """GET is the customer's whole file: every request, listing, inquiry and what was sent to them.
    PATCH edits the customer's own details."""

    permission_classes = [IsAuthenticated, IsStaff]
    queryset = Customer.objects.all()
    http_method_names = ['get', 'patch', 'options']

    def get_serializer_class(self):
        return EmployeeCustomerUpdateSerializer if self.request.method == 'PATCH' else CustomerFileSerializer


class PropertyRequestOptionsAPIView(APIView):
    """GET /api/property-requests/options/ — the menus of the public "request a property" form:
    the types, cities and districts of the listings the site already shows."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(request_form_options())


class EmployeeRequestOptionsAPIView(APIView):
    """GET /api/employee/request-options/ — what the request forms list in their menus."""

    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        return Response(request_form_options())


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
                | _phone_q('customer__phone', query)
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
                | _phone_q('advertiser_phone', query)
            )
        queryset = _filter_assigned(queryset, 'manager', self.request)
        return filter_property_list(self._tab(queryset), self.request.query_params)

    def _tab(self, queryset):
        """The listings of the page's own tab: its kind, and ours or customers'. An advert
        pulled from several sources is listed once; a search still finds each copy, so one
        can be looked up by its own number at its source."""
        kind = PROPERTY_KINDS.get(self.request.query_params.get('kind', ''), Property.AD)
        queryset = queryset.filter(listing_kind=kind)
        if not self.request.query_params.get('q'):
            queryset = queryset.filter(duplicate_of__isnull=True)
        filter_type = self.request.query_params.get('type')
        if filter_type == 'customer':
            queryset = queryset.filter(is_agency_property=False)
        elif filter_type == 'agency':
            queryset = queryset.filter(is_agency_property=True)
        return queryset

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        params = request.query_params
        hidden = params.get('hidden') == '1'
        # What the filters offer comes from the whole tab, not from the page or the filtered rows.
        response.data['filter_options'] = property_filter_options(
            self._tab(Property.objects.filter(hidden_by_staff=hidden)),
            f"property-filter-options:{params.get('kind', '')}:{params.get('type', '')}:{int(hidden)}",
        )
        return response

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

    queryset = Property.objects.filter(hidden_by_staff=False).select_related('manager', 'owner').prefetch_related('images', 'videos')
    permission_classes = [IsAuthenticated, IsStaff]
    http_method_names = ['get', 'patch', 'delete', 'options']

    def get_serializer_class(self):
        return EmployeePropertyUpdateSerializer if self.request.method == 'PATCH' else EmployeePropertyDetailSerializer

    def perform_destroy(self, instance):
        _remove_or_hide(instance)


class EmployeePropertyRestoreAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]

    def post(self, request, pk):
        return _restore(Property, pk)


def _mark_media_edited(prop, media):
    """Sync won't re-download photos or videos an employee chose to manage."""
    if prop.external_id and media not in prop.staff_edited_fields:
        Property.objects.filter(pk=prop.pk).update(staff_edited_fields=[*prop.staff_edited_fields, media])


def _mark_images_edited(prop):
    _mark_media_edited(prop, 'images')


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
            StaffPropertyImageSerializer(prop.images.order_by('id'), many=True, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class EmployeePropertyImageDetailAPIView(APIView):
    """DELETE removes a photo. PATCH {"use_original": true} undoes what the check for advertiser
    details did to it: the photo is shown and sent as it came, and is not checked again."""

    permission_classes = [IsAuthenticated, IsStaff]

    def patch(self, request, pk, image_pk):
        image = get_object_or_404(PropertyImage, pk=image_pk, property_id=pk)
        if request.data.get('use_original') is not True:
            return Response({'detail': 'المطلوب use_original'}, status=status.HTTP_400_BAD_REQUEST)
        if image.cleaned_image:
            image.cleaned_image.delete(save=False)
        image.cleaned_image = None
        image.clean_status = PropertyImage.KEPT
        image.save(update_fields=['cleaned_image', 'clean_status'])
        recount_advert_photos([image.property_id])
        return Response(StaffPropertyImageSerializer(image, context={'request': request}).data)

    def delete(self, request, pk, image_pk):
        image = get_object_or_404(PropertyImage, pk=image_pk, property_id=pk)
        prop = image.property
        image.delete()
        _mark_images_edited(prop)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EmployeePropertyVideosAPIView(APIView):
    """POST /api/employee/properties/<id>/videos/ — add videos to a property."""

    permission_classes = [IsAuthenticated, IsStaff]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, pk):
        prop = get_object_or_404(Property, pk=pk, hidden_by_staff=False)
        serializer = PropertyVideosUploadSerializer(data=request.data, context={'property': prop})
        serializer.is_valid(raise_exception=True)
        for video in serializer.validated_data['videos']:
            PropertyVideo.objects.create(property=prop, video=video)
        _mark_media_edited(prop, 'videos')
        return Response(
            PropertyVideoSerializer(prop.videos.order_by('id'), many=True, context={'request': request}).data,
            status=status.HTTP_201_CREATED,
        )


class EmployeePropertyVideoDetailAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]

    def delete(self, request, pk, video_pk):
        video = get_object_or_404(PropertyVideo, pk=video_pk, property_id=pk)
        prop = video.property
        video.delete()
        _mark_media_edited(prop, 'videos')
        return Response(status=status.HTTP_204_NO_CONTENT)


class MatchListPagination(NumberedPagination):
    page_size = 25


class EmployeeSmartMatchesAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]
    pagination_class = MatchListPagination

    def get(self, request):
        # Best uncontacted match first. Stored values, so the cost is this page and not
        # every match there is.
        prefix, kind = MATCH_LIST_KINDS.get(request.query_params.get('kind', ''), MATCH_LIST_KINDS[''])
        latest_field, best_field, count_field = summary_fields(prefix)
        listed = PropertyRequest.objects.filter(is_active=True, **{f'{latest_field}__isnull': False})
        # Ours are public listings, so only that list has them.
        our_ids = our_request_ids() if kind == Property.AD else []
        filtered = filter_match_list(listed, request.query_params, prefix, our_ids)
        requests_with_matches = sort_by(
            filtered.select_related('customer', 'assigned_to'), request, match_list_sorts(prefix), '-reach'
        )
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(requests_with_matches, request, view=self)

        since = timezone.now() - NEW_MATCH_WINDOW
        counts = {
            row['request_id']: row
            for row in PropertyMatch.objects.filter(visible_match_q(), request__in=page)
            .filter(property__listing_kind=kind)
            .order_by()
            .values('request_id')
            .annotate(
                total=Count('id'),
                pending=Count('id', filter=Q(is_handled=False)),
                new=Count('id', filter=Q(is_handled=False, created_at__gte=since)),
                ours=Count('id', filter=Q(property__is_agency_property=True)),
            )
        }
        # Whatever was sent to the customer for this request, from any of the three lists.
        sent = dict(
            PropertyMatch.objects.filter(request__in=page, is_sent_to_customer=True)
            .order_by()
            .values('request_id')
            .annotate(total=Count('id'))
            .values_list('request_id', 'total')
        )
        # Every request the customer ever made, so a returning customer shows on the row.
        customer_requests = dict(
            PropertyRequest.objects.filter(customer__in={item.customer_id for item in page})
            .order_by()
            .values('customer_id')
            .annotate(total=Count('id'))
            .values_list('customer_id', 'total')
        )
        for item in page:
            row = counts.get(item.id, {})
            item.customer_requests = customer_requests.get(item.customer_id, 0)
            item.sent_matches = sent.get(item.id, 0)
            item.total_matches = row.get('total', 0)
            item.pending_matches = row.get('pending', 0)
            item.new_matches = row.get('new', 0)
            item.our_matches = row.get('ours', 0)
            item.best_match_score = getattr(item, best_field)

        return Response({
            **paginator.page_details(),
            'matches': SmartMatchRequestSerializer(page, many=True).data,
            'total_matches_found': (
                filtered.aggregate(total=Sum(count_field))['total'] or 0
            ),
            'filter_options': match_filter_options(listed, f'match-filter-options:{prefix}'),
            # How many requests the "ours only" button would leave, with the other filters on.
            'our_requests': (
                filter_match_list(listed, {**request.query_params.dict(), 'ours': 'yes'}, prefix, our_ids).count()
                if kind == Property.AD else 0
            ),
        })


class EmployeeAlertsAPIView(APIView):
    """GET /api/employee/alerts/ — the number on the navigation badge."""

    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        since = timezone.now() - NEW_MATCH_WINDOW
        return Response({
            'new_matches': _cached_count('new_matches', lambda: new_matches(Property.AD)),
            'new_owner_matches': _cached_count('new_owner_matches', lambda: new_matches(Property.OWNER)),
            'new_broker_matches': _cached_count('new_broker_matches', lambda: new_matches(Property.BROKER)),
            'new_requests': _cached_count(
                'new_requests', lambda: PropertyRequest.objects.filter(is_active=True, created_at__gte=since)
            ),
            **{
                name: _cached_count(name, lambda kind=kind: Property.objects.filter(
                    is_active=True, created_at__gte=since, listing_kind=kind,
                ))
                for name, kind in (
                    ('new_properties', Property.AD),
                    ('new_owner_properties', Property.OWNER),
                    ('new_broker_properties', Property.BROKER),
                )
            },
            'new_customers': _cached_count('new_customers', lambda: Customer.objects.filter(created_at__gte=since)),
            # Waiting for a reply however old, since each one is a customer asking.
            'new_inquiries': Inquiry.objects.filter(status='new').count(),
            # Includes an expired DealApp token: the sync fails and says why on the panel.
            'failed_syncs': SyncState.objects.filter(status=SyncState.FAILED).count(),
        })


class EmployeeCopyPhotosAPIView(APIView):
    """POST /api/employee/photos/copy/ {"image_ids": [...], "video_ids": [...]}: puts those photos
    and videos, in that order, on this PC's clipboard as files, for one paste into WhatsApp."""
    permission_classes = [IsAuthenticated, IsStaff]

    @staticmethod
    def _ids(value):
        if value is None:
            return []
        if not isinstance(value, list) or not all(isinstance(pk, int) and not isinstance(pk, bool) for pk in value):
            return None
        return list(dict.fromkeys(value))

    def post(self, request):
        ids, video_ids = self._ids(request.data.get('image_ids')), self._ids(request.data.get('video_ids'))
        if ids is None or video_ids is None or not (ids or video_ids) or len(ids) + len(video_ids) > MAX_PHOTOS:
            return Response(
                {'detail': f'اختر من 1 إلى {MAX_PHOTOS} صورة وفيديو.'}, status=status.HTTP_400_BAD_REQUEST
            )
        found = PropertyImage.objects.in_bulk(ids)
        found_videos = PropertyVideo.objects.in_bulk(video_ids)
        try:
            copied = copy_photos(
                [found[pk] for pk in ids if pk in found], [found_videos[pk] for pk in video_ids if pk in found_videos],
            )
        except (ClipboardUnavailable, OSError, subprocess.SubprocessError):
            return Response({'detail': 'تعذر النسخ على هذا الجهاز.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if not copied:
            return Response({'detail': 'الصور غير موجودة.'}, status=status.HTTP_404_NOT_FOUND)
        # From a send button: once the chat has opened, the PC pastes them into it.
        pasting = request.data.get('paste') is True
        if pasting:
            try:
                paste_into_whatsapp_later()
            except (ClipboardUnavailable, OSError):
                pasting = False
        return Response({'copied': copied, 'pasting': pasting})


class EmployeeMatchStatusAPIView(generics.UpdateAPIView):
    """PATCH /api/employee/matches/<id>/ — mark a match as contacted or sent."""

    serializer_class = PropertyMatchStatusSerializer
    permission_classes = [IsAuthenticated, IsStaff]
    queryset = PropertyMatch.objects.all()
    http_method_names = ['patch', 'options']

    def perform_update(self, serializer):
        was_sent = serializer.instance.is_sent_to_customer
        match = serializer.save()
        # Who said the message went out, and when, so a customer who didn't answer can be followed up.
        if match.is_sent_to_customer != was_sent:
            match.sent_at = timezone.now() if match.is_sent_to_customer else None
            match.sent_by = self.request.user if match.is_sent_to_customer else None
            match.save(update_fields=['sent_at', 'sent_by'])
        refresh_latest_match([match.request_id])


class EmployeeMatchSendWhatsappAPIView(APIView):
    """POST /api/employee/matches/<id>/send-whatsapp/ {"image_ids": [...], "video_ids": [...]}:
    sends this one listing to the request's customer now, from the platform's own WhatsApp
    window, and marks the match sent once it has gone. One press, one listing."""

    permission_classes = [IsAuthenticated, IsStaff]

    def post(self, request, pk):
        match = get_object_or_404(PropertyMatch.objects.select_related('request__customer', 'property'), pk=pk)
        ids = EmployeeCopyPhotosAPIView._ids(request.data.get('image_ids'))
        video_ids = EmployeeCopyPhotosAPIView._ids(request.data.get('video_ids'))
        if ids is None or video_ids is None or len(ids) + len(video_ids) > MAX_PHOTOS:
            return Response({'detail': f'اختر حتى {MAX_PHOTOS} صورة وفيديو.'}, status=status.HTTP_400_BAD_REQUEST)
        phone = match.request.customer.phone
        if not phone:
            return Response({'detail': 'العميل ليس له رقم'}, status=status.HTTP_400_BAD_REQUEST)
        # Only this listing's own files, in the order chosen.
        images = match.property.images.in_bulk(ids)
        videos = match.property.videos.in_bulk(video_ids)
        try:
            files = send_now(
                phone, message_for(match.request, [match.property]),
                [images[key] for key in ids if key in images], [videos[key] for key in video_ids if key in videos],
            )
        except NotLinked as error:
            return Response({'detail': str(error)}, status=status.HTTP_409_CONFLICT)
        except SendFailed as error:
            return Response({'detail': str(error)}, status=status.HTTP_502_BAD_GATEWAY)
        match.is_sent_to_customer = True
        match.sent_at = timezone.now()
        match.sent_by = request.user
        match.save(update_fields=['is_sent_to_customer', 'sent_at', 'sent_by'])
        refresh_latest_match([match.request_id])
        return Response({'sent': True, 'files': files})


class EmployeeRequestWhatsappMessageAPIView(APIView):
    """POST /api/employee/requests/<id>/whatsapp-message/ — one WhatsApp message to the customer
    about several of the request's matches, instead of a whole message for each listing."""

    permission_classes = [IsAuthenticated, IsStaff]

    def post(self, request, pk):
        item = get_object_or_404(PropertyRequest.objects.select_related('customer'), pk=pk)
        ids = request.data.get('match_ids')
        if not isinstance(ids, list) or not ids or not all(isinstance(value, int) for value in ids):
            return Response({'detail': 'اختر عقارًا واحدًا على الأقل'}, status=status.HTTP_400_BAD_REQUEST)
        if len(ids) > MAX_LISTINGS_PER_MESSAGE:
            return Response(
                {'detail': f'أقصى عدد في الرسالة الواحدة {MAX_LISTINGS_PER_MESSAGE} عقارات'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        matches = {match.id: match for match in item.matches.filter(id__in=ids).select_related('property')}
        if len(matches) != len(set(ids)):
            return Response({'detail': 'بعض العقارات ليست من توافقات هذا الطلب'}, status=status.HTTP_400_BAD_REQUEST)
        if not item.customer.phone:
            return Response({'detail': 'العميل ليس له رقم'}, status=status.HTTP_400_BAD_REQUEST)
        # In the order the employee chose them, which is best first.
        properties = [matches[match_id].property for match_id in dict.fromkeys(ids)]
        message = message_for(item, properties, follow_up=request.data.get('follow_up') is True)
        return Response({'href': send_link(item.customer.phone, message)})


class EmployeeRequestMatchesAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]
    # Sorted best first, and nobody works past the top ones on a single page.
    MAX_MATCHES_SHOWN = 100

    def get(self, request, pk):
        property_request = get_object_or_404(PropertyRequest.objects.select_related('customer', 'assigned_to'), id=pk)
        all_matches = PropertyMatch.objects.filter(request=property_request)
        _, kind = MATCH_LIST_KINDS.get(request.query_params.get('kind', ''), MATCH_LIST_KINDS[''])
        all_matches = all_matches.filter(property__listing_kind=kind)
        show_all = request.query_params.get('show') == 'all'
        our_matches = (all_matches if show_all else all_matches.filter(visible_match_q())).filter(
            property__is_agency_property=True
        ).count()
        if request.query_params.get('ours') == 'yes':
            all_matches = all_matches.filter(property__is_agency_property=True)
        visible_matches = all_matches.filter(visible_match_q())
        match_records = (
            (all_matches if show_all else visible_matches)
            .select_related('request__customer', 'property', 'sent_by')
            .prefetch_related('property__images', 'property__videos')
        )
        # Exactly the order chosen, best fit first when none is; ours have their own filter.
        match_records = sort_by(match_records, request, REQUEST_MATCH_SORTS, '-score')
        return Response({
            'property_request': PropertyRequestSerializer(property_request).data,
            'our_matches': our_matches,
            'total_matches': match_records.count(),
            'hidden_matches': all_matches.count() - visible_matches.count(),
            'matches': PropertyMatchSerializer(
                match_records[:self.MAX_MATCHES_SHOWN], many=True, context={'request': request}
            ).data,
        })


class EmployeePropertyMatchesAPIView(APIView):
    """GET /api/employee/properties/<id>/matches/ — the open requests this listing fits, best
    first, to send it to each customer from the listing's own page. Unlike the request's page
    it doesn't hide a listing for having no photos: this is the listing itself."""

    permission_classes = [IsAuthenticated, IsStaff]
    MAX_SHOWN = 200

    def get(self, request, pk):
        prop = get_object_or_404(Property, pk=pk, hidden_by_staff=False)
        worked_on = Q(is_handled=True) | Q(is_sent_to_customer=True)
        matches = (
            PropertyMatch.objects.filter(property=prop, request__is_active=True)
            .filter(Q(match_score__gte=MIN_VISIBLE_SCORE) | worked_on)
            .select_related('request__customer', 'request__assigned_to', 'property', 'sent_by')
            .order_by('-match_score', '-request__is_serious', '-request__id')
        )
        return Response({
            'total': matches.count(),
            'sent': matches.filter(is_sent_to_customer=True).count(),
            'matches': PropertyRequestMatchSerializer(
                matches[:self.MAX_SHOWN], many=True, context={'request': request}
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


def task_status(task, state):
    return {
        'task': task,
        'status': state.status if state else SyncState.IDLE,
        'last_started_at': state.last_started_at if state else None,
        'last_finished_at': state.last_finished_at if state else None,
        'last_success_at': state.last_success_at if state else None,
        'last_message': state.last_message if state else '',
    }


class ValuationReferenceAPIView(APIView):
    """GET /api/employee/valuation/reference/ — the Real Estate General Authority's average
    price per metre in every district, by kind of unit. Employees only: the Authority's
    approval is for the platform's own staff."""

    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        return Response(district_reference())


class SyncStatusAPIView(APIView):
    """GET /api/employee/sync/status/ — what each sync task is doing, for the panel."""

    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        states = {state.task: state for state in SyncState.objects.all()}
        backup = states.get('backup_data')
        return Response({
            'backup': {
                'status': backup.status if backup else SyncState.IDLE,
                'last_success_at': backup.last_success_at if backup else None,
                'last_message': backup.last_message if backup else '',
            },
            'background_enabled': settings.BACKGROUND_SYNC_ENABLED,
            'interval_minutes': SYNC_INTERVAL_SECONDS // 60,
            'tasks': [task_status(task, states.get(task)) for task in TASK_COMMANDS],
            # Scheduled only: these have no button on the panel.
            'automatic': [task_status(task, states.get(task)) for task in ALL_COMMANDS if task not in TASK_COMMANDS],
            'cities': list(SyncCity.objects.filter(is_selected=True).order_by('id').values_list('name', flat=True)),
            # Whether each source's account key is there and still good; never the key itself.
            'keys': source_keys.all_statuses(),
            # Each source's daily number limit and how much of it the last 24 hours used.
            'phone_pulls': phone_pull_statuses(),
            'pending_matches': (
                Property.objects.filter(matched_at__isnull=True).count()
                + PropertyRequest.objects.filter(matched_at__isnull=True).count()
            ),
        })


class SyncCitiesAPIView(APIView):
    """GET /api/employee/sync/cities/ — every city DealApp or Aqar lists, and which are pulled.
    PUT {"selected": [ids]} — replaces the choice. Scheduled and manual runs both read it
    when they start, so a run already under way finishes with the cities it began with."""

    permission_classes = [IsAuthenticated, IsStaff]

    def _payload(self):
        return {
            'max_selected': MAX_SELECTED_CITIES,
            'cities': [
                {
                    'id': city.id, 'name': city.name, 'is_selected': city.is_selected,
                    'dealapp': bool(city.dealapp_id), 'aqar': city.aqar_id is not None,
                }
                for city in SyncCity.objects.order_by('id')
            ],
        }

    def get(self, request):
        return Response(self._payload())

    def put(self, request):
        chosen = request.data.get('selected')
        if not isinstance(chosen, list) or not all(type(pk) is int for pk in chosen):
            return Response({'detail': 'أرسل أرقام المدن المختارة'}, status=status.HTTP_400_BAD_REQUEST)
        ids = set(chosen)
        if not ids:
            return Response({'detail': 'اختر مدينة واحدة على الأقل'}, status=status.HTTP_400_BAD_REQUEST)
        if len(ids) > MAX_SELECTED_CITIES:
            return Response(
                {'detail': f'أقصى عدد مدن للسحب {MAX_SELECTED_CITIES}، لتخفيف الطلبات على حساب ديل أب'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if SyncCity.objects.filter(id__in=ids).count() != len(ids):
            return Response({'detail': 'مدينة غير معروفة'}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            SyncCity.objects.filter(is_selected=True).exclude(id__in=ids).update(is_selected=False)
            SyncCity.objects.filter(id__in=ids).update(is_selected=True)
        return Response(self._payload())


class SyncKeyAPIView(APIView):
    """PUT /api/employee/sync/keys/<source>/ {"value": "..."} — saves the account key a source needs.
    DELETE removes it. Neither answers with the key: the panel only learns that one is saved."""

    permission_classes = [IsAuthenticated, IsStaff]

    def put(self, request, source):
        if source not in source_keys.SOURCES:
            return Response({'detail': 'مصدر غير معروف'}, status=status.HTTP_404_NOT_FOUND)
        value = source_keys.clean_key(request.data.get('value'))
        if not value:
            return Response(
                {'detail': 'الصق المفتاح كاملًا في سطر واحد بلا مسافات'}, status=status.HTTP_400_BAD_REQUEST,
            )
        source_keys.save_key(source, value)
        return Response({'keys': source_keys.all_statuses()})

    def delete(self, request, source):
        if source not in source_keys.SOURCES:
            return Response({'detail': 'مصدر غير معروف'}, status=status.HTTP_404_NOT_FOUND)
        source_keys.delete_key(source)
        return Response({'keys': source_keys.all_statuses()})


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
