import re
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from .lockout import get_proxied_ip
from .models import EmailRequest
from .services import create_account
from .tasks import send_password_reset_email, send_signup_email

User = get_user_model()
PASSWORD = "cok-gizli-parola-42"


class UserModelTests(TestCase):
    def test_email_is_required(self):
        with self.assertRaises(ValueError):
            User.objects.create_user("")

    def test_same_email_with_different_case_is_rejected(self):
        User.objects.create_user("ali@ornek.com", PASSWORD)
        with self.assertRaises(ValidationError):
            User(email="Ali@Ornek.com", password="x").full_clean()


class LoginTests(TestCase):
    def setUp(self):
        self.user = create_account("Ali@Ornek.com", PASSWORD)

    def login(self, email, password=PASSWORD):
        return self.client.post(
            reverse("login"), {"username": email, "password": password}
        )

    def test_home_requires_login(self):
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, f"{reverse('login')}?next=/")

    def test_login_ignores_email_case(self):
        self.assertRedirects(self.login("ALI@ornek.com"), reverse("home"))
        self.assertContains(self.client.get(reverse("home")), "ali@ornek.com")

    def test_wrong_password_is_rejected(self):
        self.assertEqual(self.login("ali@ornek.com", "yanlis").status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)


class LogoutTests(TestCase):
    def test_logout_ends_session(self):
        self.client.force_login(User.objects.create_user("ali@ornek.com", PASSWORD))
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)


class ProfileTests(TestCase):
    def setUp(self):
        self.user = create_account("ali@ornek.com", PASSWORD)

    def test_requires_login(self):
        url = reverse("profile")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_changes_name_but_not_email(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("profile"),
            {"first_name": "Ali", "last_name": "Kaya", "email": "baska@ornek.com"},
            follow=True,
        )
        self.assertContains(response, "Bilgilerin kaydedildi.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), "Ali Kaya")
        self.assertEqual(self.user.email, "ali@ornek.com")


class PasswordChangeTests(TestCase):
    new_password = "yeni-gizli-parola-43"

    def setUp(self):
        self.user = create_account("ali@ornek.com", PASSWORD)

    def change(self, old_password):
        return self.client.post(
            reverse("password_change"),
            {
                "old_password": old_password,
                "new_password1": self.new_password,
                "new_password2": self.new_password,
            },
            follow=True,
        )

    def test_requires_login(self):
        url = reverse("password_change")
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_changes_password_and_keeps_session(self):
        self.client.force_login(self.user)
        response = self.change(PASSWORD)
        self.assertRedirects(response, reverse("home"))
        self.assertContains(response, "Şifren değiştirildi.")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))

    def test_wrong_old_password_is_rejected(self):
        self.client.force_login(self.user)
        self.assertEqual(self.change("yanlis").status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))


