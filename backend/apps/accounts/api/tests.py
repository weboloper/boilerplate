import re
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.utils import timezone

from ..models import ApiToken
from ..tasks import send_password_reset_email, send_signup_email

User = get_user_model()
URL = "/api/v1/accounts"
EMAIL = "ali@ornek.com"
PASSWORD = "cok-gizli-parola-42"
NEW_PASSWORD = "yeni-gizli-parola-43"


class ApiTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(EMAIL, PASSWORD)

    def post(self, path, data=None, token=None):
        headers = {"authorization": f"Bearer {token}"} if token else {}
        return self.client.post(
            f"{URL}/{path}/", data or {}, "application/json", headers=headers
        )

    def login(self, password=PASSWORD, email=EMAIL):
        return self.post("login", {"email": email, "password": password})

    def get_token(self):
        return self.login().json()["token"]

    def me_status(self, token):
        headers = {"authorization": f"Bearer {token}"}
        return self.client.get(f"{URL}/me/", headers=headers).status_code


class TokenTests(ApiTestCase):
    def test_login_returns_working_token_without_cookies(self):
        response = self.login(email="ALI@ornek.com")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["email"], EMAIL)
        self.assertFalse(response.cookies)
        self.assertEqual(self.me_status(response.json()["token"]), 200)

    def test_token_is_not_stored_in_plain_text(self):
        token = self.get_token()
        self.assertNotIn(token, ApiToken.objects.values_list("key_hash", flat=True))

    def test_me_requires_valid_token(self):
        self.assertEqual(self.client.get(f"{URL}/me/").status_code, 401)
        self.assertEqual(self.me_status("uydurma"), 401)

    def test_web_session_does_not_open_api(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(f"{URL}/me/").status_code, 401)

    def test_logout_ends_only_this_token(self):
        phone, tablet = self.get_token(), self.get_token()
        self.assertEqual(self.post("logout", token=phone).status_code, 204)
        self.assertEqual(self.me_status(phone), 401)
        self.assertEqual(self.me_status(tablet), 200)

    def test_expired_token_and_inactive_user_are_rejected(self):
        token = self.get_token()
        User.objects.update(is_active=False)
        self.assertEqual(self.me_status(token), 401)
        User.objects.update(is_active=True)
        ApiToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.me_status(token), 401)

    def test_password_change_elsewhere_ends_token(self):
        token = self.get_token()
        self.user.set_password(NEW_PASSWORD)
        self.user.save()
        self.assertEqual(self.me_status(token), 401)


class ProfileTests(ApiTestCase):
    def patch(self, data, token=None):
        headers = {"authorization": f"Bearer {token}"} if token else {}
        return self.client.patch(
            f"{URL}/me/", data, "application/json", headers=headers
        )

    def test_updates_only_sent_name_and_never_email(self):
        User.objects.update(last_name="Kaya")
        response = self.patch(
            {"first_name": "Ali", "email": "baska@ornek.com"}, self.get_token()
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["first_name"], "Ali")
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), "Ali Kaya")
        self.assertEqual(self.user.email, EMAIL)

    def test_requires_token(self):
        self.assertEqual(self.patch({"first_name": "Ali"}).status_code, 401)


class LoginLimitTests(ApiTestCase):
    def test_locks_after_five_failures_with_json(self):
        for _ in range(4):
            self.assertEqual(self.login("yanlis").status_code, 401)
        self.assertEqual(self.login("yanlis").status_code, 429)
        response = self.login()
        self.assertEqual(response.status_code, 429)
        self.assertIn("Çok fazla deneme", response.json()["detail"])

    def test_limit_is_shared_with_web(self):
        for _ in range(4):
            self.login("yanlis")
        response = self.client.post(
            "/accounts/login/", {"username": EMAIL, "password": "yanlis"}
        )
        self.assertEqual(response.status_code, 429)

    def test_successful_login_resets_counter(self):
        for _ in range(4):
            self.login("yanlis")
        self.login()
        self.assertEqual(self.login("yanlis").status_code, 401)


