from .context import TenantContext
from .resolver import get_web_membership

# API kimliği token'dan alır (TenantAPIView), yönetim paneli organizasyona bağlı değildir
SKIPPED_PATHS = ("/api/", "/admin/")


class TenantMiddleware:
    """Giriş yapan kişinin organizasyonunu istek boyunca geçerli kılar.

    Üyelik (organizasyon ve rol) sayfalarda `request.membership` içindedir.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.membership = None
        if not request.path.startswith(SKIPPED_PATHS) and request.user.is_authenticated:
            request.membership = get_web_membership(request)
        organization_id = request.membership and request.membership.organization_id
        with TenantContext.use(organization_id):
            return self.get_response(request)
