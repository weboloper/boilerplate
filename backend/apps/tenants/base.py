"""Organizasyona ait tabloların ortak temeli.

    class Customer(TenantModel):
        name = models.CharField(max_length=200)

`Customer.objects` yalnızca geçerli organizasyonun kayıtlarını görür. Organizasyon
belli değilse hepsini döndürmek yerine TenantRequired hatası verir.
"""

from django.contrib import admin
from django.db import models

from apps.core.models import TimeStampedModel

from .context import TenantContext, TenantRequired
from .models import Organization


class IsCurrentTenant(models.Func):
    """Organizasyona, sorgu yazıldığında değil veritabanına giderken bakar.

    Böylece form sınıfındaki gibi başta bir kez yazılan sorgular da doğru süzülür.
    """

    output_field = models.BooleanField()

    def as_sql(self, compiler, connection):
        if TenantContext.is_unscoped():
            return "1 = 1", []
        column, params = compiler.compile(self.source_expressions[0])
        return f"{column} = %s", [*params, TenantContext.require_id()]


class TenantQuerySet(models.QuerySet):
    def bulk_create(self, objs, *args, **kwargs):
        objs = list(objs)
        for obj in objs:
            obj.set_organization()
        return super().bulk_create(objs, *args, **kwargs)


class TenantManager(models.Manager.from_queryset(TenantQuerySet)):
    def get_queryset(self):
        queryset = super().get_queryset()
        if TenantContext.is_unscoped():
            return queryset
        return queryset.filter(IsCurrentTenant("organization_id"))


class TenantModel(TimeStampedModel):
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, verbose_name="organizasyon"
    )

    objects = TenantManager()
    # Bütün organizasyonlar. Sayfa ve API kodunda kullanma, veri sızdırır.
    all_objects = models.Manager()

    class Meta:
        abstract = True

    def set_organization(self):
        """Boşsa geçerli organizasyonu yazar, başkasına kayıt yapılmasını engeller."""
        if self.organization_id is None:
            self.organization_id = TenantContext.require_id()
        elif TenantContext.get_id() not in (None, self.organization_id):
            raise TenantRequired("Kayıt, geçerli organizasyona ait değil.")

    def save(self, *args, **kwargs):
        self.set_organization()
        super().save(*args, **kwargs)

    def validate_constraints(self, exclude=None):
        # Formda organizasyon alanı olmaz, Django da bu yüzden "bir organizasyonda aynı
        # ad iki kez olamaz" gibi kuralları atlar. Alanı doldurup kuralı işletiyoruz.
        if self.organization_id is None:
            self.organization_id = TenantContext.get_id()
        if self.organization_id is not None:
            exclude = set(exclude or ()) - {"organization"}
        super().validate_constraints(exclude=exclude)


class TenantAdmin(admin.ModelAdmin):
    """Yönetim panelinde bütün organizasyonların kayıtlarını gösterir."""

    def get_queryset(self, request):
        with TenantContext.unscoped():
            return super().get_queryset(request)

    def changelist_view(self, request, extra_context=None):
        with TenantContext.unscoped():
            return super().changelist_view(request, extra_context)

    def changeform_view(self, request, *args, **kwargs):
        with TenantContext.unscoped():
            return super().changeform_view(request, *args, **kwargs)
