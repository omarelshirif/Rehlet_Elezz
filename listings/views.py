from django.shortcuts import redirect, render, get_object_or_404
from django.views.generic import DetailView, ListView
from django.db.models import Q, Count
from .models import Property, Customer, PropertyRequest, Property, PropertyImage
from .forms import InquiryForm, PropertyRequestForm
from django.utils import timezone

class PropertyListView(ListView):
    model = Property
    template_name = 'listings/property_list.html'
    context_object_name = 'properties'
    paginate_by = 12  # اختيار اختياري لتنظيم العرض

    def get_queryset(self):
        source = self.request.GET.get('source', 'agency')
        queryset = super().get_queryset().annotate(
            num_images=Count('images')
        ).order_by('-num_images', '-id')

        if source == 'agency':
            queryset = queryset.filter(is_agency_property=True)
        elif source == 'customers':
            queryset = queryset.filter(is_agency_property=False)
        
        # جلب بارامترات البحث من الرابط
        query = self.request.GET.get('q')
        min_price = self.request.GET.get('min_price')
        max_price = self.request.GET.get('max_price')
        purpose = self.request.GET.get('purpose')

        if purpose:
            queryset = queryset.filter(contract_type=purpose)

        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) | 
                Q(description__icontains=query) | # البحث في حقل التفاصيل الجديد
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
        # التعامل مع طلبات HTMX لرد النتائج الجزئية فقط
        if self.request.headers.get('HX-Request'):
            return ['listings/partials/property_results.html']
        return ['listings/property_list.html']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # ✅ إضافة: إرسال القيم المختارة للـ Template لتظهر في خانات البحث
        context['values'] = self.request.GET
        context['form'] = InquiryForm()
        return context

def submit_inquiry(request, property_id):
    if request.method == 'POST':
        form = InquiryForm(request.POST)
        if form.is_valid():
            inquiry = form.save(commit=False)
            # استخدام get_object_or_404 بدلاً من get المباشرة للأمان
            inquiry.property = get_object_or_404(Property, id=property_id)
            inquiry.save()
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
            # سحب بيانات العميل
            phone = form.cleaned_data['customer_phone']
            name = form.cleaned_data['customer_name']
            
            # إنشاء أو جلب العميل
            customer, _ = Customer.objects.get_or_create(
                phone=phone,
                defaults={'name': name}
            )

            # حفظ الطلب
            prop_request = form.save(commit=False)
            prop_request.customer = customer
            prop_request.is_agency_request = True
            prop_request.save()

            return render(request, 'listings/request_success.html')
        else:
            # لو فيه خطأ يطبع في الكونسول للمراجعة
            print(form.errors)
    else:
        form = PropertyRequestForm()
    
    return render(request, 'listings/property_request_form.html', {'form': form})

def employee_dashboard(request):
    # 1. حساب إحصائيات اليوم
    today = timezone.now().date()
    daily_requests_count = PropertyRequest.objects.filter(created_at__date=today).count()
    
    # 2. حساب إجمالي العقارات المعروضة
    total_properties_count = Property.objects.count()
    
    # 3. جلب أحدث 5 طلبات عملاء
    recent_requests = PropertyRequest.objects.all().order_by('-created_at')[:5]
    
    context = {
        'daily_requests_count': daily_requests_count,
        'total_properties_count': total_properties_count,
        'recent_requests': recent_requests,
        'today': today,
    }
    
    return render(request, 'listings/employee/employee_dashboard.html', context)

def employee_requests_list(request):
    # جلب كل الطلبات مرتبة من الأحدث للأقدم
    all_requests = PropertyRequest.objects.all().order_by('-created_at')
    
    context = {
        'all_requests': all_requests,
        'today': timezone.now().date(),
    }
    return render(request, 'listings/employee/customer_requests_list.html', context)

# listings/views.py


def add_property(request):
    if request.method == 'POST':
        # جلب البيانات من الفورم
        new_property = Property.objects.create(
            title=request.POST.get('title'),
            price=request.POST.get('price'),
            property_category=request.POST.get('property_category'),
            property_type=request.POST.get('property_type'),
            region=request.POST.get('region'),
            city=request.POST.get('city'),
            district=request.POST.get('district'),
            area=request.POST.get('area'),
            bedrooms=request.POST.get('bedrooms'),
            bathrooms=request.POST.get('bathrooms'),
            description=request.POST.get('description'),
        )
        
        # حفظ الصور المتعددة
        images = request.FILES.getlist('images')
        for img in images:
            PropertyImage.objects.create(property=new_property, image=img)
            
        return redirect('employee_dashboard') # العودة للوحة التحكم بعد الحفظ
        
    return render(request, 'listings/employee/add_property.html')