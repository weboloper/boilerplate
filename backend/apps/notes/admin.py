from django.contrib import admin

from apps.tenants.base import TenantAdmin

from .models import Note


@admin.register(Note)
class NoteAdmin(TenantAdmin):
    list_display = ["title", "organization", "owner", "created_at"]
    search_fields = ["title", "owner__email"]
    autocomplete_fields = ["organization", "owner"]
