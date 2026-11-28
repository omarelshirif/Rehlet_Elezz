import re

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Q
from django.utils import translation
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from listings.customers import PLACEHOLDER_NAMES, customer_for_phone
from listings.duplicates import source_name
from listings.market_prices import district_market_for, market_for
from listings.matcher import describe_match, rent_period_of
from listings.phones import normalize_phone
from listings.models import (
    REQUEST_TYPE_BY_PURPOSE,
    Customer,
    CustomerName,
    Inquiry,
    Property,
    PropertyImage,
    PropertyMatch,
    PropertyRequest,
    PropertyVideo,
)
from listings.videos import MAX_VIDEOS_PER_PROPERTY, video_problem

# 9+ digits, allowing spaces or hyphens between them. Prices don't trigger this
# because they're shorter and written with commas. The digits after a decimal point are
# left alone: they are a map position ("24.505848966966"), never a number to call.
PHONE_LIKE = re.compile(r"(?<!\d)(?<!\d\.)\+?\d(?:[\s\-]*\d){8,}")
# A link to a place on a map is kept whole: hiding part of it leaves a link that opens nothing.
MAP_LINK = re.compile(
    r"https?://(?:www\.)?(?:maps\.app\.goo\.gl|goo\.gl/maps|maps\.google\.[a-z.]+|google\.[a-z.]+/maps|maps\.apple\.com)\S*",
    re.IGNORECASE,
)
_PHONE_OR_MAP_LINK = re.compile(f"({MAP_LINK.pattern})|{PHONE_LIKE.pattern}", re.IGNORECASE)
HIDDEN_PHONE = "[رقم مخفي]"

MAX_IMAGES_PER_PROPERTY = 20
MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


class CustomerSerializer(serializers.ModelSerializer):
    requests_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Customer
        fields = ['id', 'external_id', 'name', 'phone', 'email', 'customer_type', 'identity', 'requests_count']


class PropertyImageSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PropertyImage
        fields = ['id', 'url']

    def get_url(self, obj):
        return media_url(obj.get_url(), self.context.get('request'))


class StaffPropertyImageSerializer(PropertyImageSerializer):
    """A photo as the employee's photo editor shows it: what the check for advertiser details
    did to it, and the file as it came, so a wrong call can be seen and undone."""

    original_url = serializers.SerializerMethodField()

    class Meta(PropertyImageSerializer.Meta):
        fields = ['id', 'url', 'clean_status', 'original_url']

    def get_original_url(self, obj):
        original = obj.image.url if obj.image and obj.image.name else obj.image_url or ''
        return media_url(original, self.context.get('request'))


def shown_images(listing):
    """A listing's photos in order, without the ones found to be adverts rather than photos.
    all(), not a new query: lists load the photos once for every listing."""
    return sorted(
        (image for image in listing.images.all() if image.clean_status != PropertyImage.ADVERT),
        key=lambda image: image.pk,
    )


class ShownImagesMixin:
    def get_images(self, obj):
        return PropertyImageSerializer(shown_images(obj), many=True, context=self.context).data


def media_url(url, request=None):
    """A stored file's address as the browser reaches it."""
    if url and url.startswith('/'):
        if settings.PUBLIC_MEDIA_ORIGIN:
            return settings.PUBLIC_MEDIA_ORIGIN + url
        if request is not None:
            return request.build_absolute_uri(url)
    return url


class PropertyVideoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = PropertyVideo
        fields = ['id', 'url']

    def get_url(self, obj):
        return media_url(obj.video.url if obj.video else '', self.context.get('request'))


class PropertyVideosUploadSerializer(serializers.Serializer):
    videos = serializers.ListField(child=serializers.FileField(), allow_empty=False)

    def validate_videos(self, videos):
        if self.context['property'].videos.count() + len(videos) > MAX_VIDEOS_PER_PROPERTY:
            raise serializers.ValidationError(f'الحد الأقصى {MAX_VIDEOS_PER_PROPERTY} فيديوهات للعقار الواحد.')
        for video in videos:
            head = video.read(16)
            video.seek(0)
            problem = video_problem(video.name, video.size, head)
            if problem:
                raise serializers.ValidationError(problem)
        return videos


class PropertySerializer(serializers.ModelSerializer):
    """Lighter serializer used for list endpoints."""

    main_image = serializers.SerializerMethodField()
    price_period = serializers.SerializerMethodField()
    has_video = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = [
            'id', 'title', 'property_type', 'property_category', 'purpose',
            'price_display', 'area', 'city', 'district', 'region',
            'rooms', 'bathrooms', 'is_agency_property', 'created_at', 'listed_at', 'main_image', 'is_active',
            'price_period', 'listing_kind', 'commission_share', 'has_video',
        ]

    def get_price_period(self, obj):
        return rent_period_of(obj)

    def get_has_video(self, obj):
        # Known only where the list worked it out for every listing at once: the visitors' lists.
        return getattr(obj, 'has_video', False)

    def get_main_image(self, obj):
        images = shown_images(obj)
        if not images:
            return None
        return PropertyImageSerializer(images[0], context=self.context).data.get('url')


