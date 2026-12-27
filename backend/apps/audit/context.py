"""Değişikliği şu an kimin yaptığını tutar.

Sayfa, API ve yönetim panelinde AuditMiddleware doldurur. Boşsa kayda "Sistem" yazılır.
"""

from contextlib import contextmanager
from contextvars import ContextVar

_get_user = ContextVar("audit_user", default=None)


@contextmanager
def _use(get_user):
    token = _get_user.set(get_user)
    try:
        yield
    finally:
        _get_user.reset(token)


def acting_as(user):
    """Blok içindeki değişiklikleri bu kişi yapmış sayılır. None: Sistem."""
    return _use(lambda: user)


def acting_as_request_user(request):
    # Kişiye kayıt yazılırken bakılır: API, token'ı view'ın içinde kontrol eder
    return _use(lambda: getattr(request, "user", None))


def get_actor():
    """Giriş yapmış kişi, yoksa None."""
    get_user = _get_user.get()
    user = get_user() if get_user else None
    return user if user is not None and user.is_authenticated else None
