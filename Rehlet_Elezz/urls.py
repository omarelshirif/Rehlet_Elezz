from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

# urlpatterns = [
#     path('admin/', admin.site.urls),
#     path('properties/', include('listings.urls')),
# ] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('listings.api.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
