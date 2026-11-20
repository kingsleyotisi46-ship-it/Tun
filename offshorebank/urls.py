from django.contrib import admin
from banking import views
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path("admin/admin-app-sw.js", views.admin_root_service_worker_view, name="admin_root_service_worker"),
    path("django-admin/", admin.site.urls),
    path("", include("core.urls")),
    path("", include("banking.urls")),
]

handler404 = "core.views.error_404"
handler500 = "core.views.error_500"

# Serve media files only in development (R2 serves directly in production)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