class PropertyDetailSerializer(ShownImagesMixin, serializers.ModelSerializer):
    images = serializers.SerializerMethodField()
    videos = PropertyVideoSerializer(many=True, read_only=True)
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
            'advertiser_name', 'advertiser_phone', 'link', 'created_at', 'listed_at', 'images', 'videos',
            'is_active', 'source_ended_at', 'price_period', 'manager', 'manager_name', 'staff_edited_fields',
            'listing_kind', 'commission_share',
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
    if not text:
        return text
    return _PHONE_OR_MAP_LINK.sub(lambda found: found.group(1) or HIDDEN_PHONE, text)


class EmployeePropertyDetailSerializer(PropertyDetailSerializer):
    """A listing as its employee page shows it, with its price against the district's deals
    and what was read about the district's market."""

    market = serializers.SerializerMethodField()
    district_market = serializers.SerializerMethodField()
    editable_images = serializers.SerializerMethodField()
    source = serializers.SerializerMethodField()
    same_advert = serializers.SerializerMethodField()

    class Meta(PropertyDetailSerializer.Meta):
        fields = [
            *PropertyDetailSerializer.Meta.fields, 'market', 'district_market', 'editable_images',
            'source', 'duplicate_of', 'same_advert',
        ]

    def get_source(self, obj):
        return source_name(obj.external_id)

    def get_same_advert(self, obj):
        """The other listings that are this advert on another source: the one this repeats
        and the ones that repeat it or repeat the same one."""
        head = obj.duplicate_of_id or obj.pk
        others = (
            Property.objects.filter(Q(pk=head) | Q(duplicate_of_id=head)).exclude(pk=obj.pk)
            .order_by('id').values('id', 'external_id', 'link', 'is_active', 'duplicate_of_id')
        )
        return [
            {
                'id': row['id'], 'source': source_name(row['external_id']), 'link': row['link'],
                'is_active': row['is_active'], 'is_shown': row['duplicate_of_id'] is None,
            }
            for row in others
        ]

    def get_editable_images(self, obj):
        # Every photo, the hidden adverts too: this is where an employee brings one back.
        images = sorted(obj.images.all(), key=lambda image: image.pk)
        return StaffPropertyImageSerializer(images, many=True, context=self.context).data

    def get_market(self, obj):
        return market_for(obj)

    def get_district_market(self, obj):
        return district_market_for(obj)


class PublicPropertyDetailSerializer(ShownImagesMixin, serializers.ModelSerializer):
    """What anonymous visitors may see. This is a whitelist on purpose: owner and
    advertiser details, commission and the source link stay employee-only."""

    images = serializers.SerializerMethodField()
    videos = PropertyVideoSerializer(many=True, read_only=True)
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
            'created_at', 'listed_at', 'images', 'videos', 'contact_name', 'contact_phone', 'price_period',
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
        customer = customer_for_phone(phone, name, 'site')
        return Inquiry.objects.create(customer=customer, **validated_data)


class EmployeeInquirySerializer(serializers.ModelSerializer):
    """Employee inbox: everything is read-only except the follow-up status."""

    customer_name = serializers.CharField(source='customer.name', read_only=True)
    customer_phone = serializers.CharField(source='customer.phone', read_only=True)
    property_title = serializers.CharField(source='property.title', read_only=True)

    class Meta:
        model = Inquiry
        fields = [
            'id', 'customer', 'customer_name', 'customer_phone', 'property', 'property_title',
            'message', 'status', 'created_at',
        ]
        read_only_fields = ['customer', 'property', 'message', 'created_at']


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
            'staff_notes', 'customer_note', 'min_rooms', 'min_bathrooms', 'min_livings', 'prefers_new',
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
        customer = customer_for_phone(phone, name, 'site')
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
        customer = customer_for_phone(phone, name, 'staff')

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
    property_videos = serializers.SerializerMethodField()
    price_fit = serializers.SerializerMethodField()
    area_fit = serializers.SerializerMethodField()
    sent_by_name = serializers.SerializerMethodField()
    # The asking price against the district's real deals; employees only (see market_prices.py).
    market = serializers.SerializerMethodField()

    class Meta:
        model = PropertyMatch
        fields = [
            'id', 'request', 'property', 'match_score', 'price_fit', 'area_fit',
            'is_sent_to_customer', 'sent_at', 'sent_by_name',
            'is_handled', 'created_at', 'whatsapp_link', 'property_images', 'property_videos', 'market',
        ]

    def get_market(self, obj):
        return market_for(obj.property)

    def get_sent_by_name(self, obj):
        return staff_display_name(obj.sent_by)

    def get_property_images(self, obj):
        return PropertyImageSerializer(shown_images(obj.property), many=True, context=self.context).data

    def get_property_videos(self, obj):
        videos = sorted(obj.property.videos.all(), key=lambda video: video.pk)
        return PropertyVideoSerializer(videos, many=True, context=self.context).data

    def get_price_fit(self, obj):
        return describe_match(obj.request, obj.property)[0]

    def get_area_fit(self, obj):
        return describe_match(obj.request, obj.property)[1]

    def get_whatsapp_link(self, obj):
        try:
            return obj.generate_whatsapp_link()
        except Exception:
            return None


