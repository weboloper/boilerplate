import re
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.db import connection, models
from django.test import (
    RequestFactory,
    SimpleTestCase,
    TestCase,
    TransactionTestCase,
    override_settings,
)
from django.test.utils import isolate_apps
from django.urls import reverse
from django.utils import timezone
from rest_framework.response import Response

from apps.accounts.services import create_account, create_api_token
from apps.core.jobs import ImmediateApp, app
from apps.core.tests import run_worker

from .api.views import TenantAPIView
from .base import TenantModel
from .context import TenantContext, TenantRequired
from .jobs import tenant_task
from .models import Invitation, Membership, Organization, Role
from .services import create_organization
from .tasks import send_invitation_email

User = get_user_model()
PASSWORD = "cok-gizli-parola-42"


class ContextTests(SimpleTestCase):
    def test_context_is_restored_even_after_error(self):
        with TenantContext.use(1):
            with self.assertRaises(ValueError), TenantContext.use(2):
                TenantContext.switch(3)
                raise ValueError
            self.assertEqual(TenantContext.get_id(), 1)
        self.assertIsNone(TenantContext.get_id())
        with self.assertRaises(TenantRequired):
            TenantContext.require_id()


class IsolationTests(TransactionTestCase):
    """TenantModel'in veri sızdırmadığını, yalnızca testte var olan iki tabloyla dener."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with isolate_apps("apps.tenants"):

            class Branch(TenantModel):
                name = models.CharField(max_length=50)

                class Meta:
                    app_label = "tenants"
                    constraints = [
                        models.UniqueConstraint(
                            fields=["organization", "name"], name="unique_branch"
                        )
                    ]

            class Employee(TenantModel):
                branch = models.ForeignKey(Branch, on_delete=models.CASCADE)

                class Meta:
                    app_label = "tenants"

            # Gerçek formlar gibi: sınıf, organizasyon henüz belli değilken yazılır
            class BranchForm(forms.ModelForm):
                class Meta:
                    model = Branch
                    fields = ["name"]

            class EmployeeForm(forms.ModelForm):
                class Meta:
                    model = Employee
                    fields = ["branch"]

        cls.Branch, cls.Employee = Branch, Employee
        cls.BranchForm, cls.EmployeeForm = BranchForm, EmployeeForm

    def setUp(self):
        with connection.schema_editor() as editor:
            editor.create_model(self.Branch)
            editor.create_model(self.Employee)
        self.a = Organization.objects.create(name="A")
        self.b = Organization.objects.create(name="B")
        self.branch_a = self.Branch.objects.create(organization=self.a, name="Merkez")
        self.branch_b = self.Branch.objects.create(organization=self.b, name="Merkez")

    def tearDown(self):
        with connection.schema_editor() as editor:
            editor.delete_model(self.Employee)
            editor.delete_model(self.Branch)

    def test_query_without_organization_fails(self):
        for query in (
            lambda: list(self.Branch.objects.all()),
            lambda: self.Branch.objects.count(),
            lambda: self.Branch.objects.filter(pk=self.branch_a.pk).exists(),
            lambda: self.Branch.objects.update(name="x"),
            lambda: self.Branch.objects.all().delete(),
            lambda: self.Branch.objects.create(name="x"),
            lambda: self.Branch.objects.bulk_create([self.Branch(name="x")]),
        ):
            with self.assertRaises(TenantRequired):
                query()
        self.assertEqual(self.Branch.all_objects.count(), 2)

    def test_other_organization_is_invisible(self):
        with TenantContext.use(self.a):
            self.assertEqual(list(self.Branch.objects.all()), [self.branch_a])
            with self.assertRaises(self.Branch.DoesNotExist):
                self.Branch.objects.get(pk=self.branch_b.pk)
            self.assertEqual(self.Branch.objects.exclude(name="x").count(), 1)
            self.assertEqual(
                self.Branch.objects.filter(
                    models.Q(name="x") | models.Q(pk=self.branch_b.pk)
                ).count(),
                0,
            )
            self.Branch.objects.update(name="Yeni")
            self.Branch.objects.all().delete()
        self.assertEqual(self.Branch.all_objects.get().name, "Merkez")

    def test_organization_is_read_when_query_runs(self):
        with TenantContext.use(self.a):
            queryset = self.Branch.objects.all()
        with TenantContext.use(self.b):
            self.assertEqual(list(queryset.all()), [self.branch_b])
        with self.assertRaises(TenantRequired):
            list(queryset.all())

    def test_new_records_get_current_organization(self):
        with TenantContext.use(self.a):
            self.assertEqual(self.Branch.objects.create(name="x").organization, self.a)
            self.Branch.objects.bulk_create([self.Branch(name="y")])
            _, created = self.Branch.objects.get_or_create(name="z")
            self.assertTrue(created)
            self.assertEqual(self.Branch.objects.count(), 4)

    def test_cannot_write_to_another_organization(self):
        with TenantContext.use(self.a):
            with self.assertRaises(TenantRequired):
                self.branch_b.save()
            with self.assertRaises(TenantRequired):
                self.Branch.objects.create(organization=self.b, name="x")
            with self.assertRaises(TenantRequired):
                self.Branch.objects.bulk_create(
                    [self.Branch(organization=self.b, name="x")]
                )

    def test_form_offers_and_accepts_only_own_records(self):
        with TenantContext.use(self.a):
            form = self.EmployeeForm()
            self.assertEqual(list(form.fields["branch"].queryset), [self.branch_a])
            self.assertFalse(self.EmployeeForm({"branch": self.branch_b.pk}).is_valid())
            form = self.EmployeeForm({"branch": self.branch_a.pk})
            self.assertTrue(form.is_valid())
            self.assertEqual(form.save().organization, self.a)
        with TenantContext.use(self.b):
            form = self.EmployeeForm()
            self.assertEqual(list(form.fields["branch"].queryset), [self.branch_b])

    def test_unique_rule_is_checked_inside_organization(self):
        self.Branch.objects.create(organization=self.b, name="Şube")
        with TenantContext.use(self.a):
            self.assertFalse(self.BranchForm({"name": "Merkez"}).is_valid())
            self.assertTrue(self.BranchForm({"name": "Şube"}).is_valid())

    def test_unscoped_sees_all_and_ends(self):
        with TenantContext.unscoped():
            self.assertEqual(self.Branch.objects.count(), 2)
        with self.assertRaises(TenantRequired):
            self.Branch.objects.count()

    def run_job(self, app):
        """Verilen app ile, A organizasyonunun sayfasındaymış gibi B'nin işini çağırır."""
        seen = []

        @app.task(name="tenants.test_job")
        @tenant_task
        def job(name):
            seen.append(list(self.Branch.objects.filter(name=name)))

        with TenantContext.use(self.a):
            job.defer(organization_id=self.b.pk, name="Merkez")
            if not isinstance(app, ImmediateApp):
                run_worker()
            self.assertEqual(TenantContext.get_id(), self.a.pk)
        return seen

    def test_immediate_job_uses_its_own_organization(self):
        self.assertEqual(self.run_job(ImmediateApp()), [[self.branch_b]])

    @skipUnless(settings.USE_DB_TASKS, "USE_DB_TASKS kapalı")
    def test_worker_job_uses_its_own_organization(self):
        self.addCleanup(app.tasks.pop, "tenants.test_job", None)
        self.assertEqual(self.run_job(app), [[self.branch_b]])

    def test_immediate_job_without_tenant_task_fails_like_worker(self):
        @ImmediateApp().task
        def job():
            self.Branch.objects.count()

        with (
            TenantContext.use(self.a),
            self.assertLogs("apps.core.jobs", "ERROR") as logs,
        ):
            job.defer()
        self.assertIn("TenantRequired", logs.output[0])


