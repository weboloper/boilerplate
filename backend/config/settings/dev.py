"""Kendi bilgisayarın."""

from .base import *

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]
MAILERS = {"default": {"BACKEND": "apps.core.mail.ReadableConsoleBackend"}}
