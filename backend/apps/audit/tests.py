from unittest import skipUnless
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection, models, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.test.utils import isolate_apps
from django.urls import path, reverse
from rest_framework.response import Response

from apps.accounts.services import create_account, create_api_token
from apps.core.jobs import ImmediateApp, app
from apps.core.tests import run_worker
from apps.notes.models import Note
from apps.tenants.api.views import TenantAPIView
from apps.tenants.base import TenantModel
from apps.tenants.context import TenantContext
from apps.tenants.jobs import tenant_task
from apps.tenants.models import Invitation, Membership, Organization
from apps.tenants.services import accept_invitation, create_organization

from .context import acting_as, get_actor
from .decorators import audited
from .models import AuditEntry

User = get_user_model()
PASSWORD = "cok-gizli-parola-42"


def summary(entry):
    return (entry.action, entry.model, entry.actor_name, entry.organization_name)


def changes(entry):
    return {change["field"]: (change["old"], change["new"]) for change in entry.changes}


@override_settings(MULTI_TENANT=True)
class AuditTestCase(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("ayse@ornek.com", PASSWORD)
        self.organization = create_organization(self.owner, "Ayşe Kuaför")
        self.user = User.objects.create_user("uye@ornek.com", PASSWORD)
        self.member = Membership.objects.create(
            organization=self.organization, user=self.user
        )
        self.admin = User.objects.create_superuser("admin@ornek.com", PASSWORD)
        AuditEntry.objects.all().delete()


class WebTests(AuditTestCase):
    def post(self, name, pk, **data):
        self.client.force_login(self.owner)
        return self.client.post(reverse(f"tenants:{name}", args=[pk]), data)

    def test_role_change(self):
        self.post("role", self.member.pk, role="admin")
        entry = AuditEntry.objects.get()
        self.assertEqual(
            summary(entry),
            ("update", "tenants.membership", "ayse@ornek.com", "Ayşe Kuaför"),
        )
        self.assertEqual(entry.actor_id, str(self.owner.pk))
        self.assertEqual(entry.object_id, str(self.member.pk))
        self.assertEqual(changes(entry), {"role": ("Üye", "Yönetici")})

    def test_same_role_writes_nothing(self):
        self.post("role", self.member.pk, role="member")
        self.assertFalse(AuditEntry.objects.exists())

    def test_removed_member_stays_readable(self):
        self.post("remove", self.member.pk)
        entry = AuditEntry.objects.get()
        self.assertEqual(entry.action, "delete")
        self.assertIn("uye@ornek.com", entry.object_name)
        self.assertEqual(changes(entry)["role"], ("Üye", ""))

    def test_person_does_not_leak_out_of_request(self):
        self.post("role", self.member.pk, role="admin")
        self.assertIsNone(get_actor())
        self.organization.name = "Yeni ad"
        self.organization.save()
        entry = AuditEntry.objects.first()
        self.assertEqual((entry.actor_id, entry.actor_name), ("", "Sistem"))
        self.assertEqual(changes(entry), {"name": ("Ayşe Kuaför", "Yeni ad")})

    def test_person_does_not_leak_after_error(self):
        self.client.raise_request_exception = False
        with (
            patch("apps.tenants.views.services.change_role", side_effect=OSError),
            self.assertLogs("django.request", "ERROR"),
        ):
            self.post("role", self.member.pk, role="admin")
        self.assertIsNone(get_actor())

    def test_invitation_and_signup_show_who_did_it(self):
        self.client.force_login(self.owner)
        data = {"email": "yeni@ornek.com", "role": "admin"}
        self.client.post(reverse("tenants:members"), data)
        entry = AuditEntry.objects.get()
        self.assertEqual(
            summary(entry),
            ("create", "tenants.invitation", "ayse@ornek.com", "Ayşe Kuaför"),
        )
        create_account("yeni@ornek.com", PASSWORD, invitation=Invitation.objects.get())
        self.assertEqual(
            [summary(entry) for entry in AuditEntry.objects.all()[:2]],
            [
                ("create", "tenants.membership", "yeni@ornek.com", "Ayşe Kuaför"),
                ("delete", "tenants.invitation", "yeni@ornek.com", "Ayşe Kuaför"),
            ],
        )

    def test_used_invitation_writes_nothing(self):
        invitation = Invitation.objects.create(
            organization=self.organization, email="x@ornek.com"
        )
        Invitation.objects.filter(pk=invitation.pk).delete()
        count = AuditEntry.objects.count()
        self.assertFalse(accept_invitation(invitation, self.admin))
        self.assertEqual(AuditEntry.objects.count(), count)

    def test_deleted_note_keeps_its_content(self):
        note = Note.objects.create(
            organization=self.organization, owner=self.owner, title="Kasa", body="1250"
        )
        self.client.force_login(self.owner)
        url = reverse("notes:edit", args=[note.pk])
        self.client.post(url, {"title": "Kasa", "body": "1300"})
        self.assertFalse(AuditEntry.objects.exists())  # yalnızca silme tutulur
        self.client.post(reverse("notes:delete", args=[note.pk]))
        entry = AuditEntry.objects.get()
        self.assertEqual(
            summary(entry), ("delete", "notes.note", "ayse@ornek.com", "Ayşe Kuaför")
        )
        self.assertEqual(changes(entry)["body"], ("1300", ""))

    def test_failed_transaction_leaves_no_entry(self):
        with self.assertRaises(OSError), transaction.atomic():
            self.member.delete()
            raise OSError
        self.assertFalse(AuditEntry.objects.exists())


class RenameAPIView(TenantAPIView):
    def post(self, request):
        organization = request.membership.organization
        organization.name = "API"
        organization.save()
        return Response()


urlpatterns = [path("api/v1/rename/", RenameAPIView.as_view())]


@override_settings(ROOT_URLCONF=__name__)
class ApiTests(AuditTestCase):
    def test_token_owner_is_written(self):
        headers = {"authorization": f"Bearer {create_api_token(self.owner)}"}
        response = self.client.post("/api/v1/rename/", headers=headers)
        self.assertEqual(response.status_code, 200)
        entry = AuditEntry.objects.get()
        self.assertEqual(
            summary(entry), ("update", "tenants.organization", "ayse@ornek.com", "API")
        )
        self.assertIsNone(get_actor())


class AdminTests(AuditTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)

    def test_deleted_organization_and_user_stay_readable(self):
        url = reverse("admin:tenants_organization_delete", args=[self.organization.pk])
        self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 302)
        deleted = Organization.objects.filter(pk=self.organization.pk)
        self.assertFalse(deleted.exists())
        entries = AuditEntry.objects.all()
        self.assertEqual(
            {summary(entry) for entry in entries},
            {
                ("delete", f"tenants.{model}", "admin@ornek.com", "Ayşe Kuaför")
                for model in ("organization", "membership")
            },
        )
        self.assertEqual(len(entries), 3)  # organizasyon ve iki üyelik

        url = reverse("admin:accounts_user_delete", args=[self.user.pk])
        self.client.post(url, {"post": "yes"})
        entry = AuditEntry.objects.first()
        self.assertEqual((entry.action, entry.object_name), ("delete", "uye@ornek.com"))
        self.assertEqual(changes(entry)["password"], ("(gizli)", ""))
        self.assertNotIn(self.user.password, str(entry.changes))

    def test_bulk_delete_action_is_written(self):
        Invitation.objects.create(organization=self.organization, email="x@ornek.com")
        AuditEntry.objects.all().delete()
        data = {
            "action": "delete_selected",
            "_selected_action": [Invitation.objects.get().pk],
            "post": "yes",
        }
        self.client.post(reverse("admin:tenants_invitation_changelist"), data)
        self.assertEqual(AuditEntry.objects.get().actor_name, "admin@ornek.com")

    def test_history_is_read_only(self):
        self.organization.name = "<script>alert(1)</script>"
        self.organization.save()
        entry = AuditEntry.objects.get()
        changelist = reverse("admin:audit_auditentry_changelist")
        response = self.client.get(changelist, {"q": "Sistem"})
        self.assertContains(response, "organizasyon adı")
        self.assertNotContains(response, "delete_selected")
        self.assertNotContains(response, "<script>alert")

        change = reverse("admin:audit_auditentry_change", args=[entry.pk])
        response = self.client.get(change)
        self.assertContains(response, "Ayşe Kuaför → &lt;script&gt;")
        self.assertNotContains(response, 'name="_save"')

        delete = reverse("admin:audit_auditentry_delete", args=[entry.pk])
        for url in (change, delete, reverse("admin:audit_auditentry_add")):
            response = self.client.post(url, {"post": "yes", "actor_name": "x"})
            self.assertEqual(response.status_code, 403, url)
        data = {"action": "delete_selected", "_selected_action": [entry.pk]}
        self.client.post(changelist, {**data, "post": "yes"})
        self.assertEqual(AuditEntry.objects.get().actor_name, "Sistem")


