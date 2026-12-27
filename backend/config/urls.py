from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from apps.core.views import home

admin.site.site_header = admin.site.site_title = settings.SITE_NAME

urlpatterns = [
    path("", home, name="home"),
    path("accounts/", include("apps.accounts.urls")),
    path("organizations/", include("apps.tenants.urls")),
    path("notes/", include("apps.notes.urls")),
    path("api/v1/accounts/", include("apps.accounts.api.urls")),
    path("api/v1/organizations/", include("apps.tenants.api.urls")),
    path("admin/", admin.site.urls),
]
