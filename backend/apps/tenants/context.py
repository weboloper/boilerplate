"""Kodun şu an hangi organizasyon için çalıştığını tutar.

Sayfalarda TenantMiddleware, API'de TenantAPIView, arka plan işlerinde tenant_task
doldurur. TenantModel sorguları buraya bakar.
"""

from contextlib import contextmanager
from contextvars import ContextVar

_current = ContextVar("tenant", default=None)
_ALL = object()


class TenantRequired(Exception):
    """Organizasyon belli değilken organizasyona ait veriye erişildi."""


class TenantContext:
    @staticmethod
    def get_id():
        """Geçerli organizasyonun id'si, yoksa None."""
        value = _current.get()
        return None if value is _ALL else value

    @classmethod
    def require_id(cls):
        organization_id = cls.get_id()
        if organization_id is None:
            raise TenantRequired(
                "Hangi organizasyon için çalıştığı belli değil. Sayfada @tenant_required, "
                "API'de TenantAPIView, arka plan işinde @tenant_task kullan ya da kodu "
                "`with TenantContext.use(organization):` içine al."
            )
        return organization_id

    @staticmethod
    def is_unscoped():
        return _current.get() is _ALL

    @staticmethod
    @contextmanager
    def use(organization):
        """Organizasyon ya da id'si alır, blok bitince önceki hale döner."""
        token = _current.set(getattr(organization, "pk", organization))
        try:
            yield
        finally:
            _current.reset(token)

    @staticmethod
    def switch(organization):
        """Yalnızca açık bir use() bloğunun içinde: blok bitince o da geri alınır."""
        _current.set(getattr(organization, "pk", organization))

    @staticmethod
    @contextmanager
    def unscoped():
        """Bilerek bütün organizasyonlar. Yönetim paneli gibi yerler içindir."""
        token = _current.set(_ALL)
        try:
            yield
        finally:
            _current.reset(token)