class JobTests(TransactionTestCase):
    def run_job(self, app):
        """Kişi sayfadayken iki iş çağırır: biri kişiyi kendisi alır, biri almaz."""
        user = User.objects.create_user("ayse@ornek.com")
        organization = create_organization(user, "Ayşe Kuaför")
        AuditEntry.objects.all().delete()

        def rename(name):
            organization = Organization.objects.get(pk=TenantContext.require_id())
            organization.name = name
            organization.save()

        @app.task(name="audit.test_system")
        @tenant_task
        def by_system():
            rename("Birinci")

        @app.task(name="audit.test_person")
        @tenant_task
        def by_person(user_id):
            with acting_as(User.objects.get(pk=user_id)):
                rename("İkinci")

        with acting_as(user):
            by_system.defer(organization_id=organization.pk)
            by_person.defer(organization_id=organization.pk, user_id=user.pk)
        if not isinstance(app, ImmediateApp):
            run_worker()
        self.assertEqual(
            set(AuditEntry.objects.values_list("actor_name", "organization_name")),
            {("Sistem", "Birinci"), ("ayse@ornek.com", "İkinci")},
        )

    def test_immediate_job(self):
        self.run_job(ImmediateApp())

    @skipUnless(settings.USE_DB_TASKS, "USE_DB_TASKS kapalı")
    def test_worker_job(self):
        for name in ("audit.test_system", "audit.test_person"):
            self.addCleanup(app.tasks.pop, name, None)
        self.run_job(app)


