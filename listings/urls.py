from django.urls import path
from .views import PropertyListView, submit_inquiry, PropertyDetailView
from listings import views

urlpatterns = [
    path('', PropertyListView.as_view(), name='property_list'),
    path('submit-inquiry/<int:property_id>/', submit_inquiry, name='submit_inquiry'),
    path('<int:pk>/', PropertyDetailView.as_view(), name='property_detail'),
    path('request-property/', views.create_property_request, name='property_request'),
    path('employee/dashboard/', views.employee_dashboard, name='employee_dashboard'),
    path('employee/requests/', views.employee_requests_list, name='employee_requests_list'),
    path('employee/add-property/', views.add_property, name='add_property'),
    
    ]