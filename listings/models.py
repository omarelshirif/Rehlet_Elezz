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

    external_id = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name="معرف العميل الخارجي")
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=20, unique=True) # يفضل جعله unique لعدم تكرار العملاء
    email = models.EmailField(null=True, blank=True) # تم التعديل لتجنب الأخطاء عند السحب
    customer_type = models.CharField(max_length=10, choices=CUSTOMER_TYPES, default='buyer')

    def __str__(self):
        return self.name
    
class Property(models.Model):
    external_id = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name="معرف الإعلان")
    
    # البيانات الأساسية
    title = models.CharField(max_length=200, verbose_name="العنوان")
    description = models.TextField(null=True, blank=True, verbose_name="الوصف")
    price = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="السعر")
    commission = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="العمولة")
    area_sqm = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, verbose_name="المساحة")
    
    # الموقع
    address = models.CharField(max_length=255, null=True, blank=True, verbose_name="العنوان")
    city = models.CharField(max_length=100, null=True, blank=True, verbose_name="المدينة")
    district = models.CharField(max_length=100, null=True, blank=True, verbose_name="الحي")
    street = models.CharField(max_length=200, null=True, blank=True, verbose_name="الشارع")
    location_url = models.URLField(null=True, blank=True)
    
    # المواصفات
    rooms = models.IntegerField(null=True, blank=True, verbose_name="الغرف")
    bathrooms = models.IntegerField(null=True, blank=True, verbose_name="الحمامات")
    floor = models.CharField(max_length=50, null=True, blank=True, verbose_name="الطابق")
    
    # التعاقد
    contract_type = models.CharField(max_length=100, null=True, blank=True, verbose_name="نوع التعاقد")
    contract_date = models.DateField(null=True, blank=True)
    license_number = models.CharField(max_length=100, null=True, blank=True, verbose_name="رقم الترخيص")
    plan_number = models.CharField(max_length=100, null=True, blank=True, verbose_name="رقم المخطط")
    
    # العلاقات والأتمتة
    manager = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='properties')
    owner = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='properties')
    agent_name = models.CharField(max_length=200, null=True, blank=True)
    agent_phone = models.CharField(max_length=20, null=True, blank=True)
    final_customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='purchased_properties', verbose_name="المشتري النهائي")

    # الحقول التقنية (JSON ووسائط)
    property_details = models.JSONField(null=True, blank=True)
    advertised_platforms = models.TextField(null=True, blank=True)
    whatsapp_description = models.TextField(null=True, blank=True)
    property_video = models.FileField(upload_to='properties/videos/', null=True, blank=True)
    documents = models.FileField(upload_to='properties/documents/', null=True, blank=True)
    notes = models.TextField(null=True, blank=True)

    ad_link = models.URLField(max_length=500, null=True, blank=True)
    advertiser_name = models.CharField(max_length=255, null=True, blank=True)
    advertiser_phone = models.CharField(max_length=50, null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.title
    
    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Properties'


class PropertyRequest(models.Model):

    external_id = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name="معرف الطلب الخارجي")
    title = models.CharField(max_length=255, null=True, blank=True, verbose_name="اسم الطلب")
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='requests')
    property_type = models.CharField(max_length=100, verbose_name="نوع العقار المطلوب")
    purpose = models.CharField(max_length=50, verbose_name="الغرض (بيع/إيجار)")
    area = models.CharField(max_length=100, null=True, blank=True, verbose_name="المساحة المطلوبة")
    city = models.CharField(max_length=100)
    district = models.CharField(max_length=100, null=True, blank=True)
    price_display = models.CharField(max_length=100, null=True, blank=True, verbose_name="عرض السعر (نص)")
    min_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    max_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    link = models.URLField(null=True, blank=True, verbose_name="رابط الطلب الأصلي") 

    def __str__(self):
        return f"طلب {self.property_type} من {self.customer.name}"
    
class PropertyImage(models.Model):
    property = models.ForeignKey(Property, related_name='images', on_delete=models.CASCADE)
    image = models.ImageField(upload_to='properties/images/')

    def __str__(self):
        return f"صورة لـ {self.property.title}"
    
class Inquiry(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='inquiries')
    property = models.ForeignKey('Property', on_delete=models.CASCADE, related_name='inquiries')
    message = models.TextField(blank=True, help_text="ملاحظات العميل أو استفساره")
    status = models.CharField(max_length=50, default='new', choices=[
        ('new', 'جديد'),
        ('contacted', 'تم التواصل'),
        ('visited', 'تمت المعاينة'),
        ('closed', 'تم البيع/الإيجار'),
    ])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Inquiries (الاستفسارات)"


class PropertyMatch(models.Model):
    request = models.ForeignKey(PropertyRequest, on_delete=models.CASCADE, related_name='matches')
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='matches')
    match_score = models.IntegerField(default=0, verbose_name="نسبة التطابق")
    is_sent_to_customer = models.BooleanField(default=False, verbose_name="تم الإرسال للعميل")
    created_at = models.DateTimeField(auto_now_add=True)
    is_handled = models.BooleanField(default=False, verbose_name="تم التواصل؟")

    class Meta:
        unique_together = ('request', 'property')
        verbose_name = "تطابق عقاري"
        verbose_name_plural = "المطابقات العقارية"

    def __str__(self):
        return f"تطابق: {self.property.title} لـ {self.request.customer.name}"

    # الدالة تم إدخالها داخل الكلاس وتعديلها لدعم الأرقام السعودية
    def generate_whatsapp_link(self):
        message = (
            f"أهلاً أستاذ {self.request.customer.name}،\n"
            f"بناءً على طلبك لـ ({self.request.property_type}) في {self.request.city}، "
            f"وصلنا للتو عرض مميز يطابق طلبك:\n\n"
            f"📍 العنوان: {self.property.address}\n"
            f"💰 السعر: {self.property.price:,} ر.س\n" # تم التعديل للريال
            f"📏 المساحة: {self.property.area_sqm} م²\n\n"
            f"يمكنك معاينة كافة التفاصيل والصور من هنا:\n"
            f"http://127.0.0.1:8000/properties/{self.property.pk}/\n\n"
            f"هل ترغب في تحديد موعد للمعاينة؟"
        )
        
        encoded_message = urllib.parse.quote(message)
        phone = self.request.customer.phone
        
        clean_phone = "".join(filter(str.isdigit, phone))
        
        # توافق مع الأرقام السعودية المسحوبة من DealApp (تبدأ بـ 05)
        if clean_phone.startswith('05'):
            clean_phone = '966' + clean_phone[1:]
        elif not clean_phone.startswith('966') and not clean_phone.startswith('2'):
            # تحسباً لأي رقم آخر
            pass 
            
        return f"https://wa.me/{clean_phone}?text={encoded_message}"