from django.contrib import admin
from .models import Customer, Property, PropertyImage, Inquiry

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
    list_display = ('title', 'price', 'owner', 'manager', 'created_at')
    list_filter = ('contract_type', 'created_at')
    search_fields = ('title', 'address')
    inlines = [PropertyImageInline]

@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display = ('customer', 'property', 'status', 'created_at')
    list_filter = ('status', 'created_at')