class MultiTenantTestCase(TestCase):
    def setUp(self):
        override = override_settings(MULTI_TENANT=True)
        override.enable()
        self.addCleanup(override.disable)
        self.owner = self.add_user("ayse@ornek.com")
        self.organization = create_organization(self.owner, "Ayşe Kuaför")
        self.other = create_organization(self.add_user("veli@ornek.com"), "Veli Berber")

    def add_user(self, email):
        return User.objects.create_user(email, PASSWORD)

    def add_member(self, email, role=Role.MEMBER):
        user = self.add_user(email)
        return Membership.objects.create(
            organization=self.organization, user=user, role=role
        )

    def join_other(self, user, role=Role.MEMBER):
        return Membership.objects.create(organization=self.other, user=user, role=role)

    def current(self):
        """Ana sayfayı açar, geçerli organizasyonu döndürür."""
        return self.client.get(reverse("home")).wsgi_request.membership.organization


class SelectionTests(MultiTenantTestCase):
    def test_single_organization_opens_directly(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.current(), self.organization)

    def test_selection_is_remembered_after_logout(self):
        self.join_other(self.owner)
        self.client.force_login(self.owner)
        self.assertEqual(self.current(), self.organization)
        response = self.client.post(reverse("tenants:switch", args=[self.other.pk]))
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(self.current(), self.other)
        self.client.logout()
        self.client.force_login(self.owner)
        self.assertEqual(self.current(), self.other)

    def test_cannot_switch_to_foreign_organization(self):
        self.client.force_login(self.owner)
        url = reverse("tenants:switch", args=[self.other.pk])
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.current(), self.organization)

    def test_selection_is_checked_on_every_request(self):
        membership = self.join_other(self.owner)
        self.client.force_login(self.owner)
        self.client.post(reverse("tenants:switch", args=[self.other.pk]))
        membership.delete()
        self.assertEqual(self.current(), self.organization)

    def test_forged_session_value_is_ignored(self):
        self.client.force_login(self.owner)
        session = self.client.session
        session["organization_id"] = self.other.pk
        session.save()
        self.assertEqual(self.current(), self.organization)

    def test_user_without_organization_is_asked_to_create_one(self):
        self.client.force_login(self.add_user("yeni@ornek.com"))
        url = reverse("tenants:create")
        self.assertRedirects(self.client.get(reverse("home")), url)
        self.assertRedirects(self.client.post(url, {"name": "Yeni"}), reverse("home"))
        self.assertEqual(self.current().name, "Yeni")

    def test_context_does_not_leak_out_of_request(self):
        self.client.force_login(self.owner)
        self.current()
        self.assertIsNone(TenantContext.get_id())

    def test_signup_creates_organization(self):
        user = create_account("yeni@ornek.com", PASSWORD, organization_name="Yeni\nAd")
        membership = user.memberships.get()
        self.assertEqual(membership.role, Role.OWNER)
        self.assertEqual(membership.organization.name, "Yeni Ad")
        user = create_account("can@ornek.com", first_name="Can")
        self.assertEqual(user.organizations.get().name, "Can")


