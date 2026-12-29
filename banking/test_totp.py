import time

from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import Client, TestCase, SimpleTestCase, override_settings
from django.urls import reverse

from .models import CustomUser, LoginOTP
from .totp import (
    _code_for_counter,
    decrypt_secret,
    encrypt_secret,
    matching_counter,
    provisioning_uri,
)


class TOTPUtilityTests(SimpleTestCase):
    # RFC 6238 SHA-1 test secret and timestamp (59 seconds).
    SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"

    def test_rfc6238_six_digit_code(self):
        self.assertEqual(matching_counter(self.SECRET, "287082", now=59), 1)

    def test_replayed_counter_is_rejected(self):
        self.assertIsNone(matching_counter(self.SECRET, "287082", now=59, last_counter=1))

    def test_adjacent_time_window_is_accepted(self):
        self.assertEqual(matching_counter(self.SECRET, "287082", now=60), 1)

    @override_settings(SECRET_KEY="stable-test-secret-key")
    def test_secret_is_encrypted_and_round_trips(self):
        encrypted = encrypt_secret(self.SECRET)
        self.assertNotEqual(encrypted, self.SECRET)
        self.assertEqual(decrypt_secret(encrypted), self.SECRET)

    def test_provisioning_uri_is_compatible_with_authenticator_apps(self):
        uri = provisioning_uri(self.SECRET, "customer@example.test")
        self.assertTrue(uri.startswith("otpauth://totp/"))
        self.assertIn("secret=" + self.SECRET, uri)
        self.assertIn("issuer=Offshore%20Bank", uri)


@override_settings(STORAGES={"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"}, "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
class TOTPLoginFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.email = "totp-customer@example.test"
        self.user = CustomUser.objects.create_user(
            username=self.email,
            email=self.email,
            password="Strong-test-password-123!",
            email_verified=True,
        )
        self.secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        self.user.totp_enabled = True
        self.user.totp_secret_encrypted = encrypt_secret(self.secret)
        self.user.save(update_fields=["totp_enabled", "totp_secret_encrypted"])
        self.client = Client()

    def _start_login(self):
        response = self.client.post(
            reverse("login"),
            {"email": self.email, "password": "Strong-test-password-123!"},
        )
        self.assertRedirects(response, reverse("login_verify_otp"))

    def test_login_uses_authenticator_without_sending_email_otp(self):
        self._start_login()
        counter = int(time.time() // 30)
        code = _code_for_counter(self.secret, counter)
        response = self.client.post(reverse("login_verify_otp"), {"otp": code})
        self.assertRedirects(response, reverse("dashboard"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.totp_last_counter, counter)


    def test_unenrolled_login_requires_authenticator_setup_not_email_otp(self):
        self.user.totp_enabled = False
        self.user.totp_secret_encrypted = ""
        self.user.save(update_fields=["totp_enabled", "totp_secret_encrypted"])
        response = self.client.post(
            reverse("login"),
            {"email": self.email, "password": "Strong-test-password-123!"},
        )
        self.assertRedirects(response, reverse("login_authenticator_setup"))
        self.assertFalse(LoginOTP.objects.filter(user=self.user, is_used=False).exists())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_first_login_enrollment_activates_totp_and_logs_user_in(self):
        self.user.totp_enabled = False
        self.user.totp_secret_encrypted = ""
        self.user.save(update_fields=["totp_enabled", "totp_secret_encrypted"])
        response = self.client.post(
            reverse("login"),
            {"email": self.email, "password": "Strong-test-password-123!"},
        )
        self.assertRedirects(response, reverse("login_authenticator_setup"))
        secret = self.client.session["totp_enroll_secret"]
        counter = int(time.time() // 30)
        response = self.client.post(
            reverse("login_authenticator_setup"),
            {"code": _code_for_counter(secret, counter)},
        )
        self.assertRedirects(response, reverse("authenticator_setup"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.totp_enabled)
        self.assertIn("_auth_user_id", self.client.session)
        self.assertEqual(len(self.user.totp_recovery_codes), 10)

    def test_admin_without_authenticator_is_required_to_enroll_before_login(self):
        self.user.is_staff = True
        self.user.role = "admin"
        self.user.totp_enabled = False
        self.user.totp_secret_encrypted = ""
        self.user.save(update_fields=["is_staff", "role", "totp_enabled", "totp_secret_encrypted"])

        response = self.client.post(
            reverse("admin_app_login"),
            {"email": self.email, "password": "Strong-test-password-123!"},
        )
        self.assertRedirects(response, reverse("login_authenticator_setup"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(self.client.session.get("totp_enroll_admin"))

        secret = self.client.session["totp_enroll_secret"]
        counter = int(time.time() // 30)
        response = self.client.post(
            reverse("login_authenticator_setup"),
            {"code": _code_for_counter(secret, counter)},
        )
        self.assertRedirects(response, reverse("authenticator_setup"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.totp_enabled)
        self.assertIn("_auth_user_id", self.client.session)
        self.assertNotIn("totp_enroll_admin", self.client.session)

    def test_unreadable_enabled_totp_secret_fails_closed(self):
        self.user.totp_secret_encrypted = "not-a-valid-encrypted-secret"
        self.user.save(update_fields=["totp_secret_encrypted"])

        response = self.client.post(
            reverse("login"),
            {"email": self.email, "password": "Strong-test-password-123!"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "authenticator setup needs to be repaired")
        self.assertNotIn("login_otp_user_id", self.client.session)
        self.assertFalse(LoginOTP.objects.filter(user=self.user, is_used=False).exists())

    def test_recovery_code_is_consumed_once(self):
        self.user.totp_recovery_codes = [make_password("A1B2C3D4E5")]
        self.user.save(update_fields=["totp_recovery_codes"])
        self._start_login()
        response = self.client.post(
            reverse("login_verify_otp"), {"otp": "A1B2C3D4E5"}
        )
        self.assertRedirects(response, reverse("dashboard"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.totp_recovery_codes, [])
