from django.contrib.auth import get_user_model
from django.contrib.auth.backends import BaseBackend


class EmailBackend(BaseBackend):
    """Authenticate a user by a unique, case-insensitive email address."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        email = (username or kwargs.get("email") or "").strip()
        if not email or password is None:
            return None

        UserModel = get_user_model()
        matches = UserModel._default_manager.filter(email__iexact=email)
        # Do not guess which account to authenticate if legacy data has duplicate emails.
        if matches.count() != 1:
            return None

        user = matches.first()
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

    def get_user(self, user_id):
        UserModel = get_user_model()
        try:
            user = UserModel._default_manager.get(pk=user_id)
        except UserModel.DoesNotExist:
            return None
        return user if self.user_can_authenticate(user) else None

    @staticmethod
    def user_can_authenticate(user):
        return getattr(user, "is_active", True)
