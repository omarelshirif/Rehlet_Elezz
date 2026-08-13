from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import views

urlpatterns = [
    # Public
    path('properties/', views.PropertyListAPIView.as_view(), name='api_property_list'),
    path('properties/<int:pk>/', views.PropertyDetailAPIView.as_view(), name='api_property_detail'),
    path('inquiries/', views.InquiryCreateAPIView.as_view(), name='api_inquiry_create'),
    path('property-requests/', views.PropertyRequestCreateAPIView.as_view(), name='api_property_request_create'),

    # Auth
    path('auth/register/', views.RegisterAPIView.as_view(), name='api_register'),
    path('auth/login/', views.LoginAPIView.as_view(), name='api_login'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='api_token_refresh'),

    # Employee
    path('employee/dashboard/', views.EmployeeDashboardAPIView.as_view(), name='api_employee_dashboard'),
    path('employee/requests/', views.EmployeeRequestsAPIView.as_view(), name='api_employee_requests'),
    path('employee/requests/<int:pk>/matches/', views.EmployeeRequestMatchesAPIView.as_view(), name='api_employee_request_matches'),
    path('employee/customers/', views.EmployeeCustomersListAPIView.as_view(), name='api_employee_customers_list'),
    path('employee/properties/', views.EmployeePropertiesAPIView.as_view(), name='api_employee_properties'),
    path('employee/properties/<int:pk>/', views.EmployeePropertyDetailAPIView.as_view(), name='api_employee_property_detail'),
    path('employee/matches/', views.EmployeeSmartMatchesAPIView.as_view(), name='api_employee_smart_matches'),
    path('employee/sync/<str:task_type>/', views.SyncTaskAPIView.as_view(), name='api_employee_sync'),
]
