from .context import acting_as_request_user


class AuditMiddleware:
    """İstek boyunca yapılan değişikliklere giriş yapan kişiyi yazdırır."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        with acting_as_request_user(request):
            return self.get_response(request)
