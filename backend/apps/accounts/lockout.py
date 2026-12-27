"""Giriş denemesi sınırının (django-axes) kimi saydığını belirler."""

from django.shortcuts import render

from .managers import UserManager


def get_email(request, credentials):
    # Ali@x.com ile ali@x.com ayrı sayılırsa sınır aşılabilir
    data = credentials or request.POST
    return UserManager.normalize_email(data.get("username") or data.get("email"))


def get_proxied_ip(request):
    """Canlıda ziyaretçinin IP'si. En sağdaki adresi proxy yazar, taklit edilemez.

    Önüne Cloudflare gibi ikinci bir proxy koyarsan burayı güncelle.
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.rpartition(",")[2].strip() or request.META["REMOTE_ADDR"]


def locked_response(request, response, credentials):
    if request.path.startswith("/api/"):
        return response  # API kendi JSON yanıtını verir
    return render(request, "accounts/locked.html", status=429)
