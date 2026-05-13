from django.contrib import admin
from django.utils.html import format_html
from .models import Customer, Property, PropertyImage, PropertyRequest, Inquiry, PropertyMatch


class PropertyImageInline(admin.TabularInline):
    model          = PropertyImage
    extra          = 1
    readonly_fields = ['image_preview']

    @admin.display(description="معاينة")
    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="width:100px;height:auto;" />', obj.image.url)
        return "لا توجد صورة"


class PropertyMatchInline(admin.TabularInline):
    model           = PropertyMatch
    extra           = 0
    readonly_fields = ['request', 'match_score', 'is_sent_to_customer', 'is_handled']
    can_delete      = False


class PropertyRequestInline(admin.TabularInline):
    model = PropertyRequest
    extra = 0


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display   = ['title', 'price_display', 'city', 'district', 'purpose', 'owner_link', 'img_count', 'created_at']
    list_filter    = ['city', 'purpose', 'created_at']
    search_fields  = ['title', 'address', 'advertiser_phone', 'advertiser_name', 'external_id']
    inlines        = [PropertyImageInline, PropertyMatchInline]
    readonly_fields = ['external_id', 'link', 'created_at']

    @admin.display(description="المعلن / المالك")
    def owner_link(self, obj):
        if obj.owner:
            return format_html(
                '<a href="/admin/listings/customer/{}/change/">{}</a>',
                obj.owner.id, obj.owner.name
            )
        return "غير مرتبط"

    @admin.display(description="الصور")
    def img_count(self, obj):
        count = obj.images.count()
        color = "green" if count > 0 else "red"
        return format_html('<span style="color:{}">{}</span>', color, count)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display  = ['name', 'phone', 'customer_type', 'requests_count']
    list_filter   = ['customer_type']
    search_fields = ['name', 'phone', 'email']
    inlines       = [PropertyRequestInline]

    @admin.display(description="عدد الطلبات")
    def requests_count(self, obj):
        return obj.requests.count()


@admin.register(PropertyRequest)
class PropertyRequestAdmin(admin.ModelAdmin):
    list_display  = ['customer', 'property_type', 'purpose', 'city', 'min_price', 'max_price', 'created_at']
    list_filter   = ['city', 'property_type', 'purpose']
    search_fields = ['customer__name', 'customer__phone']


@admin.register(PropertyMatch)
class PropertyMatchAdmin(admin.ModelAdmin):
    list_display  = ['property', 'customer_name', 'match_score', 'is_sent_to_customer', 'is_handled', 'whatsapp_action']
    list_filter   = ['is_sent_to_customer', 'is_handled']
    search_fields = ['property__title', 'request__customer__name']

    @admin.display(description="العميل")
    def customer_name(self, obj):
        return format_html(
            '<a href="/admin/listings/customer/{}/change/">{}</a>',
            obj.request.customer.id,
            obj.request.customer.name
        )

    @admin.display(description="واتساب")
    def whatsapp_action(self, obj):
        try:
            link = obj.generate_whatsapp_link()
            return format_html(
                '<a href="{}" target="_blank" '
                'style="background:#25D366;color:white;padding:4px 10px;'
                'border-radius:4px;text-decoration:none;font-size:12px;">📲 إرسال</a>',
                link
            )
        except Exception:
            return "—"


@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display  = ['customer', 'property', 'status', 'created_at']
    list_filter   = ['status']
    search_fields = ['customer__name', 'property__title']