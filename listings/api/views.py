import queue
import threading
import traceback

from django.contrib.auth.models import User
from django.core.management import call_command
from django.db.models import Count, IntegerField, Q, Value
from django.db.models.functions import Cast, Replace
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from listings.matcher import find_matches_for_request
from listings.models import Customer, Inquiry, Property, PropertyMatch, PropertyRequest

from .permissions import IsStaff
from .serializers import (
    CustomerSerializer,
    CustomTokenObtainPairSerializer,
    EmployeePropertyCreateSerializer,
    EmployeePropertyRequestCreateSerializer,
    InquirySerializer,
    PropertyDetailSerializer,
    PropertyMatchSerializer,
    PropertyRequestCreateSerializer,
    PropertyRequestSerializer,
    PropertySerializer,
    RegisterSerializer,
    SmartMatchRequestSerializer,
)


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
        queryset = Property.objects.annotate(num_images=Count('images')).order_by('-num_images', '-id')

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

        min_price = self.request.query_params.get('min_price')
        max_price = self.request.query_params.get('max_price')
        if min_price or max_price:
            # price_display is a free-text, comma-formatted field (e.g. "1,300,000") — no
            # numeric price field exists. Best-effort: strip commas and cast; SQLite's CAST
            # is lenient and returns 0 for non-numeric text rather than erroring, so a
            # malformed value is silently excluded from range matches instead of breaking
            # the request.
            queryset = queryset.annotate(
                price_numeric=Cast(Replace('price_display', Value(','), Value('')), IntegerField())
            )
            if min_price:
                try:
                    queryset = queryset.filter(price_numeric__gte=int(min_price))
                except ValueError:
                    pass
            if max_price:
                try:
                    queryset = queryset.filter(price_numeric__lte=int(max_price))
                except ValueError:
                    pass

        return queryset


class PropertyDetailAPIView(generics.RetrieveAPIView):
    queryset = Property.objects.all()
    serializer_class = PropertyDetailSerializer
    permission_classes = [AllowAny]


class InquiryCreateAPIView(generics.CreateAPIView):
    queryset = Inquiry.objects.all()
    serializer_class = InquirySerializer
    permission_classes = [AllowAny]


class PropertyRequestCreateAPIView(generics.CreateAPIView):
    queryset = PropertyRequest.objects.all()
    serializer_class = PropertyRequestCreateSerializer
    permission_classes = [AllowAny]


class RegisterAPIView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]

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


# ---------------------------------------------------------------------------
# Employee (staff-only)
# ---------------------------------------------------------------------------

class EmployeeDashboardAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        return Response({
            'total_customers_count': Customer.objects.count(),
            'agency_properties_count': Property.objects.filter(is_agency_property=True).count(),
            'customer_properties_count': Property.objects.filter(is_agency_property=False).count(),
            'smart_matches_count': PropertyMatch.objects.count(),
            'total_requests_count': PropertyRequest.objects.count(),
            'today': timezone.localdate(),
        })


class EmployeeRequestsAPIView(generics.ListCreateAPIView):
    """GET lists requests, POST adds one (preserving the Arabic purpose-parsing logic)."""

    permission_classes = [IsAuthenticated, IsStaff]
    queryset = PropertyRequest.objects.select_related('customer').order_by('-created_at')

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return EmployeePropertyRequestCreateSerializer
        return PropertyRequestSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_request = serializer.save()
        return Response(PropertyRequestSerializer(new_request).data, status=status.HTTP_201_CREATED)


class EmployeeCustomersListAPIView(generics.ListAPIView):
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated, IsStaff]
    queryset = Customer.objects.annotate(requests_count=Count('requests')).order_by('-id')


class EmployeePropertiesAPIView(generics.ListCreateAPIView):
    """GET lists properties (optionally ?type=customer|agency), POST adds one with images."""

    permission_classes = [IsAuthenticated, IsStaff]
    parser_classes = [MultiPartParser, FormParser]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return EmployeePropertyCreateSerializer
        return PropertySerializer

    def get_queryset(self):
        queryset = Property.objects.all().order_by('-id')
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


class EmployeePropertyDetailAPIView(generics.RetrieveAPIView):
    queryset = Property.objects.all()
    serializer_class = PropertyDetailSerializer
    permission_classes = [IsAuthenticated, IsStaff]


class EmployeeSmartMatchesAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request):
        requests_with_matches = (
            PropertyRequest.objects.annotate(total_matches=Count('matches'))
            .filter(total_matches__gt=0)
            .order_by('-created_at')
        )
        return Response({
            'matches': SmartMatchRequestSerializer(requests_with_matches, many=True).data,
            'total_matches_found': PropertyMatch.objects.count(),
        })


class EmployeeRequestMatchesAPIView(APIView):
    permission_classes = [IsAuthenticated, IsStaff]

    def get(self, request, pk):
        property_request = get_object_or_404(PropertyRequest, id=pk)
        find_matches_for_request(property_request)
        match_records = PropertyMatch.objects.filter(request=property_request)
        return Response({
            'property_request': PropertyRequestSerializer(property_request).data,
            'matches': PropertyMatchSerializer(match_records, many=True).data,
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


class SyncTaskAPIView(APIView):
    """POST /api/employee/sync/<task_type>/ — triggers a data-sync management command
    and streams its stdout/stderr live, same mechanism as the old views_sync.py."""

    permission_classes = [IsAuthenticated, IsStaff]

    COMMAND_MAP = {
        'ads': 'sync_ads',
        'requests': 'sync_requests',
        'aqar': 'sync_ads_aqar',
    }

    def post(self, request, task_type):
        command = self.COMMAND_MAP.get(task_type)
        if command is None:
            return Response({'success': False, 'error': 'نوع مهمة غير معروف'}, status=status.HTTP_400_BAD_REQUEST)

        q = queue.Queue()
        writer = QueueWriter(q)

        def run_command():
            try:
                call_command(command, stdout=writer, stderr=writer)
            except Exception as e:
                writer.write(f"❌ خطأ داخلي أثناء التشغيل: {str(e)}\n{traceback.format_exc()}")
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
