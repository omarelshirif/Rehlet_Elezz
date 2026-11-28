from django.db import models
from django.db.models import Q
from django.contrib.auth.models import User
from django.utils import timezone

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
    """The amount a price like "1,300,000" states, for the lists to filter and sort by.
    Unpriced listings ("0", text) have none. Read by the matcher's own reader, so a price the
    matching compares ("1.5 مليون") is one the lists can filter by too."""
    from .matcher import read_price  # the matcher reads this module's models

    amount = read_price(price_display)
    return int(amount) if amount else None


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
    # What the customer signed up on DealApp as; empty until the source says (and for our own customers).
    SEEKER, OWNER, BROKER = 'seeker', 'owner', 'broker'
    IDENTITIES = [(SEEKER, 'باحث عن عقار'), (OWNER, 'مالك عقار'), (BROKER, 'وسيط عقاري')]
    identity       = models.CharField(max_length=10, choices=IDENTITIES, blank=True, default='', db_index=True, editable=False, verbose_name="هوية العميل")
    # Empty for a customer with nothing on file from before this was recorded.
    created_at     = models.DateTimeField(auto_now_add=True, null=True, db_index=True)
    # When a source was last asked for the number, whether or not one came back: DealApp
    # records the ask either way, so its daily limit counts these (phones.pulled_today).
    phone_pulled_at = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)
    # The customer this account turned out to be: its number is on file under another source's
    # account. The two can't be folded into one (each source's sync looks its own account up
    # again), so this one stays and is reached on the other's number.
    same_as        = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True, related_name='other_accounts', editable=False,
    )

    @property
    def reachable_phone(self):
        """The number to reach the customer on: their own, or the one on file under the
        other source's account that is the same person."""
        if self.phone or not self.same_as_id:
            return self.phone
        return self.same_as.phone

    def save(self, *args, **kwargs):
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class CustomerName(models.Model):
    """Another name the same customer came with. The number is who the customer is, so a
    different name on the same number is written here instead of making a second customer."""
    SOURCES = [
        ('dealapp', 'ديل أب'),
        ('site', 'الموقع'),
        ('staff', 'موظف'),
        ('whatsapp', 'واتساب'),
        ('listing', 'إعلان عقار'),
        ('renamed', 'الاسم قبل تعديله'),
        ('merge', 'عميل اندمج معه لنفس الرقم'),
    ]
    customer      = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='names')
    name          = models.CharField(max_length=200)
    source        = models.CharField(max_length=10, choices=SOURCES, blank=True, default='')
    first_seen_at = models.DateTimeField(default=timezone.now)
    last_seen_at  = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['customer', 'name'], name='one_row_per_customer_name')]
        ordering = ['-last_seen_at', '-id']

    def __str__(self):
        return f"{self.name} ({self.customer_id})"


