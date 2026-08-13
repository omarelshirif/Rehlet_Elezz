from django.contrib.auth.models import User
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from listings.models import (
    Customer,
    Inquiry,
    Property,
    PropertyImage,
    PropertyMatch,
    PropertyRequest,
)


class CustomerSerializer(serializers.ModelSerializer):
    requests_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Customer
        fields = ['id', 'external_id', 'name', 'phone', 'email', 'customer_type', 'requests_count']


class PropertyImageSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PropertyImage
        fields = ['id', 'url']

    def get_url(self, obj):
        request = self.context.get('request')
        url = obj.get_url()
        if url and request is not None and url.startswith('/'):
            return request.build_absolute_uri(url)
        return url


class PropertySerializer(serializers.ModelSerializer):
    """Lighter serializer used for list endpoints."""

    main_image = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            'id', 'title', 'property_type', 'property_category', 'purpose',
            'price_display', 'area', 'city', 'district', 'region',
            'rooms', 'bathrooms', 'is_agency_property', 'created_at', 'main_image',
        ]

    def get_main_image(self, obj):
        image = obj.images.first()
        if not image:
            return None
        return PropertyImageSerializer(image, context=self.context).data.get('url')


class PropertyDetailSerializer(serializers.ModelSerializer):
    images = PropertyImageSerializer(many=True, read_only=True)
    owner = CustomerSerializer(read_only=True)

    class Meta:
        model = Property
        fields = [
            'id', 'external_id', 'is_agency_property', 'title', 'description',
            'property_type', 'property_category', 'area', 'price_display', 'commission',
            'address', 'city', 'district', 'street', 'location_url',
            'rooms', 'bathrooms', 'livings', 'floor', 'features',
            'purpose', 'license_number', 'plan_number',
            'owner', 'agent_name', 'agent_phone',
            'age', 'street_width', 'facade', 'region', 'advertiser_type', 'status',
            'advertiser_name', 'advertiser_phone', 'link', 'created_at', 'images',
        ]


class InquirySerializer(serializers.ModelSerializer):
    class Meta:
        model = Inquiry
        fields = ['id', 'customer', 'property', 'message', 'status', 'created_at']
        read_only_fields = ['status', 'created_at']


class PropertyRequestSerializer(serializers.ModelSerializer):
    customer = CustomerSerializer(read_only=True)

    class Meta:
        model = PropertyRequest
        fields = [
            'id', 'request_type', 'property_type', 'external_id', 'title', 'customer',
            'property_category', 'purpose', 'area', 'region', 'city', 'district',
            'is_agency_request', 'price_display', 'min_price', 'max_price',
            'created_at', 'link',
        ]


class PropertyRequestCreateSerializer(serializers.ModelSerializer):
    """Public "request a property" form — mirrors the old PropertyRequestForm:
    resolves/creates a Customer by phone, and never asks the public submitter
    for `purpose` (only `request_type`), matching existing behavior."""

    customer_name = serializers.CharField(max_length=100, write_only=True)
    customer_phone = serializers.CharField(max_length=20, write_only=True)

    class Meta:
        model = PropertyRequest
        fields = [
            'request_type', 'property_category', 'property_type', 'region', 'city',
            'district', 'min_price', 'max_price', 'customer_name', 'customer_phone',
        ]

    def create(self, validated_data):
        name = validated_data.pop('customer_name')
        phone = validated_data.pop('customer_phone')
        customer, _ = Customer.objects.get_or_create(phone=phone, defaults={'name': name})
        validated_data['customer'] = customer
        validated_data['is_agency_request'] = True
        return PropertyRequest.objects.create(**validated_data)