class PasswordTests(ApiTestCase):
    def change(self, old_password, token, new_password=NEW_PASSWORD):
        data = {"old_password": old_password, "new_password": new_password}
        return self.post("password-change", data, token)

    def test_change_replaces_all_tokens(self):
        phone, tablet = self.get_token(), self.get_token()
        response = self.change(PASSWORD, phone)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.me_status(response.json()["token"]), 200)
        self.assertEqual(self.me_status(phone), 401)
        self.assertEqual(self.me_status(tablet), 401)

    def test_change_rejects_wrong_or_weak_password(self):
        token = self.get_token()
        self.assertEqual(self.change("yanlis", token).status_code, 400)
        self.assertEqual(self.change(PASSWORD, token, "123").status_code, 400)
        self.assertEqual(self.me_status(token), 200)

    @patch.object(send_password_reset_email, "defer")
    def test_reset_request_looks_same_for_unknown_email(self, defer):
        for email in (EMAIL, "yok@ornek.com"):
            response = self.post("password-reset", {"email": email})
            self.assertEqual(response.status_code, 202)
        self.assertEqual(defer.call_count, 2)
        response = self.post("password-reset", {"email": "bozuk"})
        self.assertEqual(response.status_code, 400)

    def test_link_from_email_works_once(self):
        old_token = self.get_token()
        send_password_reset_email(email=EMAIL, domain="testserver", use_https=False)
        uid, token = re.search(
            r"/password-reset/([^/]+)/([^/\s]+)/", mail.outbox[0].body
        ).groups()
        data = {"uid": uid, "token": token, "new_password": NEW_PASSWORD}
        bad = {**data, "token": "uydurma"}
        self.assertEqual(self.post("password-reset/confirm", bad).status_code, 400)
        weak = {**data, "new_password": "123"}
        self.assertIn("new_password", self.post("password-reset/confirm", weak).json())
        self.assertEqual(self.post("password-reset/confirm", data).status_code, 204)
        self.assertEqual(self.login(NEW_PASSWORD).status_code, 200)
        self.assertEqual(self.me_status(old_token), 401)
        self.assertEqual(self.post("password-reset/confirm", data).status_code, 400)

    def test_reset_requests_are_limited(self):
        for _ in range(5):
            self.post("password-reset", {"email": EMAIL})
        response = self.post("password-reset", {"email": EMAIL})
        self.assertEqual(response.status_code, 429)


class SignupTests(ApiTestCase):
    def get_link_token(self, email):
        send_signup_email(email=email, domain="testserver", use_https=False)
        return re.search(r"/signup/([^/\s]+)/", mail.outbox[-1].body)[1]

    def test_request_looks_same_for_existing_email(self):
        for email in (EMAIL, "yeni@ornek.com"):
            response = self.post("signup", {"email": email})
            self.assertEqual(response.status_code, 202)
        self.assertEqual(User.objects.count(), 1)

    def test_link_token_creates_account_once(self):
        data = {"token": self.get_link_token("yeni@ornek.com"), "first_name": "Ayşe"}
        weak = self.post("signup/confirm", {**data, "password": "123"})
        self.assertIn("password", weak.json())
        data["password"] = PASSWORD
        response = self.post("signup/confirm", data)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["user"]["first_name"], "Ayşe")
        self.assertEqual(self.me_status(response.json()["token"]), 200)
        self.assertEqual(self.login(email="yeni@ornek.com").status_code, 200)
        self.assertEqual(self.post("signup/confirm", data).status_code, 409)

    def test_broken_token_is_rejected(self):
        data = {"token": "uydurma", "password": PASSWORD}
        self.assertEqual(self.post("signup/confirm", data).status_code, 400)
        self.assertEqual(User.objects.count(), 1)
