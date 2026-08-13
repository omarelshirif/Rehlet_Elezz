from django.db import models
from django.contrib.auth.models import User
import urllib.parse

class Customer(models.Model):
    CUSTOMER_TYPES = [
        ('owner', 'مالك'),
        ('buyer', 'مشتري محتمل'),
        ('tenant', 'مستأجر محتمل'),
        ('agent', 'مكتب / مسوق'),
    ]
    external_id    = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name="معرف العميل الخارجي")
    name           = models.CharField(max_length=200)
    phone          = models.CharField(max_length=20, unique=True)
    email          = models.EmailField(null=True, blank=True)
    customer_type  = models.CharField(max_length=10, choices=CUSTOMER_TYPES, default='buyer')

    def __str__(self):
        return self.name


class Property(models.Model):
    external_id    = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name="معرف الإعلان")
    is_agency_property = models.BooleanField(default=False, verbose_name="عقار خاص برحلة العز")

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

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Properties'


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
    is_agency_request = models.BooleanField(default=True, verbose_name="طلب خاص برحلة العز")
    price_display  = models.CharField(max_length=100, null=True, blank=True, verbose_name="عرض السعر (نص)")
    min_price      = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    max_price      = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    created_at     = models.DateTimeField(auto_now_add=True)
    link           = models.URLField(null=True, blank=True, verbose_name="رابط الطلب الأصلي")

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

    class Meta:
        verbose_name_plural = "Inquiries (الاستفسارات)"


class PropertyMatch(models.Model):
    request              = models.ForeignKey(PropertyRequest, on_delete=models.CASCADE, related_name='matches')
    property             = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='matches')
    match_score          = models.IntegerField(default=0, verbose_name="نسبة التطابق")
    is_sent_to_customer  = models.BooleanField(default=False, verbose_name="تم الإرسال للعميل")
    created_at           = models.DateTimeField(auto_now_add=True)
    is_handled           = models.BooleanField(default=False, verbose_name="تم التواصل؟")

    class Meta:
        unique_together = ('request', 'property')
        verbose_name = "تطابق عقاري"
        verbose_name_plural = "المطابقات العقارية"

    def __str__(self):
        return f"تطابق: {self.property.title} لـ {self.request.customer.name}"

    def generate_whatsapp_link(self):
        from django.conf import settings

        property_url = f"{settings.FRONTEND_URL}/properties/{self.property.pk}"
        message = (
            f"أهلاً أستاذ {self.request.customer.name}،\n"
            f"بناءً على طلبك لـ ({self.request.property_type}) في {self.request.city}، "
            f"وصلنا للتو عرض مميز يطابق طلبك:\n\n"
            f"📍 العنوان: {self.property.address or 'غير محدد'}\n"
            f"💰 السعر: {self.property.price_display or 'غير محدد'} ر.س\n"  # ✅ حذفنا :,
            f"📏 المساحة: {self.property.area or 'غير محدد'} م²\n\n"
            f"يمكنك معاينة كافة التفاصيل والصور من هنا:\n"
            f"{property_url}\n\n"
            f"هل ترغب في تحديد موعد للمعاينة؟"
        )

        encoded_message = urllib.parse.quote(message)
        phone = self.request.customer.phone
        clean_phone = "".join(filter(str.isdigit, phone))

        if clean_phone.startswith('05'):
            clean_phone = '966' + clean_phone[1:]

        return f"https://wa.me/{clean_phone}?text={encoded_message}"