class MemberTests(MultiTenantTestCase):
    def setUp(self):
        super().setUp()
        self.admin = self.add_member("admin@ornek.com", Role.ADMIN)
        self.member = self.add_member("uye@ornek.com")
        self.owner_membership = self.owner.memberships.get()

    def post(self, user, name, member, **data):
        self.client.force_login(user)
        url = reverse(f"tenants:{name}", args=[member.pk])
        return self.client.post(url, data).status_code

    def role_of(self, member):
        return Membership.objects.get(pk=member.pk).role

    def test_list_shows_only_own_organization(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("tenants:members"))
        self.assertContains(response, "uye@ornek.com")
        self.assertNotContains(response, "veli@ornek.com")

    def test_member_sees_list_but_no_invitations(self):
        Invitation.objects.create(
            organization=self.organization, email="davetli@ornek.com"
        )
        self.client.force_login(self.member.user)
        url = reverse("tenants:members")
        response = self.client.get(url)
        self.assertContains(response, "admin@ornek.com")
        self.assertNotContains(response, "davetli@ornek.com")
        data = {"email": "x@ornek.com", "role": "member"}
        self.assertEqual(self.client.post(url, data).status_code, 403)

    def test_member_cannot_manage_others(self):
        self.assertEqual(self.post(self.member.user, "remove", self.admin), 403)
        code = self.post(self.member.user, "role", self.member, role="owner")
        self.assertEqual(code, 403)

    def test_admin_manages_only_members(self):
        user = self.admin.user
        self.assertEqual(self.post(user, "remove", self.owner_membership), 403)
        self.assertEqual(self.post(user, "role", self.admin, role="owner"), 403)
        self.assertEqual(self.post(user, "role", self.member, role="admin"), 403)
        self.assertEqual(self.post(user, "remove", self.member), 302)
        self.assertFalse(Membership.objects.filter(pk=self.member.pk).exists())

    def test_owner_changes_roles(self):
        self.assertEqual(self.post(self.owner, "role", self.member, role="admin"), 302)
        self.assertEqual(self.role_of(self.member), Role.ADMIN)
        self.assertEqual(self.post(self.owner, "role", self.member, role="x"), 403)

    def test_members_of_other_organization_cannot_be_touched(self):
        foreign = self.other.memberships.get()
        self.assertEqual(self.post(self.owner, "remove", foreign), 404)
        self.assertEqual(self.post(self.owner, "role", foreign, role="member"), 404)
        self.assertEqual(self.role_of(foreign), Role.OWNER)

    def test_last_owner_cannot_leave_or_step_down(self):
        self.post(self.owner, "remove", self.owner_membership)
        self.post(self.owner, "role", self.owner_membership, role="member")
        self.assertEqual(self.role_of(self.owner_membership), Role.OWNER)
        self.post(self.owner, "role", self.admin, role="owner")
        self.post(self.owner, "remove", self.owner_membership)
        self.assertFalse(self.owner.memberships.exists())

    def test_member_can_leave(self):
        self.assertEqual(self.post(self.member.user, "remove", self.member), 302)
        self.assertFalse(Membership.objects.filter(pk=self.member.pk).exists())


