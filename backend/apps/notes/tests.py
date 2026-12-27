from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Note

User = get_user_model()


class NoteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("ali@ornek.com")
        cls.note = Note.objects.create(owner=cls.user, title="Alışveriş")
        cls.other_note = Note.objects.create(
            owner=User.objects.create_user("veli@ornek.com"), title="Başkasının notu"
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
        Note.objects.create(owner=self.user, title="Toplantı")
        response = self.client.get(reverse("notes:list"), {"q": "toplan"})
        self.assertContains(response, "Toplantı")
        self.assertNotContains(response, "Alışveriş")

    def test_page_links_keep_search(self):
        Note.objects.bulk_create(
            Note(owner=self.user, title=f"Fatura {i}") for i in range(11)
        )
        response = self.client.get(reverse("notes:list"), {"q": "fatura"})
        self.assertContains(response, "?q=fatura&amp;page=2")

    def test_create(self):
        response = self.client.post(reverse("notes:create"), {"title": "Yeni"})
        self.assertRedirects(response, reverse("notes:list"))
        self.assertTrue(Note.objects.filter(owner=self.user, title="Yeni").exists())

    def test_empty_title_is_rejected(self):
        response = self.client.post(reverse("notes:create"), {"title": ""})
        self.assertContains(response, "errorlist")
        self.assertEqual(Note.objects.filter(owner=self.user).count(), 1)

    def test_edit_and_delete(self):
        self.client.post(reverse("notes:edit", args=[self.note.pk]), {"title": "Pazar"})
        self.note.refresh_from_db()
        self.assertEqual(self.note.title, "Pazar")
        self.client.post(reverse("notes:delete", args=[self.note.pk]))
        self.assertFalse(Note.objects.filter(pk=self.note.pk).exists())

    def test_cannot_touch_notes_of_others(self):
        for name in ("edit", "delete"):
            url = reverse(f"notes:{name}", args=[self.other_note.pk])
            self.assertEqual(
                self.client.post(url, {"title": "x"}).status_code, 404, name
            )
        self.other_note.refresh_from_db()
        self.assertEqual(self.other_note.title, "Başkasının notu")
