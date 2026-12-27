"""Canlı ortam. Değerler Railway veya Coolify panelindeki ortam değişkenlerinden gelir."""

import logging

from .base import *
from .base import DATABASES, MIDDLEWARE, env

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = [f"https://{host}" for host in ALLOWED_HOSTS]

DATABASES["default"]["CONN_MAX_AGE"] = 60
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

# SSL'i platformun proxy'si sonlandırır, isteğin https olduğunu bu başlıkla bildirir
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
AXES_CLIENT_IP_CALLABLE = "apps.accounts.lockout.get_proxied_ip"
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=3600)
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# Statik dosyaları WhiteNoise sunar (SecurityMiddleware'in hemen ardında olmalı)
MIDDLEWARE.insert(
    MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1,
    "whitenoise.middleware.WhiteNoiseMiddleware",
)
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

# EMAIL_HOST tanımlı değilse e-postalar yalnızca loga yazılır
if env("EMAIL_HOST", default=""):
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": env("EMAIL_HOST"),
                "port": env.int("EMAIL_PORT", default=587),
                "username": env("EMAIL_HOST_USER", default=""),
                "password": env("EMAIL_HOST_PASSWORD", default=""),
                "use_tls": env.bool("EMAIL_USE_TLS", default=True),
                "timeout": 10,
            },
        }
    }

# Hata takibi: SENTRY_DSN tanımlı değilse kapalıdır
if env("SENTRY_DSN", default=""):
    import sentry_sdk
    from sentry_sdk.integrations.logging import LoggingIntegration

    sentry_sdk.init(
        dsn=env("SENTRY_DSN"),
        # Arka plan işlerinin hataları loga yazılır, Sentry'ye buradan ulaşır
        integrations=[
            LoggingIntegration(
                level=None, event_level=logging.ERROR, breadcrumb_level=logging.WARNING
            )
        ],
        # Şifre ve kişisel veri Sentry'ye gitmesin
        data_collection={
            "user_info": False,
            "http_bodies": [],
            "cookies": {"mode": "off"},
            "stack_frame_variables": False,
            "database_query_data": False,
            "queues": False,
        },
    )
