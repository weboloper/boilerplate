from django.conf import settings
from django.http import Http404
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from ..context import TenantContext
from ..models import Membership
from ..resolver import get_api_membership


class TenantAPIView(APIView):
    """Organizasyona ait veriyle çalışan API view'ları bundan türer.

    Organizasyonu X-Organization başlığı söyler, üyelik `request.membership` içindedir.
    """

    def dispatch(self, request, *args, **kwargs):
        with TenantContext.use(None):
            return super().dispatch(request, *args, **kwargs)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)  # token ve izin kontrolü
        request.membership = get_api_membership(request)
        TenantContext.switch(request.membership.organization_id)


class OrganizationSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="organization_id")
    name = serializers.CharField(source="organization.name")

    class Meta:
        model = Membership
        fields = ["id", "name", "role"]


class OrganizationListAPIView(APIView):
    """Kişinin organizasyonları. İstemci seçtiğinin id'sini başlıkta gönderir."""

    def get(self, request):
        if not settings.MULTI_TENANT:
            raise Http404
        memberships = request.user.memberships.select_related("organization")
        return Response(OrganizationSerializer(memberships, many=True).data)