class PropertyRequestMatchSerializer(PropertyMatchSerializer):
    """One request that fits a listing, for the listing's own page: the request and how to reach
    the customer, without the listing repeated on every row."""

    property = None
    property_images = None
    property_videos = None
    market = None

    class Meta(PropertyMatchSerializer.Meta):
        fields = [
            'id', 'request', 'match_score', 'price_fit', 'area_fit',
            'is_sent_to_customer', 'sent_at', 'sent_by_name', 'is_handled', 'created_at', 'whatsapp_link',
        ]


def _staff_field():
    return serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_staff=True, is_active=True), required=False, allow_null=True,
    )


def _changed_fields(instance, validated_data, not_from_source):
    """The fields an employee really changed. An empty field sent back empty is not a change,
    whichever way each side writes "empty": marking it would stop the sync from ever filling it."""
    def same(old, new):
        return old == new or (old in (None, '') and new in (None, ''))

    return {
        field for field, value in validated_data.items()
        if field not in not_from_source and not same(getattr(instance, field), value)
    }


class EmployeePropertyUpdateSerializer(serializers.ModelSerializer):
    manager = _staff_field()

    # Who handles a listing and whether it's the agency's are never set by a source.
    NOT_FROM_SOURCE = {'manager', 'is_agency_property'}

    def validate_advertiser_phone(self, value):
        return validated_phone(value) if value else value

    def validate_agent_phone(self, value):
        return validated_phone(value) if value else value

    def update(self, instance, validated_data):
        changed = _changed_fields(instance, validated_data, self.NOT_FROM_SOURCE)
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
            'area', 'min_price', 'max_price', 'assigned_to', 'staff_notes',
            'min_rooms', 'min_bathrooms', 'min_livings',
        ]
        extra_kwargs = {
            'purpose': {'required': False}, 'property_type': {'required': False},
            'property_category': {'required': False, 'allow_blank': True},
            'region': {'required': False, 'allow_blank': True},
            'city': {'required': False}, 'district': {'required': False},
            'staff_notes': {'required': False, 'allow_blank': True},
        }

    # Who handles a request and what staff noted about it are never set by a source.
    NOT_FROM_SOURCE = {'assigned_to', 'staff_notes'}

    def update(self, instance, validated_data):
        changed = _changed_fields(instance, validated_data, self.NOT_FROM_SOURCE)
        if instance.external_id and changed:
            instance.staff_edited_fields = sorted({*instance.staff_edited_fields, *changed})
        # A title the sync wrote from the type and purpose follows them when they're corrected,
        # and so does "شراء / إيجار", which the lists show and filter by.
        old_title = f"مطلوب {instance.property_type} {instance.purpose}".strip()
        if 'property_type' in changed and 'property_category' not in changed:
            # The lists show the category first: one left from the old type would hide the new type.
            validated_data['property_category'] = ''
        if 'purpose' in changed:
            validated_data['request_type'] = REQUEST_TYPE_BY_PURPOSE.get(
                validated_data['purpose'], instance.request_type,
            )
        updated = super().update(instance, validated_data)
        new_title = f"مطلوب {updated.property_type} {updated.purpose}".strip()
        if updated.title == old_title and new_title != old_title:
            updated.title = new_title
            updated.save()
        return updated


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
        other = Customer.objects.filter(phone=phone).exclude(pk=self.instance.pk).first()
        if other:
            raise serializers.ValidationError(f'هذا الرقم مسجل لعميل آخر: {other.name}.')
        return phone

    def update(self, instance, validated_data):
        old_name = instance.name
        customer = super().update(instance, validated_data)
        if customer.name != old_name:
            # The name it had stays on the customer's page; the new one is no longer "another" name.
            customer.names.filter(name=customer.name).delete()
            if old_name.strip() not in PLACEHOLDER_NAMES:
                CustomerName.objects.get_or_create(customer=customer, name=old_name, defaults={'source': 'renamed'})
        return customer


