from django.contrib import admin
from .models import Customer, Property, PropertyImage, Inquiry, PropertyMatch, PropertyRequest
from django.utils.html import format_html



class PropertyInline(admin.TabularInline):
    model = Property
    extra = 0
    fields = ('title', 'price', 'contract_type')


class InquiryInline(admin.TabularInline):
    model = Inquiry
    extra = 1


class PropertyImageInline(admin.TabularInline):
    model = PropertyImage
    extra = 1
    fields = ['image']


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'email', 'customer_type')
    list_filter = ('customer_type',)
    search_fields = ('name', 'phone')
    inlines = [PropertyInline, InquiryInline]



@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ('title', 'advertiser_name', 'advertiser_phone', 'city', 'price', 'display_ad_link')
    search_fields = ('title', 'external_id', 'district')
    search_fields = ('title', 'address')
    inlines = [PropertyImageInline]

    @admin.display(description='لينك العرض')
    def display_ad_link(self, obj):
        if obj.ad_link:
            return format_html('<a href="{}" target="_blank">فتح العرض</a>', obj.ad_link)
        return "-"

@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display = ('customer', 'property', 'status', 'created_at')
    list_filter = ('status', 'created_at')


@admin.register(PropertyRequest)
class PropertyRequestAdmin(admin.ModelAdmin):
    list_display = ('customer', 'property_type', 'city', 'max_price')
    actions = ['match_with_properties']


@admin.register(PropertyMatch)
class PropertyMatchAdmin(admin.ModelAdmin):
    list_display = ('property', 'request', 'get_customer', 'created_at')
    list_filter = ('created_at',)
    actions = ['mark_as_handled']
    
    @admin.display(description='العميل صاحب الطلب')
    def get_customer(self, obj):
        return obj.request.customer.name
    @admin.display(description='قرار سريع')
    def whatsapp_btn(self, obj):
        if obj.request.customer.phone:
            url = obj.generate_whatsapp_link()
            return format_html(
                '<a class="button" href="{}" target="_blank" style="background-color:#25D366; color:white; padding:4px 8px; border-radius:4px; text-decoration:none;">'
                '💬 إرسال واتساب'
                '</a>',
                url
            )
        return "لا يوجد رقم"

    @admin.action(description='✅ تحديد كـ "تم التواصل"')
    def mark_as_handled(self, request, queryset):
        queryset.update(is_handled=True)

    @admin.display(description='تواصل سريع')
    def send_whatsapp(self, obj):
        if obj.request.customer.phone:
            url = obj.generate_whatsapp_link()
            return format_html(
                '<a class="button" href="{}" target="_blank" style="background-color: #25D366; color: white; padding: 5px 10px; border-radius: 5px; text-decoration: none;">'
                '🟢 إرسال واتساب'
                '</a>',
                url
            )
        return "لا يوجد رقم هاتف"