class DecoratorTests(TransactionTestCase):
    """Yeni bir modülün modelini, yalnızca testte var olan tabloyla dener."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with isolate_apps("apps.audit"):

            @audited(hide=["iban"])
            class Customer(TenantModel):
                name = models.CharField("ad", max_length=50)
                iban = models.CharField(max_length=50)
                api_token = models.CharField(max_length=50)
                is_active = models.BooleanField("aktif", default=True)
                owner = models.ForeignKey(User, models.CASCADE, related_name="+")

                class Meta:
                    app_label = "audit"

                def __str__(self):
                    return self.name

        cls.Customer = Customer

    def setUp(self):
        with connection.schema_editor() as editor:
            editor.create_model(self.Customer)
        self.owner = User.objects.create_user("ayse@ornek.com")
        self.organization = create_organization(self.owner, "Ayşe Kuaför")
        with TenantContext.use(self.organization):
            self.customer = self.Customer.objects.create(
                name="Can", iban="TR1", api_token="abc", owner=self.owner
            )

    def tearDown(self):
        with connection.schema_editor() as editor:
            editor.delete_model(self.Customer)

    def test_values_are_readable_and_secrets_hidden(self):
        entry = AuditEntry.objects.first()
        self.assertEqual(entry.organization_name, "Ayşe Kuaför")
        values = changes(entry)
        self.assertEqual(values["is_active"], ("", "Evet"))
        self.assertEqual(values["owner"], ("", f"ayse@ornek.com (no: {self.owner.pk})"))
        self.customer.iban, self.customer.api_token = "TR2", "def"
        self.customer.name = "kaydedilmeyen"
        self.customer.save(update_fields=["iban", "api_token"])
        self.assertEqual(
            changes(AuditEntry.objects.first()),
            {"iban": ("(gizli)", "(gizli)"), "api_token": ("(gizli)", "(gizli)")},
        )

    def test_saving_without_change_writes_nothing(self):
        count = AuditEntry.objects.count()
        self.customer.save()  # yalnızca updated_at değişir
        self.assertEqual(AuditEntry.objects.count(), count)

    def test_bulk_operations(self):
        """README'deki liste: toplu silme yakalanır, update ve bulk_create yakalanmaz."""
        count = AuditEntry.objects.count()
        with TenantContext.use(self.organization):
            self.Customer.objects.update(name="x")
            self.Customer.objects.bulk_create(
                [self.Customer(name="y", owner=self.owner)]
            )
            self.assertEqual(AuditEntry.objects.count(), count)
            self.Customer.objects.all().delete()
        self.assertEqual(AuditEntry.objects.count(), count + 2)

    @isolate_apps("apps.audit")
    def test_wrong_use_is_rejected(self):
        with self.assertRaises(TypeError):

            @audited
            class Base(models.Model):
                class Meta:
                    app_label = "audit"
                    abstract = True

        with self.assertRaisesMessage(Exception, "yok"):

            @audited(hide=["yok"])
            class Typo(models.Model):
                class Meta:
                    app_label = "audit"

                def __str__(self):
                    return ""