class InvitationTests(MultiTenantTestCase):
    def invite(self, email="yeni@ornek.com", role="member", user=None):
        self.client.force_login(user or self.owner)
        data = {"email": email, "role": role}
        return self.client.post(reverse("tenants:members"), data, follow=True)

    def get_link(self, email="yeni@ornek.com", role=Role.MEMBER):
        """Daveti açar, çıkış yapar ve e-postadaki linki döndürür."""
        invitation = Invitation.objects.create(
            organization=self.organization, email=email, role=role
        )
        send_invitation_email(
            invitation_id=invitation.pk, domain="testserver", use_https=False
        )
        self.client.logout()
        self.assertEqual(mail.outbox[-1].to, [email])
        return re.search(r"http://testserver(\S+)", mail.outbox[-1].body)[1]

    def signup(self, link):
        data = {"first_name": "Can", "password1": PASSWORD, "password2": PASSWORD}
        return self.client.post(link, data)

    @patch.object(send_invitation_email, "defer")
    def test_inviter_cannot_tell_if_account_exists(self, defer):
        pages = []
        for email in ("yok@ornek.com", "veli@ornek.com"):
            response = self.invite(email)
            Invitation.objects.all().delete()
            text = re.sub(
                r'(csrf\w*"\s*(value=|: )"|X-CSRFToken": ")\w+',
                "",
                (response.content.decode().replace(email, "")),
            )
            text = re.sub(r"/invitations/\d+/", "", text)
            pages.append(text)
        self.assertEqual(pages[0], pages[1])
        self.assertIn("Davet gönderildi.", pages[0])
        self.assertEqual(
            [sorted(call.kwargs) for call in defer.call_args_list],
            [["domain", "invitation_id", "use_https"]] * 2,  # link kuyruğa girmez
        )

    def test_current_member_cannot_be_invited(self):
        self.assertContains(self.invite("AYSE@ornek.com"), "Bu kişi zaten üye.")

    def test_admin_cannot_invite_owner(self):
        admin = self.add_member("admin@ornek.com", Role.ADMIN).user
        self.invite(role="owner", user=admin)
        self.assertFalse(Invitation.objects.exists())

    @patch.object(send_invitation_email, "defer")
    def test_inviting_again_renews_and_is_limited(self, defer):
        for _ in range(5):
            self.invite(role="admin")
        self.assertContains(self.invite("YENI@ornek.com"), "Çok fazla istek")
        self.assertEqual(Invitation.objects.get().role, Role.ADMIN)
        self.assertEqual(defer.call_count, 5)

    def test_new_user_signs_up_and_joins_only_that_organization(self):
        link = self.get_link(role=Role.ADMIN)
        response = self.client.get(link)
        self.assertContains(response, "Ayşe Kuaför")
        self.assertNotContains(response, "Organizasyon adı")
        self.assertRedirects(self.signup(link), reverse("home"))
        membership = Membership.objects.get(user__email="yeni@ornek.com")
        self.assertEqual(membership.organization, self.organization)
        self.assertEqual(membership.role, Role.ADMIN)
        self.assertEqual(self.current(), self.organization)
        self.client.logout()
        self.assertContains(self.client.get(link), "Davet geçersiz")

    def test_existing_user_logs_in_and_joins(self):
        link = self.get_link("veli@ornek.com")
        response = self.client.get(link)
        self.assertRedirects(response, f"{reverse('login')}?next={link}")
        self.client.force_login(User.objects.get(email="veli@ornek.com"))
        self.assertContains(self.client.get(link), "Ayşe Kuaför")
        self.assertTrue(Invitation.objects.exists())  # açmak yetmez, onaylamak gerekir
        self.assertRedirects(self.client.post(link), reverse("home"))
        self.assertEqual(self.current(), self.organization)

    def test_another_account_cannot_use_link(self):
        link = self.get_link()
        self.client.force_login(User.objects.get(email="veli@ornek.com"))
        self.assertContains(self.client.post(link), "Bu davet başka bir adrese")
        self.assertEqual(self.organization.memberships.count(), 1)

    def test_accepting_does_not_lower_role(self):
        link = self.get_link("ayse@ornek.com")
        self.client.force_login(self.owner)
        self.client.post(link)
        self.assertEqual(self.owner.memberships.get().role, Role.OWNER)

    def test_expired_cancelled_and_forged_links_are_rejected(self):
        link = self.get_link()
        Invitation.objects.update(sent_at=timezone.now() - timedelta(days=8))
        self.assertContains(self.client.get(link), "Davet geçersiz")
        Invitation.objects.update(sent_at=timezone.now())
        self.client.force_login(self.owner)
        invitation = Invitation.objects.get()
        self.client.post(reverse("tenants:invitation_cancel", args=[invitation.pk]))
        self.client.logout()
        for url in (link, reverse("tenants:invitation", args=["uydurma"])):
            self.assertContains(self.client.get(url), "Davet geçersiz")
            self.assertContains(self.signup(url), "Davet geçersiz")
        self.assertFalse(User.objects.filter(email="yeni@ornek.com").exists())

    def test_cannot_cancel_invitation_of_other_organization(self):
        invitation = Invitation.objects.create(
            organization=self.other, email="x@ornek.com"
        )
        self.client.force_login(self.owner)
        url = reverse("tenants:invitation_cancel", args=[invitation.pk])
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_cancelled_while_waiting_sends_nothing(self):
        send_invitation_email(invitation_id=0, domain="testserver", use_https=False)
        self.assertEqual(mail.outbox, [])


