import re

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import translation
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from listings.matcher import describe_match, rent_period_of
from listings.phones import normalize_phone
from listings.models import (
    Customer,
    Inquiry,
    Property,
    PropertyImage,
    PropertyMatch,
    PropertyRequest,
)

# 9+ digits, allowing spaces or hyphens between them. Prices don't trigger this
# because they're shorter and written with commas.
PHONE_LIKE = re.compile(r"\+?\d(?:[\s\-]*\d){8,}")
HIDDEN_PHONE = "[رقم مخفي]"

MAX_IMAGES_PER_PROPERTY = 20
MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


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
        if url and url.startswith('/'):
            if settings.PUBLIC_MEDIA_ORIGIN:
                return settings.PUBLIC_MEDIA_ORIGIN + url
            if request is not None:
                return request.build_absolute_uri(url)
        return url


class PropertySerializer(serializers.ModelSerializer):
    """Lighter serializer used for list endpoints."""

    main_image = serializers.SerializerMethodField()
    price_period = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            'id', 'title', 'property_type', 'property_category', 'purpose',
            'price_display', 'area', 'city', 'district', 'region',
            'rooms', 'bathrooms', 'is_agency_property', 'created_at', 'listed_at', 'main_image', 'is_active',
            'price_period',
        ]

    def get_price_period(self, obj):
        return rent_period_of(obj)

    def get_main_image(self, obj):
        # all(), not first(): lists prefetch images, and first() would ignore that.
        image = min(obj.images.all(), key=lambda item: item.pk, default=None)
        if not image:
            return None
        return PropertyImageSerializer(image, context=self.context).data.get('url')


class PropertyDetailSerializer(serializers.ModelSerializer):
    images = PropertyImageSerializer(many=True, read_only=True)
    owner = CustomerSerializer(read_only=True)
    price_period = serializers.SerializerMethodField()
    manager_name = serializers.SerializerMethodField()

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
            'advertiser_name', 'advertiser_phone', 'link', 'created_at', 'listed_at', 'images',
            'is_active', 'source_ended_at', 'price_period', 'manager', 'manager_name', 'staff_edited_fields',
        ]

    def get_price_period(self, obj):
        return rent_period_of(obj)

    def get_manager_name(self, obj):
        return staff_display_name(obj.manager)


def staff_display_name(user):
    return (user.get_full_name() or user.username) if user else None


def validated_phone(value):
    phone = normalize_phone(value)
    if phone is None:
        raise serializers.ValidationError("رقم الجوال غير صحيح")
    return phone


def hide_phone_numbers(text):
    """Listing text often has the advertiser's number in it, in any digit script."""
    return PHONE_LIKE.sub(HIDDEN_PHONE, text) if text else text


class PublicPropertyDetailSerializer(serializers.ModelSerializer):
    """What anonymous visitors may see. This is a whitelist on purpose: owner and
    advertiser details, commission and the source link stay employee-only."""

    images = PropertyImageSerializer(many=True, read_only=True)
    description = serializers.SerializerMethodField()
    features = serializers.SerializerMethodField()
    contact_name = serializers.SerializerMethodField()
    contact_phone = serializers.SerializerMethodField()
    price_period = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            'id', 'is_agency_property', 'title', 'description',
            'property_type', 'property_category', 'area', 'price_display',
            'city', 'district', 'street', 'location_url',
            'rooms', 'bathrooms', 'livings', 'floor', 'features',
            'purpose', 'license_number', 'plan_number',
            'age', 'street_width', 'facade', 'region', 'status',
            'created_at', 'listed_at', 'images', 'contact_name', 'contact_phone', 'price_period',
        ]

    def get_price_period(self, obj):
        return rent_period_of(obj)

    def get_description(self, obj):
        return hide_phone_numbers(obj.description)

    def get_features(self, obj):
        return hide_phone_numbers(obj.features)

    # Leads go to the agency, never the advertiser. The agency's own listings can
    # name the agent in charge of them.
    def get_contact_name(self, obj):
        if obj.is_agency_property and obj.agent_phone and obj.agent_name:
            return obj.agent_name
        return settings.AGENCY_NAME

    def get_contact_phone(self, obj):
        if obj.is_agency_property and obj.agent_phone:
            return obj.agent_phone
        return settings.AGENCY_PHONE