class Property(models.Model):
    external_id    = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name="معرف الإعلان")
    is_agency_property = models.BooleanField(default=False, verbose_name="عقار خاص بالوكالة")
    # Ours because its owner accepted this account's marketing proposal on DealApp. It stops
    # being ours when that proposal ends or the listing leaves DealApp's owners' list.
    owner_accepted = models.BooleanField(default=False, db_default=False, editable=False)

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

    # Where the listing came from on DealApp: a public ad, an owner asking for their property to be
    # marketed, or a broker offering a share of the commission to whoever sells it.
    AD, OWNER, BROKER = "ad", "owner", "broker"
    LISTING_KINDS = [(AD, "إعلان"), (OWNER, "عقار مالك"), (BROKER, "عقار وسيط")]
    listing_kind = models.CharField(max_length=10, choices=LISTING_KINDS, default=AD, db_index=True)
    # For a broker's listing: the share of the commission they give whoever closes the deal, in percent.
    commission_share = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="نسبتنا من السعي %")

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
    # The same advert on another source, when this listing repeats it (listings/duplicates.py):
    # a repeat is left out of what visitors see, of the matches and of the asking averages.
    duplicate_of = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True, related_name='duplicates', editable=False,
    )

    # Kept in step automatically, so lists can filter and sort without parsing or counting.
    price_value = models.BigIntegerField(null=True, blank=True, db_index=True, editable=False)
    image_count = models.PositiveIntegerField(default=0, editable=False)
    # How many of those photos are hidden: found to be adverts, or never read by the check
    # (PropertyImage.NOT_SHOWN, listings/image_cleaning.py).
    advert_image_count = models.PositiveIntegerField(default=0, db_default=0, editable=False)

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
            # "New in the last day" for each kind of listing, counted for the navigation badges
            # every minute. With the kind first: an index on the date alone is passed over for
            # the one on the kind, which reads every listing of the kind (measured).
            models.Index(fields=['listing_kind', 'created_at'], name='property_kind_created'),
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
    # A customer who has requests can't be deleted from under them (merge_customers moves them first).
    customer       = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='requests')
    property_category = models.CharField(max_length=50, verbose_name="تصنيف العقار")
    property_type  = models.CharField(max_length=100, verbose_name="نوع العقار المطلوب")
    purpose        = models.CharField(max_length=50, verbose_name="الغرض (شراء/إيجار)")
    area           = models.CharField(max_length=100, null=True, blank=True, verbose_name="المساحة المطلوبة")
    # Empty until whoever saves the request says, or works it out from the city (sync_city.region_of).
    region = models.CharField(max_length=100, verbose_name="المنطقة", default="")
    city = models.CharField(max_length=100, verbose_name="المدينة")    
    district = models.TextField(verbose_name="الأحياء المطلوبة")
    is_agency_request = models.BooleanField(default=True, verbose_name="طلب خاص بالوكالة")
    price_display  = models.CharField(max_length=100, null=True, blank=True, verbose_name="عرض السعر (نص)")
    min_price      = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    max_price      = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    created_at     = models.DateTimeField(auto_now_add=True)
    # When the customer asked: DealApp's own date for synced requests, the day it was added otherwise.
    requested_at   = models.DateTimeField(null=True, blank=True, editable=False, verbose_name="تاريخ الطلب")
    # When DealApp was asked for the customer's number through this request and had none to give
    # (the customer takes chat only, the request is closed, or the number is someone else's):
    # the hourly pass doesn't ask about it again.
    phone_asked_at = models.DateTimeField(null=True, blank=True, editable=False)
    # DealApp marks some requests as serious; ours and the site's never are.
    is_serious     = models.BooleanField(default=False, editable=False, verbose_name="طلب جاد")
    link           = models.URLField(null=True, blank=True, verbose_name="رابط الطلب الأصلي")
    # What the customer wrote with the request at its source.
    customer_note  = models.TextField(blank=True, default="", verbose_name="ملاحظة العميل")
    # The least the customer wants, from their note or from the staff; empty when nobody said.
    min_rooms      = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="أقل عدد غرف")
    min_bathrooms  = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="أقل عدد دورات مياه")
    min_livings    = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name="أقل عدد صالات")
    # DealApp asks whether a new property is preferred; empty when the source didn't say.
    prefers_new    = models.BooleanField(null=True, blank=True, verbose_name="يفضل عقارًا جديدًا")
    # What the staff learned talking to the customer; only staff see it, and no sync touches it.
    staff_notes    = models.TextField(blank=True, default="", verbose_name="ملاحظات الموظفين")
    matched_at     = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)
    assigned_to    = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_requests', verbose_name="الموظف المسؤول")

    # What an employee changed on a synced request, so the next sync leaves it alone.
    staff_edited_fields = models.JSONField(default=list, blank=True, editable=False)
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
    # The same three, counting only owners' listings and only brokers' listings, for their own lists.
    owner_latest_match_at  = models.DateTimeField(null=True, blank=True, editable=False)
    owner_best_match_score = models.IntegerField(default=0, editable=False)
    owner_matches          = models.IntegerField(default=0, editable=False)
    broker_latest_match_at  = models.DateTimeField(null=True, blank=True, editable=False)
    broker_best_match_score = models.IntegerField(default=0, editable=False)
    broker_matches          = models.IntegerField(default=0, editable=False)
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
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and self.staff_edited_fields:
            # Sync saves name the fields it changes; what an employee corrected stays as they left it.
            kept = set(self.staff_edited_fields)
            if kept & {"min_price", "max_price"}:
                kept.add("price_display")
            if kept & {"property_type", "purpose"}:
                kept |= {"title", "request_type"}
            kwargs["update_fields"] = set(update_fields) - kept
        super().save(*args, **kwargs)

    def __str__(self):
        return f"طلب {self.property_type} من {self.customer.name}"