class CurrentTenantAPIView(TenantAPIView):
    def get(self, request):
        return Response({"id": TenantContext.get_id(), "role": request.membership.role})


class ApiTests(MultiTenantTestCase):
    def get(self, user, organization=None):
        headers = {"authorization": f"Bearer {create_api_token(user)}"}
        if organization is not None:
            headers["x-organization"] = str(organization)
        request = RequestFactory().get("/", headers=headers)
        response = CurrentTenantAPIView.as_view()(request)
        self.assertIsNone(TenantContext.get_id())
        return response

    def test_requires_token(self):
        response = CurrentTenantAPIView.as_view()(RequestFactory().get("/"))
        self.assertEqual(response.status_code, 401)

    def test_header_is_optional_with_one_organization(self):
        self.assertEqual(self.get(self.owner).data["id"], self.organization.pk)

    def test_header_selects_organization(self):
        self.join_other(self.owner)
        self.assertEqual(self.get(self.owner).status_code, 400)
        response = self.get(self.owner, self.other.pk)
        self.assertEqual(response.data, {"id": self.other.pk, "role": "member"})

    def test_foreign_unknown_and_broken_ids_look_same(self):
        for value in (self.other.pk, 999999, "x", ""):
            self.assertEqual(self.get(self.owner, value).status_code, 403, value)
        response = self.get(self.add_user("yeni@ornek.com"))
        self.assertEqual(response.status_code, 403)

    def test_list_shows_own_organizations(self):
        url = "/api/v1/organizations/"
        self.assertEqual(self.client.get(url).status_code, 401)
        headers = {"authorization": f"Bearer {create_api_token(self.owner)}"}
        self.assertEqual(
            self.client.get(url, headers=headers).json(),
            [{"id": self.organization.pk, "name": "Ayşe Kuaför", "role": "owner"}],
        )
        with override_settings(MULTI_TENANT=False):
            response = self.client.get(url, headers=headers)
        self.assertEqual(response.status_code, 404)


