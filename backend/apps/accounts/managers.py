from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import UserManager as DjangoUserManager


class UserManager(DjangoUserManager):
    """Django'nun yöneticisi, kullanıcı adı yerine e-posta ile."""

    @classmethod
    def normalize_email(cls, email):
        return (email or "").strip().lower()

    def get_by_natural_key(self, email):
        return self.get(email=self.normalize_email(email))

    async def aget_by_natural_key(self, email):
        return await self.aget(email=self.normalize_email(email))

    def _create_user_object(self, username, email, password, **extra_fields):
        if not email:
            raise ValueError("E-posta adresi zorunludur.")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.password = make_password(password)
        return user

    def create_user(self, email, password=None, **extra_fields):
        return super().create_user(None, email, password, **extra_fields)

    async def acreate_user(self, email, password=None, **extra_fields):
        return await super().acreate_user(None, email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        return super().create_superuser(None, email, password, **extra_fields)

    async def acreate_superuser(self, email, password=None, **extra_fields):
        return await super().acreate_superuser(None, email, password, **extra_fields)
