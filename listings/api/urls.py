from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from . import account, views

urlpatterns = [
    # Public
    path('properties/', views.PropertyListAPIView.as_view(), name='api_property_list'),
    path('properties/filters/', views.PropertyFiltersAPIView.as_view(), name='api_property_filters'),
    path('properties/<int:pk>/', views.PropertyDetailAPIView.as_view(), name='api_property_detail'),
    path('inquiries/', views.InquiryCreateAPIView.as_view(), name='api_inquiry_create'),
    path('property-requests/options/', views.PropertyRequestOptionsAPIView.as_view(), name='api_property_request_options'),
    path('property-requests/', views.PropertyRequestCreateAPIView.as_view(), name='api_property_request_create'),

    # Auth
    path('auth/register/', views.RegisterAPIView.as_view(), name='api_register'),
    path('auth/login/', views.LoginAPIView.as_view(), name='api_login'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='api_token_refresh'),
    path('auth/logout/', views.LogoutAPIView.as_view(), name='api_logout'),

    # The signed-in user's own account
    path('me/', account.MeAPIView.as_view(), name='api_me'),
    path('me/favorites/', account.FavoritesAPIView.as_view(), name='api_me_favorites'),
    path('me/favorites/ids/', account.FavoriteIdsAPIView.as_view(), name='api_me_favorite_ids'),
    path('me/favorites/<int:property_id>/', account.FavoriteDetailAPIView.as_view(), name='api_me_favorite_detail'),
    path('me/requests/', account.MyRequestsAPIView.as_view(), name='api_me_requests'),
    path('me/requests/<int:pk>/', account.MyRequestDetailAPIView.as_view(), name='api_me_request_detail'),
    path('me/requests/<int:pk>/matches/', account.MyRequestMatchesAPIView.as_view(), name='api_me_request_matches'),
    path('me/inquiries/', account.MyInquiriesAPIView.as_view(), name='api_me_inquiries'),
    path('me/password/', account.PasswordChangeAPIView.as_view(), name='api_me_password'),

    # Employee
    path('employee/dashboard/', views.EmployeeDashboardAPIView.as_view(), name='api_employee_dashboard'),
    path('employee/requests/', views.EmployeeRequestsAPIView.as_view(), name='api_employee_requests'),
    path('employee/requests/<int:pk>/', views.EmployeeRequestDetailAPIView.as_view(), name='api_employee_request_detail'),
    path('employee/requests/<int:pk>/restore/', views.EmployeeRequestRestoreAPIView.as_view(), name='api_employee_request_restore'),
    path('employee/requests/<int:pk>/whatsapp-message/', views.EmployeeRequestWhatsappMessageAPIView.as_view(), name='api_employee_request_whatsapp_message'),
    path('employee/requests/<int:pk>/pull-phone/', views.EmployeeRequestPullPhoneAPIView.as_view(), name='api_employee_request_pull_phone'),
    path('employee/requests/<int:pk>/matches/', views.EmployeeRequestMatchesAPIView.as_view(), name='api_employee_request_matches'),
    path('employee/customers/', views.EmployeeCustomersListAPIView.as_view(), name='api_employee_customers_list'),
    path('employee/customers/<int:pk>/', views.EmployeeCustomerDetailAPIView.as_view(), name='api_employee_customer_detail'),
    path('employee/request-options/', views.EmployeeRequestOptionsAPIView.as_view(), name='api_employee_request_options'),
    path('employee/staff/', views.EmployeeStaffListAPIView.as_view(), name='api_employee_staff'),
    path('employee/inquiries/', views.EmployeeInquiriesAPIView.as_view(), name='api_employee_inquiries'),
    path('employee/inquiries/<int:pk>/', views.EmployeeInquiryDetailAPIView.as_view(), name='api_employee_inquiry_detail'),
    path('employee/properties/', views.EmployeePropertiesAPIView.as_view(), name='api_employee_properties'),
    path('employee/properties/<int:pk>/', views.EmployeePropertyDetailAPIView.as_view(), name='api_employee_property_detail'),
    path('employee/properties/<int:pk>/pull-phone/', views.EmployeePropertyPullPhoneAPIView.as_view(), name='api_employee_property_pull_phone'),
    path('employee/properties/<int:pk>/restore/', views.EmployeePropertyRestoreAPIView.as_view(), name='api_employee_property_restore'),
    path('employee/properties/<int:pk>/images/', views.EmployeePropertyImagesAPIView.as_view(), name='api_employee_property_images'),
    path('employee/properties/<int:pk>/images/<int:image_pk>/', views.EmployeePropertyImageDetailAPIView.as_view(), name='api_employee_property_image'),
    path('employee/properties/<int:pk>/matches/', views.EmployeePropertyMatchesAPIView.as_view(), name='api_employee_property_matches'),
    path('employee/properties/<int:pk>/videos/', views.EmployeePropertyVideosAPIView.as_view(), name='api_employee_property_videos'),
    path('employee/properties/<int:pk>/videos/<int:video_pk>/', views.EmployeePropertyVideoDetailAPIView.as_view(), name='api_employee_property_video'),
    path('employee/alerts/', views.EmployeeAlertsAPIView.as_view(), name='api_employee_alerts'),
    path('employee/photos/copy/', views.EmployeeCopyPhotosAPIView.as_view(), name='api_employee_copy_photos'),
    path('employee/matches/', views.EmployeeSmartMatchesAPIView.as_view(), name='api_employee_smart_matches'),
    path('employee/matches/<int:pk>/', views.EmployeeMatchStatusAPIView.as_view(), name='api_employee_match_status'),
    path('employee/matches/<int:pk>/send-whatsapp/', views.EmployeeMatchSendWhatsappAPIView.as_view(), name='api_employee_match_send_whatsapp'),
    path('employee/whatsapp/status/', views.WhatsappStatusAPIView.as_view(), name='api_employee_whatsapp_status'),
    path('employee/valuation/reference/', views.ValuationReferenceAPIView.as_view(), name='api_employee_valuation_reference'),
    path('employee/sync/status/', views.SyncStatusAPIView.as_view(), name='api_employee_sync_status'),
    path('employee/sync/cities/', views.SyncCitiesAPIView.as_view(), name='api_employee_sync_cities'),
    path('employee/sync/keys/<str:source>/', views.SyncKeyAPIView.as_view(), name='api_employee_sync_key'),
    path('employee/sync/<str:task_type>/', views.SyncTaskAPIView.as_view(), name='api_employee_sync'),
]
