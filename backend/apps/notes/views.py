"""Örnek modül: arama, sayfalama ve form. Herkes yalnızca kendi notlarını görür.

Organizasyona göre süzmeyi Note.objects kendisi yapar, owner süzgeci onun üstünedir.
"""

from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.tenants.decorators import tenant_required

from .forms import NoteForm
from .models import Note


@tenant_required
def note_list(request):
    query = request.GET.get("q", "").strip()
    notes = Note.objects.filter(owner=request.user)
    if query:
        notes = notes.filter(title__icontains=query)
    page_obj = Paginator(notes, 10).get_page(request.GET.get("page"))
    return render(request, "notes/list.html", {"page_obj": page_obj, "query": query})


@tenant_required
def note_create(request):
    form = NoteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.instance.owner = request.user
        form.save()
        messages.success(request, "Not eklendi.")
        return redirect("notes:list")
    return render(request, "notes/form.html", {"form": form})


@tenant_required
def note_edit(request, pk):
    note = get_object_or_404(Note, pk=pk, owner=request.user)
    form = NoteForm(request.POST or None, instance=note)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Not kaydedildi.")
        return redirect("notes:list")
    return render(request, "notes/form.html", {"form": form})


@tenant_required
@require_POST
def note_delete(request, pk):
    get_object_or_404(Note, pk=pk, owner=request.user).delete()
    messages.success(request, "Not silindi.")
    return redirect("notes:list")