class PublicInquiryCreateSerializer(serializers.ModelSerializer):
    """A visitor's inquiry about a property, creating the Customer if it's a new number."""

    customer_name = serializers.CharField(max_length=100, write_only=True)
    customer_phone = serializers.CharField(max_length=30, write_only=True)
    message = serializers.CharField(max_length=2000)

    class Meta:
        model = Inquiry
        fields = ['id', 'property', 'message', 'customer_name', 'customer_phone', 'status', 'created_at']
        read_only_fields = ['status', 'created_at']

    def validate_customer_phone(self, value):
        return validated_phone(value)

    def create(self, validated_data):
        name = validated_data.pop('customer_name')
        phone = validated_data.pop('customer_phone')
        customer, _ = Customer.objects.get_or_create(phone=phone, defaults={'name': name})
        return Inquiry.objects.create(customer=customer, **validated_data)


class EmployeeInquirySerializer(serializers.ModelSerializer):
    """Employee inbox: everything is read-only except the follow-up status."""

    customer_name = serializers.CharField(source='customer.name', read_only=True)
    customer_phone = serializers.CharField(source='customer.phone', read_only=True)
    property_title = serializers.CharField(source='property.title', read_only=True)

    class Meta:
        model = Inquiry
        fields = [
            'id', 'customer_name', 'customer_phone', 'property', 'property_title',
            'message', 'status', 'created_at',
        ]
        read_only_fields = ['property', 'message', 'created_at']


class PropertyRequestSerializer(serializers.ModelSerializer):
    customer = CustomerSerializer(read_only=True)
    assigned_to_name = serializers.SerializerMethodField()

    def get_assigned_to_name(self, obj):
        return staff_display_name(obj.assigned_to)

    class Meta:
        model = PropertyRequest
        fields = [
            'id', 'request_type', 'property_type', 'external_id', 'title', 'customer',
            'property_category', 'purpose', 'area', 'region', 'city', 'district',
            'is_agency_request', 'price_display', 'min_price', 'max_price',
            'created_at', 'requested_at', 'is_serious', 'link', 'assigned_to', 'assigned_to_name', 'is_active',
        ]


class _ValidatedPhoneMixin:
    def validate_customer_phone(self, value):
        return validated_phone(value)


class PropertyRequestCreateSerializer(_ValidatedPhoneMixin, serializers.ModelSerializer):
    """Public "request a property" form — mirrors the old PropertyRequestForm:
    resolves/creates a Customer by phone, and never asks the public submitter
    for `purpose` (only `request_type`), matching existing behavior."""

    customer_name = serializers.CharField(max_length=100, write_only=True)
    customer_phone = serializers.CharField(max_length=30, write_only=True)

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
        # Matching compares purpose, and the public form only sends request_type.
        validated_data['purpose'] = validated_data.get('request_type', '')
        return PropertyRequest.objects.create(**validated_data)


class EmployeePropertyRequestCreateSerializer(_ValidatedPhoneMixin, serializers.Serializer):
    """Employee "add request" form — preserves the Arabic بيع/إيجار purpose-parsing
    logic from the old add_request view verbatim."""

    customer_name = serializers.CharField(max_length=200)
    customer_phone = serializers.CharField(max_length=30)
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


def validated_images(images, already_there=0):
    if already_there + len(images) > MAX_IMAGES_PER_PROPERTY:
        raise serializers.ValidationError(f'الحد الأقصى {MAX_IMAGES_PER_PROPERTY} صورة للعقار الواحد.')
    for image in images:
        if image.size > MAX_IMAGE_BYTES:
            raise serializers.ValidationError(
                f'حجم الصورة "{image.name}" أكبر من {MAX_IMAGE_BYTES // (1024 * 1024)} ميجا.'
            )
        # ImageField already opened it with Pillow, so this is the real format, not the file's name.
        if image.image.format not in ALLOWED_IMAGE_FORMATS:
            raise serializers.ValidationError(f'نوع الصورة "{image.name}" غير مدعوم. استخدم JPG أو PNG أو WEBP.')
    return images


class PropertyImagesUploadSerializer(serializers.Serializer):
    images = serializers.ListField(child=serializers.ImageField(), allow_empty=False)

    def validate_images(self, images):
        return validated_images(images, already_there=self.context['property'].images.count())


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

    def validate_images(self, images):
        return validated_images(images)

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
    property_images = serializers.SerializerMethodField()
    price_fit = serializers.SerializerMethodField()
    area_fit = serializers.SerializerMethodField()

    class Meta:
        model = PropertyMatch
        fields = [
            'id', 'request', 'property', 'match_score', 'price_fit', 'area_fit',
            'is_sent_to_customer', 'is_handled', 'created_at', 'whatsapp_link', 'property_images',
        ]

    def get_property_images(self, obj):
        # all(), so it uses the images the view already loaded.
        images = sorted(obj.property.images.all(), key=lambda image: image.pk)
        return PropertyImageSerializer(images, many=True, context=self.context).data

    def get_price_fit(self, obj):
        return describe_match(obj.request, obj.property)[0]

    def get_area_fit(self, obj):
        return describe_match(obj.request, obj.property)[1]

    def get_whatsapp_link(self, obj):
        try:
            return obj.generate_whatsapp_link()
        except Exception:
            return None


