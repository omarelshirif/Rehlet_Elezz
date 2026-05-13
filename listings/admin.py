from django.contrib import admin
from django.utils.html import format_html
from .models import Customer, Property, PropertyImage, PropertyRequest, Inquiry, PropertyMatch


class PropertyImageInline(admin.TabularInline):
    model           = PropertyImage
    extra           = 1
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
    list_display    = ['title', 'price_display', 'city', 'district', 'purpose', 'owner_link', 'img_count', 'created_at']
    list_filter     = ['city', 'purpose', 'created_at']
    search_fields   = ['title', 'address', 'advertiser_phone', 'advertiser_name', 'external_id']
    inlines         = [PropertyImageInline, PropertyMatchInline]
    readonly_fields = ['external_id', 'link', 'created_at']

    @admin.display(description="المعلن / المالك")
    def owner_link(self, obj):
        if obj.owner:
            return format_html('<a href="/admin/listings/customer/{}/change/">{}</a>', obj.owner.id, obj.owner.name)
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
    list_display  = ['customer', 'property_type', 'purpose', 'city', 'area', 'price_display', 'created_at']
    list_filter   = ['city', 'property_type', 'purpose']
    search_fields = ['customer__name', 'customer__phone']


@admin.register(PropertyMatch)
class PropertyMatchAdmin(admin.ModelAdmin):
    list_display    = ['match_summary', 'match_score', 'is_handled', 'is_sent_to_customer', 'whatsapp_action', 'created_at']
    list_filter     = ['is_sent_to_customer', 'is_handled']
    search_fields   = ['property__title', 'request__customer__name', 'request__customer__phone']
    readonly_fields = ['match_detail_panel']

    # ✅ عرض ملخص في القائمة
    @admin.display(description="الطلب ↔ العقار")
    def match_summary(self, obj):
        return format_html(
            '<div style="line-height:1.8">'
            '<b style="color:#1a73e8">👤 {}</b> — {} {} في {}<br>'
            '<b style="color:#2e7d32">🏠 {}</b> — {} | {} ر.س'
            '</div>',
            obj.request.customer.name,
            obj.request.property_type,
            obj.request.purpose,
            obj.request.city,
            obj.property.title,
            obj.property.district or '—',
            obj.property.price_display or '—',
        )

    # ✅ لوحة تفصيلية داخل صفحة التعديل
    @admin.display(description="📋 تفاصيل المطابقة الكاملة")
    def match_detail_panel(self, obj):
        req  = obj.request
        prop = obj.property

        return format_html(
            '''
            <div style="display:flex; gap:20px; flex-wrap:wrap; font-family:Arial; direction:rtl;">

              <!-- الطلب -->
              <div style="flex:1; min-width:300px; background:#e8f4fd; border-radius:10px; padding:16px; border:1px solid #90caf9;">
                <h3 style="color:#1565c0; margin-top:0">📋 الطلب</h3>
                <table style="width:100%; border-collapse:collapse;">
                  <tr><td style="padding:4px 8px; color:#555">👤 العميل</td>
                      <td><b>{}</b> — {}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">🏷️ نوع العقار</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">🎯 الغرض</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">🌆 المدينة</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">📍 الأحياء</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">📐 المساحة</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">💰 السعر</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">🔗 الرابط</td>
                      <td><a href="{}" target="_blank">فتح الطلب</a></td></tr>
                </table>
              </div>

              <!-- العقار -->
              <div style="flex:1; min-width:300px; background:#e8f5e9; border-radius:10px; padding:16px; border:1px solid #a5d6a7;">
                <h3 style="color:#2e7d32; margin-top:0">🏠 العقار</h3>
                <table style="width:100%; border-collapse:collapse;">
                  <tr><td style="padding:4px 8px; color:#555">🏷️ العنوان</td>
                      <td><b>{}</b></td></tr>
                  <tr><td style="padding:4px 8px; color:#555">🎯 الغرض</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">🌆 المدينة</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">📍 الحي</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">📐 المساحة</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">💰 السعر</td>
                      <td>{}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">👤 المعلن</td>
                      <td>{} — {}</td></tr>
                  <tr><td style="padding:4px 8px; color:#555">🔗 الرابط</td>
                      <td><a href="{}" target="_blank">فتح الإعلان</a></td></tr>
                </table>
              </div>

            </div>
            ''',
            # الطلب
            req.customer.name, req.customer.phone,
            req.property_type or '—',
            req.purpose or '—',
            req.city or '—',
            req.district or '—',
            req.area or '—',
            req.price_display or '—',
            req.link or '#',
            # العقار
            prop.title,
            prop.purpose or '—',
            prop.city or '—',
            prop.district or '—',
            prop.area or '—',
            prop.price_display or '—',
            prop.advertiser_name or '—',
            prop.advertiser_phone or '—',
            prop.link or '#',
        )

    def get_fields(self, request, obj=None):
        return ['match_detail_panel', 'match_score', 'is_handled', 'is_sent_to_customer']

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