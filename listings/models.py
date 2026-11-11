from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
import urllib.parse

from .phones import normalize_phone


# The same type written two ways by different sources.
PROPERTY_TYPE_SPELLINGS = {"ارض": "أرض", "ستوديو": "استوديو"}


def canonical_property_type(value):
    first, _, rest = str(value or "").strip().partition(" ")
    first = PROPERTY_TYPE_SPELLINGS.get(first, first)
    return f"{first} {rest}" if rest else first


REQUEST_TYPE_BY_PURPOSE = {
    "للبيع": "شراء", "بيع": "شراء", "شراء": "شراء", "للشراء": "شراء",
    "للإيجار": "إيجار", "إيجار": "إيجار",
}


def budget_display(low, high):
    """A request's budget as text, e.g. "حتى 500,000 ريال"."""
    low_text, high_text = (f"{int(value):,}" if value else None for value in (low, high))
    if low_text and high_text:
        return f"{low_text} ريال" if low == high else f"{low_text} - {high_text} ريال"
    if high_text:
        return f"حتى {high_text} ريال"
    return f"من {low_text} ريال" if low_text else None


def parse_price_value(price_display):
    """The number in a price like "1,300,000". Unpriced listings ("0", text) have none."""
    digits = "".join(str(int(c)) if c.isdecimal() else c for c in str(price_display or "")).replace(",", "").strip()
    return int(digits) if digits.isdigit() and int(digits) > 0 else None

