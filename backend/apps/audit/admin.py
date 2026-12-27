from django.contrib import admin
from django.utils.html import format_html, format_html_join

from .models import Action, AuditEntry


@admin.register(AuditEntry)
class AuditEntryAdmin(admin.ModelAdmin):
    """Yalnızca okunur: geçmiş panelden eklenemez, değiştirilemez, silinemez."""

    list_display = [
        "created_at",
        "actor_name",
        "organization_name",
        "action",
        "model_name",
        "object_name",
        "change_summary",
    ]
    list_filter = ["action", "model_name", "created_at"]
    search_fields = ["actor_name", "organization_name", "object_name"]
    fields = [
        "created_at",
        ("actor_name", "actor_id"),
        ("organization_name", "organization_id"),
        "action",
        ("model_name", "model"),
        ("object_name", "object_id"),
        "change_list",
    ]
    readonly_fields = ["change_list"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="değişen alanlar")
    def change_summary(self, entry):
        if entry.action == Action.UPDATE:
            return ", ".join(change["label"] for change in entry.changes)
        return ""

    @admin.display(description="değişiklikler")
    def change_list(self, entry):
        if entry.action == Action.UPDATE:
            rows = (
                (
                    change["label"],
                    f"{change['old'] or '(boş)'} → {change['new'] or '(boş)'}",
                )
                for change in entry.changes
            )
        else:
            rows = (
                (change["label"], change["old"] or change["new"])
                for change in entry.changes
            )
        return format_html(
            "<ul>{}</ul>", format_html_join("", "<li><b>{}:</b> {}</li>", rows)
        )
