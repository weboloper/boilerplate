"""Modeldeki değişiklikleri denetim kaydına yazar.

    @audited
    class Customer(TenantModel): ...

Django sinyalleriyle çalışır: save() ve delete() yakalanır, QuerySet.update() ve
bulk_create() gibi toplu işlemler yakalanmaz.
"""

from datetime import datetime

from django.apps import apps
from django.db.models.signals import post_save, pre_delete, pre_save
from django.utils import timezone

from apps.tenants.context import TenantContext

from .context import get_actor

SYSTEM = "Sistem"
HIDDEN = "(gizli)"
# Adında bunlardan biri geçen alanın değeri hiçbir zaman yazılmaz
SECRET_WORDS = ("password", "secret", "token", "hash", "api_key", "sifre", "parola")


def audited(model=None, *, deletes_only=False, hide=()):
    """deletes_only: yalnızca silmeler. hide: değeri yazılmayacak gizli alanlar."""

    def decorate(model):
        if model._meta.abstract:
            raise TypeError("@audited abstract modele değil, ondan türeyene yazılır.")
        for name in hide:
            model._meta.get_field(name)  # yazım hatası gizli değeri açığa çıkarmasın
        model._audit_hide = frozenset(hide)
        if not deletes_only:
            pre_save.connect(_before_save, sender=model)
            post_save.connect(_after_save, sender=model)
        pre_delete.connect(_before_delete, sender=model)
        return model

    return decorate(model) if model else decorate


def _before_save(sender, instance, raw, using, **kwargs):
    if not raw:  # raw: loaddata
        instance._audit_old = _read(sender, instance.pk, using)


def _after_save(sender, instance, created, raw, using, **kwargs):
    if raw:
        return
    old = instance.__dict__.pop("_audit_old", None)
    new = _read(sender, instance.pk, using)
    if created or old is None:
        _write("create", sender, instance, using, new=new)
    elif old != new:
        _write("update", sender, instance, using, old=old, new=new)


def _before_delete(sender, instance, using, **kwargs):
    # Silmeden önce yazılır, çünkü adlar için bağlı kayıtlar da gerekir. İkisi aynı
    # transaction içindedir: silme başarısız olursa bu kayıt da geri alınır.
    old = _read(sender, instance.pk, using)
    if old is not None:
        _write("delete", sender, instance, using, old=old)


def _fields(model):
    for field in model._meta.concrete_fields:
        if not field.primary_key and not getattr(field, "auto_now", False):
            yield field


def _read(model, pk, using):
    """Kaydın veritabanındaki değerleri. Nesnedekiler henüz kaydedilmemiş olabilir."""
    if pk is None:
        return None
    names = [field.attname for field in _fields(model)]
    return model._base_manager.using(using).filter(pk=pk).values(*names).first()


def _write(action, model, instance, using, old=None, new=None):
    AuditEntry = apps.get_model("audit", "AuditEntry")
    actor = get_actor()
    organization_id, organization_name = _get_organization(instance, using)
    AuditEntry.objects.using(using).create(
        actor_id="" if actor is None else str(actor.pk or ""),
        actor_name=SYSTEM if actor is None else actor.get_username()[:255],
        organization_id=organization_id,
        organization_name=organization_name,
        action=action,
        model=model._meta.label_lower,
        model_name=str(model._meta.verbose_name)[:255],
        object_id=str(instance.pk),
        object_name=str(instance)[:255],
        changes=_get_changes(model, old or {}, new or {}, using),
    )


def _get_organization(instance, using):
    """Kaydın organizasyonu, kayıtta yoksa o an geçerli olan."""
    Organization = apps.get_model("tenants", "Organization")
    if isinstance(instance, Organization):
        return str(instance.pk), instance.name
    pk = getattr(instance, "organization_id", None) or TenantContext.get_id()
    if pk is None:
        return "", ""
    names = Organization.objects.using(using).filter(pk=pk)
    return str(pk), names.values_list("name", flat=True).first() or ""


def _get_changes(model, old, new, using):
    changes = []
    for field in _fields(model):
        before, after = old.get(field.attname), new.get(field.attname)
        if before == after or (before in (None, "") and after in (None, "")):
            continue
        changes.append(
            {
                "field": field.name,
                "label": str(field.verbose_name),
                "old": _to_text(model, field, before, using),
                "new": _to_text(model, field, after, using),
            }
        )
    return changes


def _to_text(model, field, value, using):
    """Değerin yıllar sonra da okunabilir hali: id yerine ad, kod yerine etiket."""
    if value in (None, ""):
        return ""
    if field.name in model._audit_hide or any(
        word in field.name.lower() for word in SECRET_WORDS
    ):
        return HIDDEN
    if field.is_relation:
        target = {field.target_field.attname: value}
        related = field.related_model._base_manager.using(using).filter(**target)
        return f"{related.first() or '?'} (no: {value})"
    if field.choices:
        return str(dict(field.flatchoices).get(value, value))
    if isinstance(value, bool):
        return "Evet" if value else "Hayır"
    if isinstance(value, datetime) and timezone.is_aware(value):
        return f"{timezone.localtime(value):%d.%m.%Y %H:%M:%S}"
    return str(value)