class Customer(models.Model):
    CUSTOMER_TYPES = [
        ('owner', 'مالك'),
        ('buyer', 'مشتري محتمل'),
        ('tenant', 'مستأجر محتمل'),
        ('agent', 'مكتب / مسوق'),
    ]
    external_id    = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name="معرف العميل الخارجي")
    name           = models.CharField(max_length=200)
    # Empty when the source hides the number, as DealApp does for its requests.
    phone          = models.CharField(max_length=20, unique=True, null=True, blank=True)
    email          = models.EmailField(null=True, blank=True)
    customer_type  = models.CharField(max_length=10, choices=CUSTOMER_TYPES, default='buyer')
    # Empty for a customer with nothing on file from before this was recorded.
    created_at     = models.DateTimeField(auto_now_add=True, null=True, db_index=True)

    def save(self, *args, **kwargs):
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Property(models.Model):
    external_id    = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name="معرف الإعلان")
    is_agency_property = models.BooleanField(default=False, verbose_name="عقار خاص بالوكالة")

    # البيانات الأساسية
    title          = models.CharField(max_length=200, verbose_name="العنوان")
    description    = models.TextField(null=True, blank=True, verbose_name="الوصف")
    property_type  = models.CharField(max_length=100, null=True, blank=True, verbose_name="نوع العقار")
    area           = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="المساحة")

    # السعر
    price_display  = models.CharField(max_length=100, null=True, blank=True, verbose_name="عرض السعر (نص)")
    commission     = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="العمولة")

    # الموقع
    address        = models.CharField(max_length=255, null=True, blank=True, verbose_name="العنوان التفصيلي")
    city           = models.CharField(max_length=100, null=True, blank=True, verbose_name="المدينة")
    district       = models.CharField(max_length=100, null=True, blank=True, verbose_name="الحي")
    street         = models.CharField(max_length=200, null=True, blank=True, verbose_name="الشارع")
    location_url   = models.URLField(null=True, blank=True)

    # المواصفات
    rooms          = models.IntegerField(null=True, blank=True, verbose_name="الغرف")
    bathrooms      = models.IntegerField(null=True, blank=True, verbose_name="الحمامات")
    livings        = models.IntegerField(null=True, blank=True, verbose_name="الصالات")
    floor          = models.CharField(max_length=50, null=True, blank=True, verbose_name="الطابق")
    features       = models.TextField(null=True, blank=True, verbose_name="المميزات")

    # التعاقد
    purpose        = models.CharField(max_length=100, null=True, blank=True, verbose_name="الغرض (بيع/إيجار)")
    rent_period    = models.CharField(max_length=10, blank=True, default="", verbose_name="مدة الإيجار (daily/monthly/annual)")
    license_number = models.CharField(max_length=100, null=True, blank=True, verbose_name="رقم الترخيص")
    plan_number    = models.CharField(max_length=100, null=True, blank=True, verbose_name="رقم المخطط")

    # العلاقات
    manager        = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='properties')
    owner          = models.ForeignKey('Customer', on_delete=models.SET_NULL, null=True, blank=True, related_name='properties')
    agent_name     = models.CharField(max_length=200, null=True, blank=True)
    agent_phone    = models.CharField(max_length=20, null=True, blank=True)
    final_customer = models.ForeignKey('Customer', on_delete=models.SET_NULL, null=True, blank=True, related_name='purchased_properties', verbose_name="المشتري النهائي")

    age               = models.CharField(max_length=50, null=True, blank=True, verbose_name="عمر العقار")
    property_category = models.CharField(max_length=100, null=True, blank=True, verbose_name="تصنيف العقار")
    street_width      = models.IntegerField(null=True, blank=True, verbose_name="عرض الشارع")
    facade            = models.CharField(max_length=100, null=True, blank=True, verbose_name="الواجهة")
    region            = models.CharField(max_length=100, null=True, blank=True, verbose_name="المنطقة")
    advertiser_type   = models.CharField(max_length=100, null=True, blank=True, verbose_name="نوع المعلن")
    status            = models.CharField(max_length=50, null=True, blank=True, verbose_name="حالة العرض")

    advertiser_name  = models.CharField(max_length=255, null=True, blank=True)
    advertiser_phone = models.CharField(max_length=50, null=True, blank=True)

    link           = models.URLField(max_length=500, null=True, blank=True, verbose_name="رابط الإعلان")
    created_at     = models.DateTimeField(auto_now_add=True)
    # When it was listed: the source's own date for synced listings, the day it was added for ours.
    # Empty for synced listings until a sync or the daily check brings the date.
    listed_at      = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="تاريخ الإعلان")
    matched_at     = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)

    # Whether the listing is still up at its source (see the check_listings command).
    is_active         = models.BooleanField(default=True, db_index=True, verbose_name="الإعلان ما زال متاحًا")
    source_checked_at = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)
    source_ended_at   = models.DateTimeField(null=True, blank=True, editable=False)
    # An employee removed it. Sync must not bring it back while it's still up at the source.
    hidden_by_staff   = models.BooleanField(default=False, db_index=True)
    # Fields an employee corrected by hand, which sync must leave alone from then on.
    staff_edited_fields = models.JSONField(default=list, blank=True, editable=False)

    # Kept in step automatically, so lists can filter and sort without parsing or counting.
    price_value = models.BigIntegerField(null=True, blank=True, db_index=True, editable=False)
    image_count = models.PositiveIntegerField(default=0, editable=False)

    def save(self, *args, **kwargs):
        if self.hidden_by_staff:
            self.is_active = False
        self.price_value = parse_price_value(self.price_display)
        self.property_type = canonical_property_type(self.property_type)
        # Some DealApp ads come with no title, which left an empty heading on the site.
        if not (self.title or "").strip():
            place = self.district or self.city
            self.title = " ".join(filter(None, (self.property_type, self.purpose))) + (f" في {place}" if place else "")
            self.title = self.title.strip() or "عقار"
        if self.listed_at is None and not self.external_id:
            self.listed_at = timezone.now()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            # Sync saves name the fields it changes; employee edits save everything.
            fields = set(update_fields) - set(self.staff_edited_fields)
            if "price_display" in fields:
                fields.add("price_value")
            kwargs["update_fields"] = fields
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Properties'
        indexes = [
            # The public list: what's up, from which source, photos first, newest first.
            models.Index(fields=['is_active', 'is_agency_property', '-image_count', '-id'], name='property_public_list'),
            models.Index(fields=['is_active', 'district'], name='property_active_district'),
            models.Index(fields=['is_active', 'property_type'], name='property_active_type'),
        ]


