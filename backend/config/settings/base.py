"""Bütün ortamlarda ortak ayarlar. Ortama göre değişenler dev.py ve prod.py içindedir."""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parents[2]  # backend/
ROOT_DIR = BASE_DIR.parent  # depo kökü

env = environ.Env()
env.read_env(ROOT_DIR / ".env")  # dosya yoksa (canlıda) ortam değişkenleri kullanılır

SITE_NAME = env("SITE_NAME", default="Boilerplate")
SECRET_KEY = env("SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = []

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "axes",
    "rest_framework",
    "django_tailwind_cli",
    # Kendi modüllerimiz
    "apps.core",
    "apps.accounts",
    "apps.tenants",
    "apps.audit",
    "apps.notes",  # örnek modül, silmek için README'ye bak
]

MIDDLEWARE = [
    "apps.core.middleware.HealthCheckMiddleware",  # en üstte kalmalı
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.audit.middleware.AuditMiddleware",  # Tenant'tan önce, o da kayıt açabilir
    "apps.tenants.middleware.TenantMiddleware",  # girişten (Authentication) sonra
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",  # en altta kalmalı
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.site",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL")}

# True: her kayıt olan kendi organizasyonunu açar, veriler birbirinden ayrıdır.
# False: herkes otomatik açılan tek organizasyondadır, organizasyon ekranları görünmez.
# Varsayılan True: ayar canlıda unutulursa müşteriler aynı organizasyona düşmesin.
MULTI_TENANT = env.bool("MULTI_TENANT", default=True)

# Kullanıcı ve giriş
AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"
PASSWORD_RESET_TIMEOUT = 60 * 60  # sıfırlama linki 1 saat geçerli
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",  # en üstte kalmalı
    "django.contrib.auth.backends.ModelBackend",
]

# Giriş denemesi sınırı: aynı e-posta ve IP'den 5 yanlış şifre, 15 dakika bekletir
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_RESET_COOL_OFF_ON_FAILURE_DURING_LOCKOUT = False
AXES_USERNAME_FORM_FIELD = "username"
AXES_USERNAME_CALLABLE = "apps.accounts.lockout.get_email"
AXES_LOCKOUT_CALLABLE = "apps.accounts.lockout.locked_response"
AXES_DISABLE_ACCESS_LOG = True  # başarılı girişlerin kaydını tutma

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{name}"}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]

# API: her adres varsayılan olarak giriş ister
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.accounts.api.authentication.ApiTokenAuthentication"
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

# Dil ve saat
LANGUAGE_CODE = "tr"
TIME_ZONE = "Europe/Istanbul"
USE_I18N = True
USE_TZ = True

# CSS, JS, görseller
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Tailwind: styles/app.css dosyasından static/css/tailwind.css üretir
TAILWIND_CLI_VERSION = "4.3.5"
TAILWIND_CLI_SRC_CSS = "styles/app.css"

# E-posta: varsayılan olarak terminale yazar, prod.py gerçek sunucuyu tanımlar
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="webmaster@localhost")
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}

# Arka plan işleri: PostgreSQL'de Procrastinate kuyruğuna girer, worker çalıştırır.
# SQLite'ta ya da USE_DB_TASKS=False ise worker gerekmez, iş çağrıldığı anda çalışır.
USE_DB_TASKS = "postgresql" in DATABASES["default"]["ENGINE"] and env.bool(
    "USE_DB_TASKS", default=True
)
if USE_DB_TASKS:
    INSTALLED_APPS += ["procrastinate.contrib.django"]
    WORKER_POLL_INTERVAL = env.float("WORKER_POLL_INTERVAL", default=5)
    HEARTBEAT_INTERVAL = max(10, WORKER_POLL_INTERVAL)
    PROCRASTINATE_WORKER_DEFAULTS = {
        "concurrency": env.int("WORKER_CONCURRENCY", default=3),
        "fetch_job_polling_interval": WORKER_POLL_INTERVAL,
        # Worker "ayaktayım" kaydını bu arayla yazar, 3 kez yazmazsa kapanmış sayılır
        "update_heartbeat_interval": HEARTBEAT_INTERVAL,
        "stalled_worker_timeout": HEARTBEAT_INTERVAL * 3,
        "delete_jobs": "successful",  # başarıyla bitenler silinir, hatalılar kalır
    }
# Kuyruk PostgreSQL'dedir, Redis gerekmez. İleride Redis kurarsan cache (CACHES) için
# kullan, Procrastinate kuyruğu Redis'e taşınamaz.

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "{levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django": {"level": "INFO"},
        "procrastinate.blueprints": {"level": "WARNING"},
        "axes": {"level": "WARNING"},
    },
}
