from datetime import date
from django.contrib import messages
from django.shortcuts import redirect, render, get_object_or_404
from django.views.generic import DetailView, ListView
from django.db.models import Q, Count
from .models import Property, Customer, PropertyMatch, PropertyRequest, Property, PropertyImage
from .forms import InquiryForm, PropertyRequestForm
from .forms import CustomRegistrationForm 
from django.contrib.auth import login
from django.contrib.auth.forms import AuthenticationForm


class PropertyListView(ListView):
    model = Property
    template_name = 'listings/property_list.html'
    context_object_name = 'properties'
    paginate_by = 12 

    def get_queryset(self):
        source = self.request.GET.get('source', 'agency')
        queryset = super().get_queryset().annotate(
            num_images=Count('images')
        ).order_by('-num_images', '-id')

        if source == 'agency':
            queryset = queryset.filter(is_agency_property=True)
        elif source == 'customers':
            queryset = queryset.filter(is_agency_property=False)
        
        query = self.request.GET.get('q')
        min_price = self.request.GET.get('min_price')
        max_price = self.request.GET.get('max_price')
        purpose = self.request.GET.get('purpose')

        if purpose:
            queryset = queryset.filter(contract_type=purpose)

        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) | 
                Q(description__icontains=query) |
                Q(city__icontains=query) |
                Q(district__icontains=query)
            )
        if purpose:
            queryset = queryset.filter(contract_type=purpose)

        if min_price:
            try:
                queryset = queryset.filter(price__gte=min_price)
            except ValueError: pass
            
        if max_price:
            try:
                queryset = queryset.filter(price__lte=max_price)
            except ValueError: pass
            
        return queryset
    
    def get_template_names(self):
        if self.request.headers.get('HX-Request'):
            return ['listings/partials/property_results.html']
        return ['listings/property_list.html']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['values'] = self.request.GET
        context['form'] = InquiryForm()
        return context

def submit_inquiry(request, property_id):
    if request.method == 'POST':
        form = InquiryForm(request.POST)
        if form.is_valid():
            inquiry = form.save(commit=False)
            inquiry.property = get_object_or_404(Property, id=property_id)
            inquiry.save()
            messages.success(request, 'Your inquiry has been submitted successfully.')
            return redirect('property_list')
    return redirect('property_list')

class PropertyDetailView(DetailView):
    model = Property
    template_name = 'listings/property_detail.html'
    context_object_name = 'property'

def create_property_request(request):
    if request.method == 'POST':
        form = PropertyRequestForm(request.POST)
        if form.is_valid():
            phone = form.cleaned_data['customer_phone']
            name = form.cleaned_data['customer_name']
            
            customer, _ = Customer.objects.get_or_create(
                phone=phone,
                defaults={'name': name}
            )

            prop_request = form.save(commit=False)
            prop_request.customer = customer
            prop_request.is_agency_request = True
            prop_request.save()
            messages.success(request, 'Your request has been submitted successfully.')
            return render(request, 'listings/request_success.html')
        else:
            print(form.errors)
    else:
        form = PropertyRequestForm()
    
    return render(request, 'listings/property_request_form.html', {'form': form})

def employee_dashboard(request):
    total_customers_count = Customer.objects.count()
    agency_properties_count = Property.objects.filter(is_agency_property=True).count()
    customer_properties_count = Property.objects.filter(is_agency_property=False).count()
    smart_matches_count = PropertyMatch.objects.count()
    total_requests_count = PropertyRequest.objects.count()
    context = {
        'total_customers_count': total_customers_count,
        'agency_properties_count': agency_properties_count,
        'customer_properties_count': customer_properties_count,
        'smart_matches_count': smart_matches_count,
        'total_requests_count': total_requests_count,
        'today': date.today(),
    }
    
    return render(request, 'listings/employee/employee_dashboard.html', context)

def employee_requests_list(request):
    property_requests = PropertyRequest.objects.select_related('customer').order_by('-created_at')
    context = {
        'requests': property_requests,
    }
    return render(request, 'listings/employee/requests_list.html', context)

def employee_customers_list(request):
    customers = Customer.objects.annotate(requests_count=Count('requests')).order_by('-id')
    context = {
        'customers': customers,
    }
    return render(request, 'listings/employee/customer_list.html', context)

def employee_properties_list(request):
    properties = Property.objects.all().order_by('-id')
    filter_type = request.GET.get('type')
    if filter_type == 'customer':
        properties = properties.filter(is_agency_property=False)
    elif filter_type == 'agency':
        properties = properties.filter(is_agency_property=True)
        
    context = {
        'properties': properties,
    }
    return render(request, 'listings/employee/properties_list.html', context)

def add_property(request):
    if request.method == 'POST':
        title          = request.POST.get('title')
        purpose        = request.POST.get('purpose')
        property_type  = request.POST.get('property_type')
        property_category = request.POST.get('property_category')
        region         = request.POST.get('region')
        city           = request.POST.get('city')
        district       = request.POST.get('district')
        price          = request.POST.get('price')
        area           = request.POST.get('area')
        rooms          = request.POST.get('bedrooms') or None
        bathrooms      = request.POST.get('bathrooms') or None
        age            = request.POST.get('age')
        description    = request.POST.get('description')
        is_agency      = request.POST.get('is_agency_property') == 'True'

        new_property = Property.objects.create(
            title=title,
            purpose=purpose,
            property_type=property_type,
            property_category=property_category,
            region=region,
            city=city,
            district=district,
            price_display=price,
            area=area or None,
            rooms=rooms,
            bathrooms=bathrooms,
            age=age,
            description=description,
            is_agency_property=is_agency,
        )

        # ✅ حفظ الصور المرفوعة
        images = request.FILES.getlist('images')
        for img in images:
            PropertyImage.objects.create(
                property=new_property,
                image=img,
            )

        messages.success(request, f'تم إضافة العقار بنجاح! ({len(images)} صورة مرفوعة)')
        return redirect('employee_properties_list')

    return render(request, 'listings/employee/add_property.html')