class PropertyRequest(models.Model):

    REQUEST_TYPE_CHOICES = [
        ('شراء', 'شراء'),
        ('إيجار', 'إيجار'),
    ]

    PROPERTY_TYPE_CHOICES = [
        ('أراضي', 'أراضي'),
        ('فلل وقصور', 'فلل وقصور'),
        ('شقق وغرف', 'شقق وغرف'),
        ('دور', 'دور'),
        ('عمائر وأبراج', 'عمائر وأبراج'),
        ('محلات ومعارض', 'محلات ومعارض'),
        ('شاليهات واستراحات', 'شاليهات واستراحات'),
        ('مزارع وأحواش', 'مزارع وأحواش'),
        ('تجارية وخدمية', 'تجارية وخدمية'),
        ('صناعية ولوجستية', 'صناعية ولوجستية'),
    ]

    request_type = models.CharField(max_length=20, choices=REQUEST_TYPE_CHOICES, verbose_name="نوع الطلب")
    property_type = models.CharField(max_length=50, choices=PROPERTY_TYPE_CHOICES, verbose_name="نوع العقار")
    external_id    = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name="معرف الطلب الخارجي")
    title          = models.CharField(max_length=255, null=True, blank=True, verbose_name="اسم الطلب")
    customer       = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='requests')
    property_category = models.CharField(max_length=50, verbose_name="تصنيف العقار")
    property_type  = models.CharField(max_length=100, verbose_name="نوع العقار المطلوب")
    purpose        = models.CharField(max_length=50, verbose_name="الغرض (شراء/إيجار)")
    area           = models.CharField(max_length=100, null=True, blank=True, verbose_name="المساحة المطلوبة")
    region = models.CharField(max_length=100, verbose_name="المنطقة", default="منطقة مكة المكرمة")
    city = models.CharField(max_length=100, verbose_name="المدينة")    
    district = models.TextField(verbose_name="الأحياء المطلوبة")
    is_agency_request = models.BooleanField(default=True, verbose_name="طلب خاص بالوكالة")
    price_display  = models.CharField(max_length=100, null=True, blank=True, verbose_name="عرض السعر (نص)")
    min_price      = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    max_price      = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    created_at     = models.DateTimeField(auto_now_add=True)
    # When the customer asked: DealApp's own date for synced requests, the day it was added otherwise.
    requested_at   = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="تاريخ الطلب")
    # DealApp marks some requests as serious; ours and the site's never are.
    is_serious     = models.BooleanField(default=False, editable=False, verbose_name="طلب جاد")
    link           = models.URLField(null=True, blank=True, verbose_name="رابط الطلب الأصلي")
    matched_at     = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)
    assigned_to    = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_requests', verbose_name="الموظف المسؤول")

    # Whether the request is still open at its source (see the check_listings command).
    is_active         = models.BooleanField(default=True, db_index=True)
    source_checked_at = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)
    source_ended_at   = models.DateTimeField(null=True, blank=True, editable=False)
    hidden_by_staff   = models.BooleanField(default=False, db_index=True)
    # When its newest visible match appeared, so the match list can sort without counting them all.
    latest_match_at   = models.DateTimeField(null=True, blank=True, editable=False)
    # Its best match nobody has contacted yet, or 0: the match list puts the highest first.
    best_match_score  = models.IntegerField(default=0, editable=False)
    # How many visible matches it has, kept here so the match list can filter and sort by it.
    visible_matches   = models.IntegerField(default=0, editable=False)
    # Set only when sent while signed in; that's what makes it show under the user's account.
    submitted_by      = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='submitted_requests', editable=False)

    class Meta:
        indexes = [models.Index(fields=['is_active', '-best_match_score', '-latest_match_at', '-id'], name='request_match_list')]

    def save(self, *args, **kwargs):
        if self.hidden_by_staff:
            self.is_active = False
        self.property_type = canonical_property_type(self.property_type)
        if not self.request_type:
            self.request_type = REQUEST_TYPE_BY_PURPOSE.get(self.purpose, "")
        self.price_display = budget_display(self.min_price, self.max_price) or self.price_display
        if self.requested_at is None and not self.external_id:
            self.requested_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"طلب {self.property_type} من {self.customer.name}"


class PropertyImage(models.Model):
    property  = models.ForeignKey(Property, related_name='images', on_delete=models.CASCADE)
    image     = models.ImageField(upload_to='properties/images/', null=True, blank=True)
    image_url = models.URLField(max_length=500, null=True, blank=True)

    def get_url(self):
        # ✅ التحقق من image.name يمنع الـ ValueError
        if self.image and self.image.name:
            return self.image.url
        return self.image_url or ""

    def __str__(self):
        return f"صورة لـ {self.property.title}"


class Inquiry(models.Model):
    customer   = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='inquiries')
    property   = models.ForeignKey('Property', on_delete=models.CASCADE, related_name='inquiries')
    message    = models.TextField(blank=True, help_text="ملاحظات العميل أو استفساره")
    status     = models.CharField(max_length=50, default='new', choices=[
        ('new',       'جديد'),
        ('contacted', 'تم التواصل'),
        ('visited',   'تمت المعاينة'),
        ('closed',    'تم البيع/الإيجار'),
    ])
    created_at = models.DateTimeField(auto_now_add=True)
    # Set only when sent while signed in; that's what makes it show under the user's account.
    submitted_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='submitted_inquiries', editable=False)

    class Meta:
        verbose_name_plural = "Inquiries (الاستفسارات)"


