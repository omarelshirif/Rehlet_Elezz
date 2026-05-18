from django.urls import path
from .views import PropertyListView, submit_inquiry, PropertyDetailView
from listings import views
from listings.views_sync import sync_task_view
from django.contrib.auth.views import LogoutView


urlpatterns = [
    path('', PropertyListView.as_view(), name='property_list'),
    path('submit-inquiry/<int:property_id>/', submit_inquiry, name='submit_inquiry'),
    path('<int:pk>/', PropertyDetailView.as_view(), name='property_detail'),
    path('request-property/', views.create_property_request, name='property_request'),
    path('employee/dashboard/', views.employee_dashboard, name='employee_dashboard'),
    path('employee/requests/', views.employee_requests_list, name='employee_requests_list'),
    path('employee/add-property/', views.add_property, name='add_property'),
    path('employee/customers/', views.employee_customers_list, name='employee_customers_list'),
    path('employee/properties/', views.employee_properties_list, name='employee_properties_list'),
    path('employee/smart-matches/', views.employee_smart_matches, name='employee_smart_matches'),
    path('employee/match-detail/<int:request_id>/', views.match_detail, name='match_detail'),
    path('employee/property/<int:pk>/', views.employee_property_detail, name='employee_property_detail'),
    path('employee/add-request/', views.add_request, name='add_request'),
    path('employee/sync/<str:task_type>/', sync_task_view, name='sync_task'),
    path('login/', views.login_view, name='login'),
    path('logout/', LogoutView.as_view(next_page='/'), name='logout'),
    path('register/', views.register_view, name='register'),

    
    ]