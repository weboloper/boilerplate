from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from ..services import get_api_token


class ApiTokenAuthentication(BaseAuthentication):
    """Authorization: Bearer <token>"""

    def authenticate(self, request):
        scheme, _, key = get_authorization_header(request).partition(b" ")
        if scheme.lower() != b"bearer":
            return None
        token = get_api_token(key.decode("latin-1").strip())
        if token is None:
            raise AuthenticationFailed("Oturum geçersiz veya süresi dolmuş.")
        return token.user, token

    def authenticate_header(self, request):
        return "Bearer"
