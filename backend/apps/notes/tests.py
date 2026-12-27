from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.tenants.context import TenantContext, TenantRequired
from apps.tenants.models import Membership, Organization

from .models import Note

User = get_user_model()


class NoteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.first() or Organization.objects.create(
            name="Ekip"
        )
        cls.user = cls.add_user("ali@ornek.com")
        cls.note = cls.add_note(cls.user, "Alışveriş")
        cls.other_note = cls.add_note(cls.add_user("veli@ornek.com"), "Başkasının notu")

    @classmethod
    def add_user(cls, email):
        user = User.objects.create_user(email)
        Membership.objects.create(organization=cls.organization, user=user)
        return user

    @classmethod
    def add_note(cls, owner, title, organization=None):
        return Note.objects.create(
            organization=organization or cls.organization, owner=owner, title=title
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_requires_login(self):
        self.client.logout()
        url = reverse("notes:list")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_list_shows_only_own_notes(self):
        response = self.client.get(reverse("notes:list"))
        self.assertContains(response, "Alışveriş")
        self.assertNotContains(response, "Başkasının notu")

    def test_search(self):
        self.add_note(self.user, "Toplantı")
        response = self.client.get(reverse("notes:list"), {"q": "toplan"})
        self.assertContains(response, "Toplantı")
        self.assertNotContains(response, "Alışveriş")

    def test_page_links_keep_search(self):
        for i in range(11):
            self.add_note(self.user, f"Fatura {i}")
        response = self.client.get(reverse("notes:list"), {"q": "fatura"})
        self.assertContains(response, "?q=fatura&amp;page=2")

    def test_create(self):
        response = self.client.post(reverse("notes:create"), {"title": "Yeni"})
        self.assertRedirects(response, reverse("notes:list"))
        note = Note.all_objects.get(title="Yeni")
        self.assertEqual(note.owner, self.user)
        self.assertEqual(note.organization, self.organization)

    def test_empty_title_is_rejected(self):
        response = self.client.post(reverse("notes:create"), {"title": ""})
        self.assertContains(response, "errorlist")
        self.assertEqual(Note.all_objects.filter(owner=self.user).count(), 1)

    def test_edit_and_delete(self):
        self.client.post(reverse("notes:edit", args=[self.note.pk]), {"title": "Pazar"})
        self.note.refresh_from_db()
        self.assertEqual(self.note.title, "Pazar")
        self.client.post(reverse("notes:delete", args=[self.note.pk]))
        self.assertFalse(Note.all_objects.filter(pk=self.note.pk).exists())

    def assert_cannot_touch(self, note):
        title = note.title
        for name in ("edit", "delete"):
            url = reverse(f"notes:{name}", args=[note.pk])
            self.assertEqual(
                self.client.post(url, {"title": "x"}).status_code, 404, name
            )
        note.refresh_from_db()
        self.assertEqual(note.title, title)

    def test_cannot_touch_notes_of_others(self):
        self.assert_cannot_touch(self.other_note)

    @override_settings(MULTI_TENANT=True)
    def test_own_note_in_another_organization_is_hidden_until_switch(self):
        other = Organization.objects.create(name="Diğer")
        Membership.objects.create(organization=other, user=self.user)
        note = self.add_note(self.user, "Diğer işletmenin notu", other)
        self.client.post(reverse("tenants:switch", args=[self.organization.pk]))
        self.assertNotContains(self.client.get(reverse("notes:list")), note.title)
        self.assert_cannot_touch(note)
        self.client.post(reverse("tenants:switch", args=[other.pk]))
        response = self.client.get(reverse("notes:list"))
        self.assertContains(response, note.title)
        self.assertNotContains(response, "Alışveriş")

    def test_reverse_relations_do_not_leak(self):
        other = Organization.objects.create(name="Diğer")
        self.add_note(self.user, "Diğer işletmenin notu", other)
        with TenantContext.use(self.organization):
            self.assertFalse(other.note_set.exists())
            self.assertEqual(list(self.user.notes.all()), [self.note])
        with self.assertRaises(TenantRequired):
            self.user.notes.count()

    def test_admin_sees_all_organizations(self):
        other = Organization.objects.create(name="Diğer")
        note = self.add_note(self.user, "Diğer işletmenin notu", other)
        self.client.force_login(User.objects.create_superuser("admin@ornek.com"))
        response = self.client.get(reverse("admin:notes_note_changelist"))
        self.assertContains(response, "Alışveriş")
        self.assertContains(response, note.title)
        url = reverse("admin:notes_note_change", args=[note.pk])
        self.assertContains(self.client.get(url), note.title)
        data = {"organization": other.pk, "owner": self.user.pk, "title": "Düzeltildi"}
        self.assertRedirects(
            self.client.post(url, data), reverse("admin:notes_note_changelist")
        )
        self.client.post(reverse("admin:notes_note_add"), {**data, "title": "Eklendi"})
        self.assertEqual(Note.all_objects.filter(organization=other).count(), 2)
        url = reverse("admin:notes_note_delete", args=[note.pk])
        self.client.post(url, {"post": "yes"})
        self.assertFalse(Note.all_objects.filter(pk=note.pk).exists())