class Favorite(models.Model):
    user       = models.ForeignKey(User, on_delete=models.CASCADE, related_name='favorites')
    property   = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='favorited_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'property'], name='one_favorite_per_listing')]


class PropertyMatch(models.Model):
    request              = models.ForeignKey(PropertyRequest, on_delete=models.CASCADE, related_name='matches')
    property             = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='matches')
    match_score          = models.IntegerField(default=0, verbose_name="نسبة التطابق")
    is_sent_to_customer  = models.BooleanField(default=False, verbose_name="تم الإرسال للعميل")
    created_at           = models.DateTimeField(auto_now_add=True, db_index=True)
    is_handled           = models.BooleanField(default=False, verbose_name="تم التواصل؟")
    notified_at          = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)

    class Meta:
        unique_together = ('request', 'property')
        verbose_name = "تطابق عقاري"
        verbose_name_plural = "المطابقات العقارية"

    def __str__(self):
        return f"تطابق: {self.property.title} لـ {self.request.customer.name}"

    def generate_whatsapp_link(self):
        from django.conf import settings

        phone = self.request.customer.phone
        if not phone:
            return None

        from .matcher import rent_period_of

        period_note = {"daily": " يوميًا", "monthly": " شهريًا", "annual": " سنويًا"}.get(rent_period_of(self.property), "")
        prop = self.property
        price = prop.price_display
        price_text = f"{price} ر.س{period_note}" if price and price != "0" else "عند التواصل"
        area_text = f"{float(prop.area):,.2f}".rstrip("0").rstrip(".") + " م²" if prop.area else None
        # Only what's known, so a listing with no area doesn't say "غير محدد" to a customer.
        rows = "\n".join(
            f"{label}: {value}"
            for label, value in (
                ("🏠 نوع العقار", prop.property_type),
                ("🎯 الغرض", prop.purpose if prop.purpose != "غير محدد" else None),
                ("📍 الموقع", prop.address or " - ".join(filter(None, (prop.district, prop.city)))),
                ("📏 المساحة", area_text),
                ("🛏️ الغرف", prop.rooms),
                ("🚿 دورات المياه", prop.bathrooms),
                ("💰 السعر", price_text),
            )
            if value
        )
        # A customer can't open an address on this PC, so the link only goes out from a public site.
        host = urllib.parse.urlparse(settings.FRONTEND_URL).hostname or ""
        is_public = host not in ("localhost", "127.0.0.1", "::1")
        details = (
            f"يمكنك معاينة كافة التفاصيل والصور من هنا:\n"
            f"{settings.FRONTEND_URL}/properties/{prop.pk}\n\n"
        ) if is_public else ""
        # The same message for every customer: only the name and the listing's details change.
        message = (
            f"السلام عليكم ورحمة الله، {self.request.customer.name}\n\n"
            f"معك {settings.AGENCY_NAME}. بناءً على طلبك، وجدنا عقارًا مناسبًا لك:\n\n"
            f"{rows}\n\n"
            f"{details}"
            f"هل ترغب في معرفة المزيد أو تحديد موعد للمعاينة؟\n\n"
            # The mark keeps the + on the left inside right-to-left text.
            f"للتواصل: \u200e{settings.AGENCY_PHONE}"
        )

        encoded_message = urllib.parse.quote(message)
        # WhatsApp Web, so it goes out from the agency number signed in on this PC.
        return f"https://web.whatsapp.com/send?phone={phone.lstrip('+')}&text={encoded_message}"


class SyncState(models.Model):
    """Progress of one sync task, so runs resume instead of starting over."""

    IDLE, RUNNING, SUCCESS, FAILED = "idle", "running", "success", "failed"

    task              = models.CharField(max_length=20, unique=True)
    status            = models.CharField(max_length=10, default=IDLE)
    last_started_at   = models.DateTimeField(null=True, blank=True)
    last_finished_at  = models.DateTimeField(null=True, blank=True)
    last_success_at   = models.DateTimeField(null=True, blank=True)
    last_message      = models.TextField(blank=True)
    checkpoint        = models.DateTimeField(null=True, blank=True, help_text="Everything new up to here is synced")
    full_scan_cursor  = models.DateTimeField(null=True, blank=True, help_text="How far back the running 30-day scan got")
    last_full_scan_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.task}: {self.status}"