class CustomerNameSerializer(serializers.ModelSerializer):
    source_label = serializers.CharField(source='get_source_display', read_only=True)

    class Meta:
        model = CustomerName
        fields = ['id', 'name', 'source', 'source_label', 'first_seen_at', 'last_seen_at']


class CustomerRequestSerializer(serializers.ModelSerializer):
    """One of the customer's requests on their page, with how far the work on it went."""

    assigned_to_name = serializers.SerializerMethodField()
    sent_matches = serializers.IntegerField(read_only=True)

    class Meta:
        model = PropertyRequest
        fields = [
            'id', 'title', 'request_type', 'property_type', 'property_category', 'purpose', 'area',
            'city', 'district', 'price_display', 'created_at', 'requested_at', 'is_serious', 'link',
            'is_agency_request', 'is_active', 'hidden_by_staff', 'source_ended_at',
            'assigned_to_name', 'staff_notes', 'visible_matches', 'sent_matches',
        ]

    def get_assigned_to_name(self, obj):
        return staff_display_name(obj.assigned_to)


class CustomerSentMatchSerializer(serializers.ModelSerializer):
    """A listing that was sent to the customer, and for which of their requests."""

    property_title = serializers.CharField(source='property.title', read_only=True)
    property_price = serializers.CharField(source='property.price_display', read_only=True)
    property_district = serializers.CharField(source='property.district', read_only=True)
    sent_by_name = serializers.SerializerMethodField()

    class Meta:
        model = PropertyMatch
        fields = [
            'id', 'request', 'property', 'property_title', 'property_price', 'property_district',
            'match_score', 'sent_at', 'sent_by_name', 'is_handled',
        ]

    def get_sent_by_name(self, obj):
        return staff_display_name(obj.sent_by)


class CustomerFileSerializer(serializers.ModelSerializer):
    """Everything on file about one customer, for their own page."""

    customer_type_label = serializers.CharField(source='get_customer_type_display', read_only=True)
    other_names = CustomerNameSerializer(source='names', many=True, read_only=True)

    class Meta:
        model = Customer
        fields = [
            'id', 'external_id', 'name', 'phone', 'email', 'customer_type', 'customer_type_label', 'identity',
            'created_at', 'phone_pulled_at', 'other_names',
        ]

    def to_representation(self, customer):
        data = super().to_representation(customer)
        sent_count = Count('matches', filter=Q(matches__is_sent_to_customer=True))
        requests = list(
            customer.requests.select_related('assigned_to').annotate(sent_matches=sent_count)
            .order_by('-is_active', '-id')
        )
        offered = list(customer.properties.prefetch_related('images').order_by('-id'))
        purchased = list(customer.purchased_properties.prefetch_related('images').order_by('-id'))
        inquiries = list(customer.inquiries.select_related('customer', 'property').order_by('-created_at'))
        sent = list(
            PropertyMatch.objects.filter(request__customer=customer, is_sent_to_customer=True)
            .select_related('property', 'sent_by').order_by('-sent_at', '-id')
        )

        staff = {staff_display_name(item.assigned_to) for item in requests}
        staff |= {staff_display_name(match.sent_by) for match in sent}
        # The newest thing that happened with the customer, whichever kind it was.
        moments = [customer.created_at, customer.phone_pulled_at]
        moments += [item.requested_at or item.created_at for item in requests]
        moments += [item.listed_at or item.created_at for item in offered]
        moments += [item.created_at for item in inquiries]
        moments += [match.sent_at for match in sent]
        last_activity = max((moment for moment in moments if moment), default=None)

        data.update({
            'requests': CustomerRequestSerializer(requests, many=True).data,
            'offered_properties': PropertySerializer(offered, many=True, context=self.context).data,
            'purchased_properties': PropertySerializer(purchased, many=True, context=self.context).data,
            'inquiries': EmployeeInquirySerializer(inquiries, many=True).data,
            'sent_matches': CustomerSentMatchSerializer(sent, many=True).data,
            'staff_names': sorted(name for name in staff if name),
            'last_activity_at': serializers.DateTimeField().to_representation(last_activity) if last_activity else None,
            'counts': {
                'requests': len(requests),
                'active_requests': sum(1 for item in requests if item.is_active),
                'offered_properties': len(offered),
                'purchased_properties': len(purchased),
                'inquiries': len(inquiries),
                'sent_matches': len(sent),
                'open_matches': sum(item.visible_matches for item in requests if item.is_active),
            },
        })
        return data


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
    sent_matches = serializers.IntegerField(read_only=True)
    our_matches = serializers.IntegerField(read_only=True)
    customer_requests = serializers.IntegerField(read_only=True)

    class Meta(PropertyRequestSerializer.Meta):
        fields = PropertyRequestSerializer.Meta.fields + [
            'total_matches', 'pending_matches', 'new_matches', 'best_match_score', 'sent_matches', 'our_matches',
            'customer_requests',
        ]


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
