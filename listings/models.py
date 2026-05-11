from django.db import models

class Customer(models.Model):
    CUSTOMER_TYPES = [
        ('owner', 'مالك'),
        ('buyer', 'مشتري محتمل'),
        ('tenant', 'مستأجر محتمل'),
    ]
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=20)
    email = models.EmailField()
    customer_type = models.CharField(max_length=10, choices=CUSTOMER_TYPES, default='buyer')

    def __str__(self):
        return self.name
    
class Property(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    commission = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    area_sqm = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    address = models.CharField(max_length=255, null=True, blank=True)
    location_url = models.URLField(null=True, blank=True)
    plan_number = models.CharField(max_length=100, null=True, blank=True)
    contract_type = models.CharField(max_length=100, null=True, blank=True)
    contract_date = models.DateField(null=True, blank=True)
    license_number = models.CharField(max_length=100, null=True, blank=True)
    manager = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True, related_name='properties')
    owner = models.ForeignKey(Customer, on_delete=models.SET_NULL, null=True, blank=True, related_name='properties')
    property_details = models.JSONField(null=True, blank=True)
    advertised_platforms = models.TextField(null=True, blank=True)
    property_video = models.FileField(upload_to='properties/videos/', null=True, blank=True)
    documents = models.FileField(upload_to='properties/documents/', null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    whatsapp_description = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
    
    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Properties'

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