class LockoutTests(TestCase):
    def setUp(self):
        create_account("ali@ornek.com", PASSWORD)

    def login(self, password, email="ali@ornek.com", ip="10.0.0.1", url="login"):
        return self.client.post(
            reverse(url), {"username": email, "password": password}, REMOTE_ADDR=ip
        )

    def fail(self, times, **kwargs):
        for _ in range(times):
            response = self.login("yanlis", **kwargs)
        return response

    def test_locks_after_five_failures(self):
        self.assertEqual(self.fail(4).status_code, 200)
        self.assertEqual(self.fail(1).status_code, 429)
        response = self.login(PASSWORD)
        self.assertContains(response, "Çok fazla deneme", status_code=429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_changing_email_case_does_not_bypass_limit(self):
        self.fail(3)
        self.assertEqual(self.fail(2, email="ALI@Ornek.com").status_code, 429)

    def test_same_account_can_login_from_another_ip(self):
        self.fail(5)
        self.assertRedirects(self.login(PASSWORD, ip="10.0.0.2"), reverse("home"))

    def test_successful_login_resets_counter(self):
        self.fail(4)
        self.login(PASSWORD)
        self.assertEqual(self.fail(4).status_code, 200)

    def test_admin_login_is_limited_too(self):
        self.assertEqual(self.fail(5, url="admin:login").status_code, 429)

    def test_proxied_ip_ignores_forged_addresses(self):
        request = RequestFactory().get(
            "/", headers={"x-forwarded-for": "1.1.1.1, 2.2.2.2"}
        )
        self.assertEqual(get_proxied_ip(request), "2.2.2.2")
        self.assertEqual(get_proxied_ip(RequestFactory().get("/")), "127.0.0.1")


class PasswordResetTests(TestCase):
    new_password = "yeni-gizli-parola-43"

    def setUp(self):
        self.user = create_account("ali@ornek.com", PASSWORD)

    def get_link(self):
        send_password_reset_email(
            email="Ali@Ornek.com", domain="testserver", use_https=False
        )
        return re.search(r"http://testserver(\S+)", mail.outbox[-1].body)[1]

    def set_password(self, link):
        form_url = self.client.get(link).url
        return self.client.post(
            form_url,
            {"new_password1": self.new_password, "new_password2": self.new_password},
            follow=True,
        )

    @patch.object(send_password_reset_email, "defer")
    def test_request_looks_same_for_unknown_email(self, defer):
        for email in ("ali@ornek.com", "yok@ornek.com"):
            response = self.client.post(reverse("password_reset"), {"email": email})
            self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(defer.call_count, 2)

    def test_unknown_email_gets_no_mail(self):
        send_password_reset_email(
            email="yok@ornek.com", domain="testserver", use_https=False
        )
        self.assertEqual(mail.outbox, [])

    def test_link_changes_password_once(self):
        link = self.get_link()
        response = self.set_password(link)
        self.assertRedirects(response, reverse("login"))
        self.assertContains(response, "Şifren değiştirildi")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertContains(self.client.get(link), "Link geçersiz")

    def test_reset_unlocks_account(self):
        login = {"username": "ali@ornek.com", "password": "yanlis"}
        for _ in range(5):
            response = self.client.post(reverse("login"), login)
        self.assertEqual(response.status_code, 429)
        self.set_password(self.get_link())
        login["password"] = self.new_password
        self.assertRedirects(self.client.post(reverse("login"), login), reverse("home"))


class SignupTests(TestCase):
    def get_link(self, email="yeni@ornek.com"):
        send_signup_email(email=email, domain="testserver", use_https=False)
        return re.search(r"http://testserver(\S+)", mail.outbox[-1].body)[1]

    def confirm(self, link, password=PASSWORD):
        data = {
            "first_name": "Ayşe",
            "organization_name": "Ayşe Kuaför",
            "password1": password,
            "password2": password,
        }
        return self.client.post(link, data)

    def test_no_account_until_link_is_used(self):
        response = self.client.post(reverse("signup"), {"email": "Yeni@Ornek.com"})
        self.assertRedirects(response, reverse("signup_done"))
        self.assertFalse(User.objects.exists())

    def test_link_creates_account_and_logs_in(self):
        link = self.get_link()
        self.assertContains(self.client.get(link), "yeni@ornek.com")
        self.assertRedirects(self.confirm(link), reverse("home"))
        user = User.objects.get(email="yeni@ornek.com")
        self.assertEqual(user.first_name, "Ayşe")
        self.assertTrue(user.check_password(PASSWORD))

    def test_link_cannot_change_existing_account(self):
        link = self.get_link()
        self.confirm(link)
        self.assertContains(self.confirm(link, "baska-parola-99"), "Link geçersiz")
        self.assertTrue(User.objects.get().check_password(PASSWORD))

    def test_broken_link_and_weak_password_are_rejected(self):
        broken = reverse("signup_confirm", args=["uydurma"])
        self.assertContains(self.client.get(broken), "Link geçersiz")
        self.assertEqual(self.confirm(self.get_link(), "yeni@ornek").status_code, 200)
        self.assertFalse(User.objects.exists())

    def test_existing_account_gets_login_link(self):
        User.objects.create_user("ali@ornek.com", PASSWORD)
        self.assertEqual(self.get_link("ali@ornek.com"), reverse("login"))


class EmailRequestLimitTests(TestCase):
    def setUp(self):
        self.jobs = []
        for task in (send_password_reset_email, send_signup_email):
            patcher = patch.object(
                task, "defer", side_effect=lambda **job: self.jobs.append(job)
            )
            patcher.start()
            self.addCleanup(patcher.stop)

    def request(self, email="ali@ornek.com", url="password_reset", ip="10.0.0.1"):
        return self.client.post(reverse(url), {"email": email}, REMOTE_ADDR=ip)

    def test_same_email_is_limited_across_signup_and_reset(self):
        for url in ("password_reset", "password_reset", "signup", "signup", "signup"):
            self.assertEqual(self.request(url=url).status_code, 302)
        for url in ("password_reset", "signup"):
            response = self.request("ALI@ornek.com", url=url, ip="10.0.0.2")
            self.assertContains(response, "Çok fazla istek")
        self.assertEqual(len(self.jobs), 5)

    def test_same_ip_is_limited_across_emails(self):
        for number in range(20):
            self.assertEqual(self.request(f"{number}@ornek.com").status_code, 302)
        self.assertContains(self.request("yeni@ornek.com"), "Çok fazla istek")
        response = self.request("yeni@ornek.com", ip="10.0.0.2")
        self.assertEqual(response.status_code, 302)

    def test_limit_ends_after_an_hour(self):
        for _ in range(5):
            self.request()
        EmailRequest.objects.update(created_at=timezone.now() - timedelta(minutes=61))
        self.assertEqual(self.request().status_code, 302)
        self.assertEqual(EmailRequest.objects.count(), 1)


class AdminTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("admin@ornek.com"))

    def test_user_pages_open(self):
        user = User.objects.get()
        for url in (
            reverse("admin:accounts_user_changelist") + "?q=admin",
            reverse("admin:accounts_user_change", args=[user.pk]),
            reverse("admin:accounts_user_add"),
        ):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_add_user(self):
        self.client.post(
            reverse("admin:accounts_user_add"),
            {
                "email": "Yeni@Ornek.com",
                "usable_password": "true",
                "password1": PASSWORD,
                "password2": PASSWORD,
            },
        )
        user = User.objects.get(email="yeni@ornek.com")
        self.assertTrue(user.check_password(PASSWORD))