class EmployeePropertyRequestCreateSerializer(serializers.Serializer):
    """Employee "add request" form — preserves the Arabic بيع/إيجار purpose-parsing
    logic from the old add_request view verbatim."""

    customer_name = serializers.CharField(max_length=200)
    customer_phone = serializers.CharField(max_length=20)
    purpose = serializers.CharField()  # raw value, e.g. "بيع" or "إيجار" — parsed below
    property_category = serializers.CharField(required=False, allow_blank=True)
    property_type = serializers.CharField(max_length=100)
    region = serializers.CharField(required=False, allow_blank=True)
    city = serializers.CharField(max_length=100)
    district = serializers.CharField()
    max_price = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)

    def create(self, validated_data):
        name = validated_data['customer_name']
        phone = validated_data['customer_phone']
        customer, _ = Customer.objects.get_or_create(phone=phone, defaults={'name': name})

        purpose_raw = validated_data.get('purpose', '')
        if 'بيع' in purpose_raw:
            purpose = 'شراء'
            request_type = 'شراء'
        else:
            purpose = 'إيجار'
            request_type = 'إيجار'

        return PropertyRequest.objects.create(
            customer=customer,
            request_type=request_type,
            purpose=purpose,
            property_category=validated_data.get('property_category', ''),
            property_type=validated_data['property_type'],
            region=validated_data.get('region', ''),
            city=validated_data['city'],
            district=validated_data['district'],
            max_price=validated_data.get('max_price'),
        )


class EmployeePropertyCreateSerializer(serializers.Serializer):
    """Employee "add property" form — accepts multipart with an `images` file list,
    mirroring the old add_property view."""

    title = serializers.CharField(max_length=200)
    purpose = serializers.CharField(max_length=100, required=False, allow_blank=True)
    property_type = serializers.CharField(max_length=100, required=False, allow_blank=True)
    property_category = serializers.CharField(max_length=100, required=False, allow_blank=True)
    region = serializers.CharField(max_length=100, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    district = serializers.CharField(max_length=100, required=False, allow_blank=True)
    price_display = serializers.CharField(max_length=100, required=False, allow_blank=True)
    area = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    rooms = serializers.IntegerField(required=False, allow_null=True)
    bathrooms = serializers.IntegerField(required=False, allow_null=True)
    age = serializers.CharField(max_length=50, required=False, allow_blank=True)
    description = serializers.CharField(required=False, allow_blank=True)
    is_agency_property = serializers.BooleanField(required=False, default=False)
    images = serializers.ListField(
        child=serializers.ImageField(), required=False, allow_empty=True, write_only=True,
    )

    def create(self, validated_data):
        images = validated_data.pop('images', [])
        new_property = Property.objects.create(
            title=validated_data.get('title'),
            purpose=validated_data.get('purpose', ''),
            property_type=validated_data.get('property_type', ''),
            property_category=validated_data.get('property_category', ''),
            region=validated_data.get('region', ''),
            city=validated_data.get('city', ''),
            district=validated_data.get('district', ''),
            price_display=validated_data.get('price_display', ''),
            area=validated_data.get('area'),
            rooms=validated_data.get('rooms'),
            bathrooms=validated_data.get('bathrooms'),
            age=validated_data.get('age', ''),
            description=validated_data.get('description', ''),
            is_agency_property=validated_data.get('is_agency_property', False),
        )
        for img in images:
            PropertyImage.objects.create(property=new_property, image=img)
        return new_property


class PropertyMatchSerializer(serializers.ModelSerializer):
    property = PropertySerializer(read_only=True)
    request = PropertyRequestSerializer(read_only=True)
    whatsapp_link = serializers.SerializerMethodField()

    class Meta:
        model = PropertyMatch
        fields = [
            'id', 'request', 'property', 'match_score',
            'is_sent_to_customer', 'is_handled', 'created_at', 'whatsapp_link',
        ]

    def get_whatsapp_link(self, obj):
        try:
            return obj.generate_whatsapp_link()
        except Exception:
            return None


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Adds is_staff/username to the login response so the frontend can route
    staff -> /employee vs regular users -> / , replicating the old login_view redirect."""

    def validate(self, attrs):
        data = super().validate(attrs)
        data['username'] = self.user.username
        data['is_staff'] = self.user.is_staff
        return data


class SmartMatchRequestSerializer(PropertyRequestSerializer):
    total_matches = serializers.IntegerField(read_only=True)

    class Meta(PropertyRequestSerializer.Meta):
        fields = PropertyRequestSerializer.Meta.fields + ['total_matches']


class RegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ['username', 'email', 'password']

    def validate_email(self, value):
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError('هذا البريد الإلكتروني مسجل مسبقاً. الرجاء استخدام بريد آخر أو تسجيل الدخول.')
        return value

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password'],
        )
