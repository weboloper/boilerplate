from django.http import HttpResponse


class HealthCheckMiddleware:
    """/healthz/ isteğini, alan adı ve https kontrollerine takılmadan yanıtlar.

    Railway ve Coolify uygulamanın ayakta olduğunu bu adresten anlar.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == "/healthz/":
            return HttpResponse("ok", content_type="text/plain")
        return self.get_response(request)
