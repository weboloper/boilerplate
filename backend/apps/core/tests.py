import asyncio
from unittest import skipIf, skipUnless
from unittest.mock import Mock, patch

from django.apps import apps
from django.conf import settings
from django.core import mail
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings

from .jobs import ImmediateApp, app
from .tasks import send_email

EMAIL = {"to": "a@ornek.com", "subject": "Merhaba", "body": "Deneme"}


def run_worker():
    """Kuyrukta bekleyen işleri çalıştırıp kapanan worker."""

    async def run():
        with app.replace_connector(app.connector.get_worker_connector()):
            async with app.open_async():
                await app.run_worker_async(
                    wait=False, install_signal_handlers=False, listen_notify=False
                )

    # psycopg, Windows'un varsayılan asyncio döngüsüyle çalışmaz
    asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)


class HealthCheckTests(TestCase):
    @override_settings(ALLOWED_HOSTS=["ornek.com"], SECURE_SSL_REDIRECT=True)
    def test_works_with_any_host_and_without_https(self):
        response = self.client.get("/healthz/", headers={"host": "10.0.0.1"})
        self.assertEqual(response.status_code, 200)


class ImmediateTaskTests(SimpleTestCase):
    """Worker'sız çalışma biçimi: iş o anda çalışır."""

    def make_task(self, **mock_options):
        self.func = Mock(__module__="ornek", __qualname__="is", **mock_options)
        decorated = ImmediateApp().task(retry=3, queue="yavas")(self.func)
        return ImmediateApp().periodic(cron="0 3 * * *")(decorated)

    def test_runs_at_once(self):
        self.make_task().defer(user_id=1)
        self.func.assert_called_once_with(user_id=1)

    def test_error_is_logged_and_not_raised(self):
        with self.assertLogs("apps.core.jobs", "ERROR"):
            self.make_task(side_effect=OSError).defer()
        with self.assertLogs("apps.core.jobs", "ERROR"):
            self.make_task().defer(user=object())  # kuyrukta da kabul edilmez
        self.func.assert_not_called()

    def test_scheduled_job_does_not_run_early(self):
        task = self.make_task()
        with self.assertLogs("apps.core.jobs", "WARNING"):
            task.configure(schedule_in={"days": 1}).defer()
        self.func.assert_not_called()
        task.configure(priority=1).defer()
        self.func.assert_called_once_with()


@skipIf(settings.USE_DB_TASKS, "USE_DB_TASKS açık")
class PageWithoutWorkerTests(TestCase):
    @patch("apps.accounts.tasks.send_mail", side_effect=OSError)
    def test_page_works_even_if_email_fails(self, send_mail):
        with self.assertLogs("apps.core.jobs", "ERROR"):
            response = self.client.post("/accounts/signup/", {"email": "a@ornek.com"})
        self.assertEqual(response.status_code, 302)
        send_mail.assert_called_once()


@skipUnless(settings.USE_DB_TASKS, "USE_DB_TASKS kapalı")
class WorkerTests(TransactionTestCase):
    def get_job(self, job_id):
        Job = apps.get_model("procrastinate", "ProcrastinateJob")
        return Job.objects.filter(pk=job_id).first()

    def test_worker_runs_job_and_deletes_it(self):
        job_id = send_email.defer(**EMAIL)
        self.assertEqual(len(mail.outbox), 0)
        run_worker()
        self.assertEqual(mail.outbox[0].to, ["a@ornek.com"])
        self.assertIsNone(self.get_job(job_id))

    @patch("apps.core.tasks.send_mail", side_effect=OSError)
    def test_failed_job_is_retried_then_kept(self, send_mail):
        job_id = send_email.defer(**EMAIL)
        for _ in range(4):
            run_worker()
        self.assertEqual(send_mail.call_count, 4)
        self.assertEqual(self.get_job(job_id).status, "failed")
