from django import forms
from .models import Inquiry, PropertyRequest
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm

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

class CustomRegistrationForm(UserCreationForm):
    # جعل حقل الإيميل إجبارياً وتغيير اسمه ليظهر بالعربية
    email = forms.EmailField(required=True, label="البريد الإلكتروني")

    class Meta:
        model = User
        fields = ("username", "email")
    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError("هذا البريد الإلكتروني مسجل مسبقاً. الرجاء استخدام بريد آخر أو تسجيل الدخول.")
        return email