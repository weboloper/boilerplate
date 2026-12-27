"""Arka plan işlerinin tek giriş noktası: `from apps.core.jobs import app`.

USE_DB_TASKS açıksa `app` Procrastinate'in kendisidir. Kapalıysa (SQLite) aynı
yazımı kabul eden aşağıdaki küçük karşılığıdır: iş kuyruğa girmez, o anda çalışır.
"""

import json
import logging

from django.conf import settings

from apps.audit.context import acting_as
from apps.tenants.context import TenantContext

logger = logging.getLogger(__name__)


class ImmediateTask:
    def __init__(self, func):
        self.func = func
        self.name = f"{func.__module__}.{func.__qualname__}"

    def __call__(self, *args, **kwargs):
        return self.func(*args, **kwargs)

    def defer(self, **kwargs):
        """İşi hemen çalıştırır. Hata loga yazılır, çağıran sayfa çökmez."""
        try:
            # Kuyruktaki gibi yalnızca JSON'a çevrilebilen değerler kabul edilir
            job = json.loads(json.dumps(kwargs))
            # Worker sayfanın kişisini ve organizasyonunu bilmez, burada da bilmesin: iş
            # onları kendisi almalı (tenant_task, acting_as), yoksa yalnızca SQLite'ta çalışırdı
            with TenantContext.use(None), acting_as(None):
                self.func(**job)
        except Exception:
            logger.exception("%s hata verdi", self.name)

    def configure(self, schedule_at=None, schedule_in=None, **options):
        if schedule_at or schedule_in:
            return SkippedJob(self.name)
        return self


class SkippedJob:
    """İleri tarihli iş. Bekletecek worker yok, erken çalışması da yanlış olur."""

    def __init__(self, name):
        self.name = name

    def defer(self, **kwargs):
        logger.warning("%s ileri tarihli, worker olmadığı için çalışmadı", self.name)


class ImmediateApp:
    def task(self, func=None, **options):
        """retry, queue gibi seçenekler kabul edilir ama worker'sız etkisi yoktur."""
        return ImmediateTask(func) if func else ImmediateTask

    def periodic(self, **options):
        """Zamanlanmış iş worker'sız kendiliğinden başlamaz."""
        return lambda task: task


if settings.USE_DB_TASKS:
    from procrastinate.contrib.django import app
else:
    app = ImmediateApp()

__all__ = ["app"]