@override_settings(MULTI_TENANT=False)
class SingleTenantTests(TestCase):
    def open_home(self, user):
        self.client.force_login(user)
        return self.client.get(reverse("home"))

    def test_everyone_shares_automatic_organization(self):
        admin = User.objects.create_superuser("admin@ornek.com")
        user = create_account("ali@ornek.com", PASSWORD)
        for person in (admin, user):
            self.assertEqual(self.open_home(person).status_code, 200)
        organization = Organization.objects.get()
        self.assertEqual(
            list(organization.memberships.values_list("user", "role")),
            [(admin.pk, "owner"), (user.pk, "member")],
        )
        headers = {"authorization": f"Bearer {create_api_token(user)}"}
        request = RequestFactory().get("/", headers=headers)
        response = CurrentTenantAPIView.as_view()(request)
        self.assertEqual(response.data["id"], organization.pk)

    def test_organization_pages_are_hidden(self):
        response = self.open_home(create_account("ali@ornek.com", PASSWORD))
        self.assertNotContains(response, "/organizations/")
        for url in (
            reverse("tenants:members"),
            reverse("tenants:create"),
            reverse("tenants:invitation", args=["x"]),
        ):
            self.assertEqual(self.client.get(url).status_code, 404, url)

    def test_stops_if_there_are_several_organizations(self):
        """MULTI_TENANT sonradan kapatılırsa kimse başkasının verisine düşmesin."""
        Organization.objects.create(name="A")
        Organization.objects.create(name="B")
        with self.assertRaises(ImproperlyConfigured):
            self.open_home(create_account("ali@ornek.com", PASSWORD))
        # Düzeltmek için yönetim paneli açık kalır
        self.client.force_login(User.objects.create_superuser("admin@ornek.com"))
        url = reverse("admin:tenants_organization_changelist")
        self.assertEqual(self.client.get(url).status_code, 200)


class AdminTests(TestCase):
    def test_pages_open(self):
        self.client.force_login(User.objects.create_superuser("admin@ornek.com"))
        organization = Organization.objects.create(name="Ayşe Kuaför")
        for url in (
            reverse("admin:tenants_organization_changelist") + "?q=a",
            reverse("admin:tenants_organization_change", args=[organization.pk]),
            reverse("admin:tenants_organization_delete", args=[organization.pk]),
            reverse("admin:tenants_invitation_changelist") + "?q=a",
        ):
            self.assertEqual(self.client.get(url).status_code, 200, url)
