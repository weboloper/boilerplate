from functools import wraps
from inspect import iscoroutinefunction

from .context import TenantContext


def tenant_task(func):
    """Organizasyona ait arka plan işi. `@app.task` satırının altına yazılır.

        @app.task(retry=3)
        @tenant_task
        def send_report(note_id): ...

        send_report.defer(organization_id=TenantContext.require_id(), note_id=5)

    İşin içinde TenantModel sorguları yalnızca o organizasyonu görür.
    """
    if iscoroutinefunction(func):
        raise TypeError("tenant_task yalnızca normal (async olmayan) işler içindir.")

    @wraps(func)
    def wrapper(*args, organization_id, **kwargs):
        with TenantContext.use(organization_id):
            return func(*args, **kwargs)

    return wrapper
