from django.contrib.auth import get_user_model
from django.contrib.auth.backends import BaseBackend


class EmailBackend(BaseBackend):
    """Authenticate by email only when exactly one active account matches the password."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        email = (username or kwargs.get("email") or "").strip()
        if not email or password is None:
            return None

        UserModel = get_user_model()
        matching_users = UserModel._default_manager.filter(email__iexact=email)
        # Resolve legacy duplicate emails using the supplied password. Never choose
        # the first row arbitrarily; authentication succeeds only for one match.
        valid_users = [
            user for user in matching_users.iterator()
            if self.user_can_authenticate(user) and user.check_password(password)
        ]
        return valid_users[0] if len(valid_users) == 1 else None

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
