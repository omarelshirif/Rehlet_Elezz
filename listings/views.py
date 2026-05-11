from django.shortcuts import redirect
from django.views.generic import DetailView, ListView
from django.db.models import Q
from .models import Property, Inquiry
from .forms import InquiryForm
from django.shortcuts import render

class PropertyListView(ListView):
    model = Property
    template_name = 'listings/property_list.html'
    context_object_name = 'properties'

    def get_queryset(self):
        queryset = super().get_queryset()
        # استقبال قيم البحث من الرابط (URL)
        query = self.request.GET.get('q')
        min_price = self.request.GET.get('min_price')
        max_price = self.request.GET.get('max_price')
        contract_type = self.request.GET.get('contract_type')

        # الفلترة بناءً على النص (العنوان أو العنوان بالتفصيل)
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) | Q(address__icontains=query)
            )
        
        # الفلترة بناءً على السعر
        if min_price:
            queryset = queryset.filter(price__gte=min_price)
        if max_price:
            queryset = queryset.filter(price__lte=max_price)
            
        # الفلترة بناءً على نوع التعاقد
        if contract_type:
            queryset = queryset.filter(contract_type=contract_type)
            
        return queryset
    
    def get_template_names(self):
        if self.request.headers.get('HX-Request'):
            return ['listings/partials/property_results.html']
        return ['listings/property_list.html']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = InquiryForm()
        return context

def submit_inquiry(request, property_id):
    if request.method == 'POST':
        form = InquiryForm(request.POST)
        if form.is_valid():
            inquiry = form.save(commit=False)
            inquiry.property = Property.objects.get(id=property_id)
            inquiry.save()
            return redirect('property_list')
    return redirect('property_list')


class PropertyDetailView(DetailView):
    model = Property
    template_name = 'listings/property_detail.html'
    context_object_name = 'property'