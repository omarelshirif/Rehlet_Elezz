from django.urls import path
from .views import PropertyListView, submit_inquiry, PropertyDetailView

urlpatterns = [
    path('', PropertyListView.as_view(), name='property_list'),
    path('submit-inquiry/<int:property_id>/', submit_inquiry, name='submit_inquiry'),
    path('<int:pk>/', PropertyDetailView.as_view(), name='property_detail'),
]