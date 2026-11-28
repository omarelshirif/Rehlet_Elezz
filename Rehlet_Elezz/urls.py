import re

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve


def media(request, path):
    return serve(request, path, document_root=settings.MEDIA_ROOT)


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('listings.api.urls')),
]

# Photos and videos kept on this PC's disk have nothing else to serve them, so Django does,
# whatever DEBUG is: static() serves them only while it is on, and turning it off would
# take every photo off the site. With a storage bucket the files aren't here to serve.
if settings.STORAGES['default']['BACKEND'] == 'django.core.files.storage.FileSystemStorage':
    urlpatterns.append(re_path(rf"^{re.escape(settings.MEDIA_URL.lstrip('/'))}(?P<path>.*)$", media))