class PropertyImage(models.Model):
    property  = models.ForeignKey(Property, related_name='images', on_delete=models.CASCADE)
    image     = models.ImageField(upload_to='properties/images/', null=True, blank=True)
    image_url = models.URLField(max_length=500, null=True, blank=True)

    # What the check for an advertiser's name, number or logo on the photo found
    # (listings/image_cleaning.py). `image` is always the file as it came.
    UNCHECKED, CLEAN, CLEANED, ADVERT, KEPT, UNREADABLE = "", "clean", "cleaned", "ad", "kept", "failed"
    CLEAN_STATUSES = [
        (UNCHECKED, "لم تُفحص"),
        (CLEAN, "لا شيء عليها"),
        (CLEANED, "أُزيلت بيانات المعلن"),
        (ADVERT, "إعلان مخفي"),
        (KEPT, "الموظف اختار الأصل"),
        (UNREADABLE, "تعذرت قراءتها"),
    ]
    # What is neither shown nor sent: an advert, and a photo the check could not read, since
    # nobody knows what is written on it. An employee brings either back from the photo editor.
    NOT_SHOWN = (ADVERT, UNREADABLE)
    cleaned_image = models.ImageField(upload_to='properties/cleaned/', null=True, blank=True)
    clean_status = models.CharField(
        max_length=10, blank=True, default=UNCHECKED, db_default=UNCHECKED, choices=CLEAN_STATUSES, db_index=True,
    )

    def shown_file(self):
        """The file to show and to send: the cleaned copy when there is one."""
        if self.clean_status == self.CLEANED and self.cleaned_image and self.cleaned_image.name:
            return self.cleaned_image
        return self.image

    def get_url(self):
        # ✅ التحقق من image.name يمنع الـ ValueError
        shown = self.shown_file()
        if shown and shown.name:
            return shown.url
        return self.image_url or ""

    def __str__(self):
        return f"صورة لـ {self.property.title}"


class PropertyVideo(models.Model):
    """A video of the listing, to send the customer with its photos."""
    property   = models.ForeignKey(Property, related_name='videos', on_delete=models.CASCADE)
    video      = models.FileField(upload_to='properties/videos/')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"فيديو لـ {self.property.title}"


class Inquiry(models.Model):
    customer   = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name='inquiries')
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
    # Who told the platform the message went out, and when; empty for sends from before this was kept.
    sent_at              = models.DateTimeField(null=True, blank=True, editable=False)
    sent_by              = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='+', editable=False)

    class Meta:
        unique_together = ('request', 'property')
        verbose_name = "تطابق عقاري"
        verbose_name_plural = "المطابقات العقارية"
        indexes = [
            # Only the few matches that were sent, by request: "was anything sent for this
            # request" otherwise reads every one of the request's matches, a million rows in all.
            models.Index(fields=['request'], condition=Q(is_sent_to_customer=True), name='match_sent_to_customer'),
        ]

    def __str__(self):
        return f"تطابق: {self.property.title} لـ {self.request.customer.name}"

    def generate_whatsapp_link(self):
        from .whatsapp import message_for, send_link

        return send_link(self.request.customer.reachable_phone, message_for(self.request, [self.property]))


class SyncState(models.Model):
    """What one sync task is doing and how its last run ended, for the sync panel."""

    IDLE, RUNNING, SUCCESS, FAILED = "idle", "running", "success", "failed"

    task              = models.CharField(max_length=20, unique=True)
    status            = models.CharField(max_length=10, default=IDLE)
    last_started_at   = models.DateTimeField(null=True, blank=True)
    last_finished_at  = models.DateTimeField(null=True, blank=True)
    last_success_at   = models.DateTimeField(null=True, blank=True)
    last_message      = models.TextField(blank=True)

    def __str__(self):
        return f"{self.task}: {self.status}"


class SourceKey(models.Model):
    """The account key a source needs, pasted on the sync page and never shown again."""

    source     = models.CharField(max_length=20, unique=True)
    # Empty when only a refusal is recorded against the key that came from the environment.
    value      = models.TextField(blank=True, default="")
    saved_at   = models.DateTimeField(null=True, blank=True)
    # When the source last refused the key in use; cleared when a new one is saved.
    refused_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.source


class HarajContactPress(models.Model):
    """One press of a Haraj post's contact button from the platform's window. Haraj records
    each press on the signed-in account, so they are counted against a daily limit and a post
    is not pressed again by itself."""

    external_id = models.CharField(max_length=100, unique=True)
    asked_at    = models.DateTimeField(db_index=True)
    found       = models.BooleanField(default=False)

    def __str__(self):
        return self.external_id


class SyncCity(models.Model):
    """A city DealApp or Aqar lists, under each source's own id, and whether the syncs pull it."""

    name        = models.CharField(max_length=100, unique=True)
    dealapp_id  = models.CharField(max_length=24, blank=True)
    aqar_id     = models.PositiveIntegerField(null=True, blank=True)
    is_selected = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class SyncProgress(models.Model):
    """How far one sync task got in one city, so runs resume instead of starting over
    and a city added later starts from its own beginning."""

    task              = models.CharField(max_length=20)
    city              = models.ForeignKey(SyncCity, on_delete=models.CASCADE, related_name="progress")
    checkpoint        = models.DateTimeField(null=True, blank=True, help_text="Everything new up to here is synced")
    full_scan_cursor  = models.DateTimeField(null=True, blank=True, help_text="How far back the running 30-day scan got")
    last_full_scan_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["task", "city"], name="one_progress_per_task_and_city")]

    def __str__(self):
        return f"{self.task} / {self.city}"