def _staff_field():
    return serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_staff=True, is_active=True), required=False, allow_null=True,
    )


class EmployeePropertyUpdateSerializer(serializers.ModelSerializer):
    manager = _staff_field()

    # Who handles a listing and whether it's the agency's are never set by a source.
    NOT_FROM_SOURCE = {'manager', 'is_agency_property'}

    def validate_advertiser_phone(self, value):
        return validated_phone(value) if value else value

    def validate_agent_phone(self, value):
        return validated_phone(value) if value else value

    def update(self, instance, validated_data):
        changed = {
            field for field, value in validated_data.items()
            if getattr(instance, field) != value and field not in self.NOT_FROM_SOURCE
        }
        if instance.external_id and changed:
            instance.staff_edited_fields = sorted({*instance.staff_edited_fields, *changed})
        return super().update(instance, validated_data)

    class Meta:
        model = Property
        fields = [
            'title', 'description', 'purpose', 'property_type', 'property_category',
            'region', 'city', 'district', 'street', 'price_display', 'area',
            'rooms', 'bathrooms', 'livings', 'age', 'features', 'license_number',
            'is_agency_property', 'manager',
            'advertiser_name', 'advertiser_phone', 'agent_name', 'agent_phone',
        ]


class EmployeeRequestUpdateSerializer(serializers.ModelSerializer):
    assigned_to = _staff_field()

    class Meta:
        model = PropertyRequest
        fields = [
            'purpose', 'property_type', 'property_category', 'region', 'city', 'district',
            'area', 'min_price', 'max_price', 'assigned_to',
        ]
        extra_kwargs = {
            'purpose': {'required': False}, 'property_type': {'required': False},
            'property_category': {'required': False, 'allow_blank': True},
            'region': {'required': False, 'allow_blank': True},
            'city': {'required': False}, 'district': {'required': False},
        }


class EmployeeCustomerUpdateSerializer(serializers.ModelSerializer):
    """Lets an employee add the number of a customer whose source hides it."""

    phone = serializers.CharField(max_length=30, required=False, allow_blank=True, allow_null=True)

    class Meta:
        model = Customer
        fields = ['id', 'name', 'phone', 'email', 'customer_type']

    def validate_phone(self, value):
        if not value:
            return None
        phone = validated_phone(value)
        if Customer.objects.filter(phone=phone).exclude(pk=self.instance.pk).exists():
            raise serializers.ValidationError('هذا الرقم مسجل لعميل آخر.')
        return phone


class PropertyMatchStatusSerializer(serializers.ModelSerializer):
    class Meta:
        model = PropertyMatch
        fields = ['id', 'is_handled', 'is_sent_to_customer']


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Adds is_staff/username to the login response so the frontend can route
    staff -> /employee vs regular users -> / , replicating the old login_view redirect."""

    default_error_messages = {'no_active_account': 'اسم المستخدم أو كلمة المرور غير صحيحة'}

    def validate(self, attrs):
        data = super().validate(attrs)
        data['username'] = self.user.username
        data['is_staff'] = self.user.is_staff
        return data


class SmartMatchRequestSerializer(PropertyRequestSerializer):
    total_matches = serializers.IntegerField(read_only=True)
    pending_matches = serializers.IntegerField(read_only=True)
    new_matches = serializers.IntegerField(read_only=True)

    class Meta(PropertyRequestSerializer.Meta):
        fields = PropertyRequestSerializer.Meta.fields + ['total_matches', 'pending_matches', 'new_matches', 'best_match_score']


class RegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['username', 'email', 'password']

    def validate(self, attrs):
        candidate = User(username=attrs.get('username', ''), email=attrs.get('email', ''))
        # The site is in Arabic, whatever language the rest of Django runs in.
        with translation.override('ar'):
            try:
                validate_password(attrs['password'], user=candidate)
            except DjangoValidationError as exc:
                raise serializers.ValidationError({'password': [str(message) for message in exc.messages]})
        return attrs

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
