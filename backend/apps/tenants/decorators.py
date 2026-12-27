from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect


def tenant_required(view):
    """Giriş ve organizasyon ister. Organizasyonu olmayan, açma sayfasına gider."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.membership is None:
            return redirect("tenants:create")
        return view(request, *args, **kwargs)

    return wrapper


def manager_required(view):
    """tenant_required gibi, ayrıca sahip ya da yönetici olmayı ister."""

    @wraps(view)
    @tenant_required
    def wrapper(request, *args, **kwargs):
        if not request.membership.assignable_roles:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def multi_tenant_only(view):
    """MULTI_TENANT=False iken sayfa yokmuş gibi davranır."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not settings.MULTI_TENANT:
            raise Http404
        return view(request, *args, **kwargs)

    return wrapper
