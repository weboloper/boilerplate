"""Örnek arka plan işi. Her modülün tasks.py dosyası kendiliğinden bulunur.

Kullanımı: send_email.defer(to="a@ornek.com", subject="Merhaba", body="...")
"""

from django.core.mail import send_mail

from .jobs import app


@app.task(retry=3)
def send_email(to, subject, body):
    send_mail(subject, body, None, [to])
