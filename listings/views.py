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
        query = self.request.GET.get('q')
        min_price = self.request.GET.get('min_price')
        max_price = self.request.GET.get('max_price')
        purpose = self.request.GET.get('purpose')

        if purpose:
            queryset = queryset.filter(purpose=purpose)

        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) | Q(address__icontains=query)
            )
        
        # الفلترة بناءً على السعر
        if min_price:
            queryset = queryset.filter(price__gte=min_price)
        if max_price:
            queryset = queryset.filter(price__lte=max_price)
            
        if purpose:
            queryset = queryset.filter(purpose=purpose)
            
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