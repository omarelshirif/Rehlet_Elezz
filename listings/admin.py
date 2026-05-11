from django.contrib import admin
from django.utils.html import format_html
from .models import Customer, Property, PropertyImage, PropertyRequest, Inquiry, PropertyMatch

# 1. عرض الصور بشكل مدمج
class PropertyImageInline(admin.TabularInline):
    model = PropertyImage
    extra = 1
    readonly_fields = ['image_preview']

    @admin.display(description="معاينة الصورة")
    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="width: 100px; height: auto;" />', obj.image.url)
        return "لا توجد صورة"

# 2. عرض المطابقات (العملاء المهتمين)
class PropertyMatchInline(admin.TabularInline):
    model = PropertyMatch
    extra = 0
    readonly_fields = ['request', 'match_score', 'is_sent_to_customer', 'is_handled']
    can_delete = False

# 3. عرض طلبات العميل بشكل مدمج
class PropertyRequestInline(admin.TabularInline):
    model = PropertyRequest
    extra = 0

# --- تخصيص لوحة تحكم العقارات ---
@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ['title', 'price', 'city', 'district', 'owner_link', 'img_count', 'created_at']
    list_filter = ['city', 'contract_type', 'created_at']
    search_fields = ['title', 'address', 'advertiser_phone', 'advertiser_name']
    inlines = [PropertyImageInline, PropertyMatchInline]
    
    @admin.display(description="المعلن / المالك")
    def owner_link(self, obj):
        if obj.owner:
            return format_html('<a href="/admin/listings/customer/{}/change/">{}</a>', obj.owner.id, obj.owner.name)
        return "غير مرتبط"

    @admin.display(description="عدد الصور")
    def img_count(self, obj):
        return obj.images.count()

# --- تخصيص لوحة تحكم العملاء ---
@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ['name', 'phone', 'customer_type', 'requests_count']
    list_filter = ['customer_type']
    search_fields = ['name', 'phone', 'email']
    inlines = [PropertyRequestInline]

    @admin.display(description="عدد الطلبات")
    def requests_count(self, obj):
        return obj.requests.count()

# --- تخصيص لوحة تحكم طلبات العملاء ---
@admin.register(PropertyRequest)
class PropertyRequestAdmin(admin.ModelAdmin):
    list_display = ['customer', 'property_type', 'city', 'min_price', 'max_price', 'created_at']
    list_filter = ['city', 'property_type', 'purpose']
    search_fields = ['customer__name', 'customer__phone']

# --- تخصيص لوحة تحكم المطابقات (Matches) ---
@admin.register(PropertyMatch)
class PropertyMatchAdmin(admin.ModelAdmin):
    list_display = ['property', 'customer_name', 'match_score', 'is_sent_to_customer', 'whatsapp_action']
    list_filter = ['is_sent_to_customer', 'is_handled']
    
    @admin.display(description="اسم العميل")
    def customer_name(self, obj):
        return obj.request.customer.name
    
    @admin.display(description="تواصل سريع")
    def whatsapp_action(self, obj):
        link = obj.generate_whatsapp_link()
        return format_html(
            '<a class="button" href="{}" target="_blank" '
            'style="background-color: #25D366; color: white; padding: 5px 10px; '
            'border-radius: 5px; text-decoration: none;">إرسال واتساب</a>', 
            link
        )

admin.site.register(Inquiry)