from django import forms
from .models import Inquiry, PropertyRequest

class InquiryForm(forms.ModelForm):
    class Meta:
        model = Inquiry
        fields = ['customer', 'message']
        widgets = {
            'customer': forms.Select(attrs={'class': 'form-select'}),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'اكتب استفسارك هنا...'}),
        }

class PropertyRequestForm(forms.ModelForm):
    customer_name = forms.CharField(max_length=100)
    customer_phone = forms.CharField(max_length=20)

    class Meta:
        model = PropertyRequest
        fields = ['request_type', 'property_category', 'property_type', 'region', 'city', 'district', 'min_price', 'max_price']