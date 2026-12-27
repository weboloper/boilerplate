from django.shortcuts import render

from apps.tenants.decorators import tenant_required


@tenant_required
def home(request):
    return render(request, "home.html")
