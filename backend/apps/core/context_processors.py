from django.conf import settings


def site(request):
    return {"SITE_NAME": settings.SITE_NAME, "MULTI_TENANT": settings.MULTI_TENANT}