class DistrictQuarterPrice(models.Model):
    """What the Real Estate General Authority's indicators platform publishes for one
    district, one kind of unit and one quarter: how many sale deals and the average price of
    a square metre in them (see rega.py)."""

    # Under the chosen city's own spelling, the one listings carry.
    city              = models.CharField(max_length=100)
    district          = models.CharField(max_length=100)
    # The Authority's own name for the kind of unit (see rega.UNIT_TYPES).
    unit_type         = models.CharField(max_length=30)
    year              = models.PositiveSmallIntegerField()
    quarter           = models.PositiveSmallIntegerField()
    deals             = models.PositiveIntegerField(default=0)
    average_per_metre = models.FloatField(default=0)
    total_price       = models.FloatField(default=0)
    total_area        = models.FloatField(default=0)
    fetched_at        = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["city", "district", "unit_type", "year", "quarter"], name="one_price_per_district_unit_and_quarter",
            ),
        ]

    def __str__(self):
        return f"{self.city} - {self.district} - {self.unit_type} - {self.year} Q{self.quarter}"


class CityIndicator(models.Model):
    """One figure the Authority's indicators platform publishes about a city as a whole for
    one period: its average sale price per metre for a kind of unit, a rental price index,
    the rent-to-income ratio (see rega.city_indicators for the keys)."""

    city       = models.CharField(max_length=100)
    key        = models.CharField(max_length=80)
    label      = models.CharField(max_length=150, blank=True, default="")
    # "2026-Q3" for a quarter, "2026-09" for a month: both sort as text.
    period     = models.CharField(max_length=8)
    value      = models.FloatField()
    # In percent from the period before, where the platform gives it.
    change     = models.FloatField(null=True, blank=True)
    # The deals a sale average rests on.
    count      = models.PositiveIntegerField(null=True, blank=True)
    fetched_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["city", "key", "period"], name="one_city_indicator_per_period"),
        ]

    def __str__(self):
        return f"{self.city} - {self.key} - {self.period}"


class DistrictRent(models.Model):
    """What the Ejar network's documented contracts say about one kind of home in one
    district over a year: how many contracts and the average rent for a year. It comes from
    the Authority's detailed rent indicator, a service behind the owner's own login, so it is
    read through his browser while he is signed in and brought in with the
    import_district_rents command; nothing pulls it on its own."""

    # Under the chosen city's own spelling, the one listings carry.
    city           = models.CharField(max_length=100)
    district       = models.CharField(max_length=100)
    # The service's own name for the kind of home (see market_prices.RENT_KIND_LABELS).
    unit_type      = models.CharField(max_length=30)
    contracts      = models.PositiveIntegerField(default=0)
    average_yearly = models.FloatField(default=0)
    # The year the contracts were made in, first and last month: "2025-11", "2026-10".
    period_from    = models.CharField(max_length=7)
    period_to      = models.CharField(max_length=7)
    fetched_at     = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["city", "district", "unit_type"], name="one_rent_per_district_and_unit"),
        ]

    def __str__(self):
        return f"{self.city} - {self.district} - {self.unit_type}"


class DistrictSupply(models.Model):
    """How many licensed adverts are up in one district, by the Authority's supply service:
    every advert on the market, not only this platform's. Read through the owner's browser
    while he is signed in and brought in with import_district_market, like DistrictRent."""

    city          = models.CharField(max_length=100)
    district      = models.CharField(max_length=100)
    # Counted from the service's pages of ten, so within ten of the true figure.
    active_ads    = models.PositiveIntegerField(default=0)
    # The kind of unit most advertised there, in the service's own word.
    top_unit_type = models.CharField(max_length=30, blank=True, default="")
    fetched_at    = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["city", "district"], name="one_supply_per_district")]

    def __str__(self):
        return f"{self.city} - {self.district}"


class DistrictDeal(models.Model):
    """One of a district's newest recorded sale deals, as the Authority's deals service lists
    it (its figures are rounded the way the service shows them). Read through the owner's
    browser while he is signed in and brought in with import_district_market."""

    city       = models.CharField(max_length=100)
    district   = models.CharField(max_length=100)
    unit_type  = models.CharField(max_length=30)
    value      = models.FloatField()
    per_metre  = models.FloatField()
    area       = models.FloatField()
    # The deal's place in the service's newest-first list for the district.
    position   = models.PositiveSmallIntegerField()
    fetched_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["city", "district", "position"], name="one_deal_per_district_and_place")]

    def __str__(self):
        return f"{self.city} - {self.district} - {self.position}"
