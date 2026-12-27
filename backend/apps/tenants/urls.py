from django.urls import path

from . import views
from .decorators import multi_tenant_only

app_name = "tenants"
urlpatterns = [
    path("new/", multi_tenant_only(views.organization_create), name="create"),
    path(
        "<int:pk>/switch/", multi_tenant_only(views.organization_switch), name="switch"
    ),
    path("members/", multi_tenant_only(views.member_list), name="members"),
    path("members/<int:pk>/role/", multi_tenant_only(views.member_role), name="role"),
    path(
        "members/<int:pk>/remove/",
        multi_tenant_only(views.member_remove),
        name="remove",
    ),
    path(
        "invitations/<int:pk>/cancel/",
        multi_tenant_only(views.invitation_cancel),
        name="invitation_cancel",
    ),
    path(
        "invitations/<token>/", multi_tenant_only(views.invitation), name="invitation"
    ),
]
