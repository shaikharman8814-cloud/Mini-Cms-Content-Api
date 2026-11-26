"""Top-level URLs: the demo page, the admin, and the JSON API."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from pages.views import demo_page

urlpatterns = [
    path("", demo_page, name="demo"),
    path("admin/", admin.site.urls),
    path("api/", include("pages.urls")),
]

# Uploaded images: runserver serves /media/... while DEBUG is on.
# A real server (nginx, WhiteNoise, a bucket) serves them in production.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
