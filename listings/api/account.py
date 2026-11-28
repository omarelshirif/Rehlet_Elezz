"""What a signed-in visitor gets: saved listings, and their own requests and inquiries.

Everything here is scoped to request.user. Only rows submitted while signed in count as
theirs: a phone number proves nothing, since anyone can type someone else's. For the same
reason nothing here shows the Customer's name, which may have been entered by another person.
"""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, OuterRef, Subquery
from django.db.models.functions import Coalesce, TruncDate
from django.shortcuts import get_object_or_404
from django.utils import translation
from rest_framework import generics, serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from listings.matcher import MIN_VISIBLE_SCORE, has_video, shown_to_visitors_q
from listings.models import Favorite, Inquiry, Property, PropertyMatch, PropertyRequest

from .match_filters import _choices, _day, filter_match_list, match_filter_options
from .property_filters import filter_property_list, property_filter_options, public_listings
from .serializers import PropertyRequestCreateSerializer, PublicInquiryCreateSerializer, PublicPropertySerializer

# The request filters a visitor's own list takes; the rest are for the staff's lists.
MY_REQUEST_FILTERS = ('type', 'category', 'district', 'date_from', 'date_to')


def _suitable_count():
    """How many listings suit a request, counted the way its own page lists them: good
    matches with listings the site shows (see public_listings)."""
    suitable = PropertyMatch.objects.filter(
        shown_to_visitors_q('property__'), request=OuterRef('pk'), match_score__gte=MIN_VISIBLE_SCORE,
    )
    return Coalesce(Subquery(suitable.order_by().values('request').annotate(n=Count('id')).values('n')), 0)


class FavoriteAddSerializer(serializers.Serializer):
    property = serializers.PrimaryKeyRelatedField(queryset=Property.objects.filter(is_active=True))


class MyRequestSerializer(serializers.ModelSerializer):
    match_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = PropertyRequest
        fields = [
            'id', 'request_type', 'property_type', 'city', 'district',
            'price_display', 'created_at', 'match_count',
        ]


class MyInquirySerializer(serializers.ModelSerializer):
    property_title = serializers.CharField(source='property.title')
    property_active = serializers.BooleanField(source='property.is_active')
    status_label = serializers.CharField(source='get_status_display')

    class Meta:
        model = Inquiry
        fields = [
            'id', 'property', 'property_title', 'property_active',
            'message', 'status_label', 'created_at',
        ]


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField()
    new_password = serializers.CharField()

    def validate_current_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError('كلمة المرور الحالية غير صحيحة')
        return value

    def validate_new_password(self, value):
        # The site is in Arabic, whatever language the rest of Django runs in.
        with translation.override('ar'):
            try:
                validate_password(value, user=self.context['request'].user)
            except DjangoValidationError as exc:
                raise serializers.ValidationError([str(message) for message in exc.messages])
        return value


def _remember_name(user, name):
    """Accounts only have a username, so keep the first name typed for prefilling forms."""
    if not user.first_name:
        user.first_name = name[:150]
        user.save(update_fields=['first_name'])


class _ThrottledWhenPosting:
    """The same limits as the public forms, without limiting how often someone views their lists."""

    throttle_classes = [ScopedRateThrottle]

    def get_throttles(self):
        return super().get_throttles() if self.request.method == 'POST' else []


class MeAPIView(APIView):
    """GET /api/me/ — who is signed in, and what to prefill their forms with."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        # The number they typed last, whichever form it was on.
        newest = max(
            (
                row
                for model in (PropertyRequest, Inquiry)
                for row in model.objects.filter(submitted_by=user, customer__phone__isnull=False)
                .order_by('-created_at').values_list('created_at', 'customer__phone')[:1]
            ),
            default=(None, ''),
        )
        return Response({'username': user.username, 'name': user.first_name, 'phone': newest[1]})


class FavoritesAPIView(generics.ListCreateAPIView):
    """Saved listings. One that ended stays, with is_active false, so the page can say its
    advert ended: a favourite that vanished looked like the list had lost it."""

    permission_classes = [IsAuthenticated]
    serializer_class = PublicPropertySerializer

    def _saved(self):
        return Property.objects.filter(favorited_by__user=self.request.user)

    def get_queryset(self):
        queryset = self._saved().annotate(has_video=has_video()).prefetch_related('images').order_by('-favorited_by__id')
        return filter_property_list(queryset, self.request.query_params)

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data['filter_options'] = property_filter_options(self._saved(), None)
        return response

    def create(self, request, *args, **kwargs):
        serializer = FavoriteAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        Favorite.objects.get_or_create(user=request.user, property=serializer.validated_data['property'])
        return Response(status=status.HTTP_201_CREATED)


class FavoriteIdsAPIView(APIView):
    """Which listings to show as saved while browsing."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({'ids': list(request.user.favorites.values_list('property_id', flat=True))})


class FavoriteDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, property_id):
        request.user.favorites.filter(property_id=property_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _my_requests(user):
    return (
        PropertyRequest.objects.filter(submitted_by=user, hidden_by_staff=False)
        .annotate(match_count=_suitable_count())
        .order_by('-id')
    )


class MyRequestsAPIView(_ThrottledWhenPosting, generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'public_requests'

    def get_queryset(self):
        if self.request.method != 'GET':
            return _my_requests(self.request.user)
        # Only the filters that mean something to the person who sent the request.
        params = {name: self.request.query_params.get(name, '') for name in MY_REQUEST_FILTERS}
        return filter_match_list(_my_requests(self.request.user), params)

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        mine = PropertyRequest.objects.filter(submitted_by=request.user, hidden_by_staff=False)
        options = match_filter_options(mine, None)
        response.data['filter_options'] = {name: options[name] for name in ('types', 'categories', 'districts')}
        return response

    def get_serializer_class(self):
        return PropertyRequestCreateSerializer if self.request.method == 'POST' else MyRequestSerializer

    def perform_create(self, serializer):
        _remember_name(self.request.user, serializer.validated_data['customer_name'])
        serializer.save(submitted_by=self.request.user)


class MyRequestDetailAPIView(generics.RetrieveDestroyAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = MyRequestSerializer

    def get_queryset(self):
        return _my_requests(self.request.user)

    def perform_destroy(self, instance):
        # Hidden rather than deleted: the agency keeps the lead, and can restore it.
        instance.hidden_by_staff = True
        instance.save()


class MyRequestMatchesAPIView(generics.ListAPIView):
    """Listings that suit one of the user's requests: the ones the site itself shows, with
    the same public fields."""

    permission_classes = [IsAuthenticated]
    serializer_class = PublicPropertySerializer

    def get_queryset(self):
        return filter_property_list(self._suitable(), self.request.query_params)

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        response.data['filter_options'] = property_filter_options(self._suitable().order_by(), None)
        return response

    def _suitable(self):
        request_obj = get_object_or_404(_my_requests(self.request.user), pk=self.kwargs['pk'])
        return (
            public_listings()
            .filter(matches__request=request_obj, matches__match_score__gte=MIN_VISIBLE_SCORE)
            .annotate(has_video=has_video())
            .prefetch_related('images').order_by('-matches__match_score', '-id')
        )


class MyInquiriesAPIView(_ThrottledWhenPosting, generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'public_inquiries'

    def _mine(self):
        return Inquiry.objects.filter(submitted_by=self.request.user)

    def get_queryset(self):
        queryset = self._mine().select_related('property').order_by('-id')
        params = self.request.query_params
        if statuses := _choices(params, 'status'):
            queryset = queryset.filter(status__in=statuses)
        date_from, date_to = _day(params, 'date_from'), _day(params, 'date_to')
        if date_from or date_to:
            queryset = queryset.annotate(sent_day=TruncDate('created_at'))
            if date_from:
                queryset = queryset.filter(sent_day__gte=date_from)
            if date_to:
                queryset = queryset.filter(sent_day__lte=date_to)
        return queryset

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        labels = dict(Inquiry._meta.get_field('status').choices)
        counts = self._mine().order_by().values_list('status').annotate(n=Count('id'))
        response.data['filter_options'] = {
            'statuses': [
                {'value': value, 'label': labels.get(value, value), 'count': count}
                for value, count in sorted(counts, key=lambda row: -row[1])
            ],
        }
        return response

    def get_serializer_class(self):
        return PublicInquiryCreateSerializer if self.request.method == 'POST' else MyInquirySerializer

    def perform_create(self, serializer):
        _remember_name(self.request.user, serializer.validated_data['customer_name'])
        serializer.save(submitted_by=self.request.user)


class PasswordChangeAPIView(APIView):
    """Changing the password also signs out every session, in case that's why it's changing."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data['new_password'])
        request.user.save(update_fields=['password'])
        for token in OutstandingToken.objects.filter(user=request.user):
            BlacklistedToken.objects.get_or_create(token=token)
        return Response(status=status.HTTP_204_NO_CONTENT)