def norm_text(s):
    if not s:
        return ""
    return str(s).strip().replace("\u200f", "").replace("\u200e", "")


def find_matches_for_property(property_obj):
    prop_city     = norm_text(property_obj.city)
    prop_purpose  = norm_text(property_obj.purpose)
    prop_district = norm_text(property_obj.district)
    prop_type     = norm_text(property_obj.property_type)

    if not prop_city or not prop_purpose or not prop_district or not prop_type:
        return []

    requests = PropertyRequest.objects.filter(
        city__icontains=prop_city,
        purpose__icontains=prop_purpose,
        property_type__icontains=prop_type,
    )
    matches = []
    for req in requests:
        district_value = req.district or ""
        req_districts  = [norm_text(n) for n in district_value.split("-") if n.strip()]

        if not req_districts:
            continue

        is_district_match = any(
            n and (n in prop_district or prop_district in n)
            for n in req_districts
        )

        if is_district_match:
            match, created = PropertyMatch.objects.get_or_create(
                request=req,
                property=property_obj,
                defaults={'match_score': 100}
            )
            matches.append(match)
    return matches


def find_matches_for_request(request_obj):
    req_city      = norm_text(request_obj.city)
    req_purpose   = norm_text(request_obj.purpose)
    req_type      = norm_text(request_obj.property_type)
    req_districts = [
        norm_text(n) for n in (request_obj.district or "").split("-") if n.strip()
    ]

    if not req_city or not req_purpose or not req_type or not req_districts:
        return []

    properties = Property.objects.filter(
        city__icontains=req_city,
        purpose__icontains=req_purpose,
        property_type__icontains=req_type,
    )
    matches = []
    for prop in properties:
        prop_district = norm_text(prop.district)

        if not prop_district:
            continue

        is_district_match = any(
            n and (n in prop_district or prop_district in n)
            for n in req_districts
        )

        if is_district_match:
            match, created = PropertyMatch.objects.get_or_create(
                request=request_obj,
                property=prop,
                defaults={'match_score': 100}
            )
            matches.append(match)
    return matches

def employee_smart_matches(request):
    from django.db.models import Count
    
    requests_with_matches = PropertyRequest.objects.annotate(
        total_matches=Count('matches')
    ).filter(total_matches__gt=0).order_by('-created_at')

    total_matches_found = PropertyMatch.objects.count()

    context = {
        'matches': requests_with_matches,
        'total_matches_found': total_matches_found,
    }
    return render(request, 'listings/employee/smart_matches.html', context)


def match_detail(request, request_id):
    property_request = get_object_or_404(PropertyRequest, id=request_id)
    find_matches_for_request(property_request)
    match_records = PropertyMatch.objects.filter(request=property_request)
    context = {
        'property_request': property_request,
        'match_records': match_records,
    }
    return render(request, 'listings/employee/match_detail.html', context)

def employee_property_detail(request, pk):
    """صفحة تفاصيل العقار الداخلية للداشبورد"""
    property_obj = get_object_or_404(Property, pk=pk)
    context = {
        'property': property_obj,
        'today': date.today(),
    }
    return render(request, 'listings/employee/employee_property_detail.html', context)

def add_request(request):
    if request.method == 'POST':
        name  = request.POST.get('customer_name')
        phone = request.POST.get('customer_phone')

        customer, created = Customer.objects.get_or_create(
            phone=phone,
            defaults={'name': name}
        )

        # ✅ الغرض من الفورم: "بيع" أو "إيجار"
        purpose_raw = request.POST.get('purpose', '')
        if 'بيع' in purpose_raw:
            purpose      = 'شراء'
            request_type = 'شراء'
        else:
            purpose      = 'إيجار'
            request_type = 'إيجار'

        property_category = request.POST.get('property_category')  # ✅ مضاف
        property_type     = request.POST.get('property_type')
        region            = request.POST.get('region')              # ✅ مضاف
        city              = request.POST.get('city')
        district          = request.POST.get('district')
        max_price         = request.POST.get('max_price')

        PropertyRequest.objects.create(
            customer=customer,
            request_type=request_type,        # ✅ مضاف
            purpose=purpose,
            property_category=property_category,  # ✅ مضاف
            property_type=property_type,
            region=region,                    # ✅ مضاف
            city=city,
            district=district,
            max_price=max_price,
        )

        messages.success(request, 'تم تسجيل طلب العميل بنجاح! جاري البحث عن مطابقات...')
        return redirect('employee_requests_list')

    return render(request, 'listings/employee/add_request.html')



def login_view(request):
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            
            # المنطق الذي طلبته:
            if user.is_staff:
                # إذا كان موظف يحوله لداشبورد الموظفين
                return redirect('employee_dashboard')
            else:
                # إذا كان عميل عادي يحوله للصفحة الرئيسية للموقع
                return redirect('property_list')
    else:
        form = AuthenticationForm()
    
    return render(request, 'registration/login.html', {'form': form})

# استدعاء النموذج المخصص من ملف forms.py


def register_view(request):
    if request.method == 'POST':
        # استخدام النموذج المخصص هنا
        form = CustomRegistrationForm(request.POST) 
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('property_list') 
    else:
        # واستخدامه هنا أيضاً
        form = CustomRegistrationForm()
        
    return render(request, 'registration/register.html', {'form': form})