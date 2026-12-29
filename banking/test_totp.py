import time

from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.test import Client, TestCase, SimpleTestCase, override_settings
from django.urls import reverse

from .models import CustomUser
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

    def test_unenrolled_user_is_not_sent_email_otp(self):
        self.user.totp_enabled = False
        self.user.totp_secret_encrypted = ""
        self.user.save(update_fields=["totp_enabled", "totp_secret_encrypted"])

        response = self.client.post(
            reverse("login"),
            {"email": self.email, "password": "Strong-test-password-123!"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No authenticator or passkey is configured")
        self.assertFalse(self.client.session.get("login_otp_user_id"))
        self.assertFalse(self.client.session.get("login_otp_mode"))
        self.assertEqual(self.user.login_otps.count(), 0)

    def test_enabled_totp_with_unreadable_secret_fails_closed(self):
        self.user.totp_secret_encrypted = "not-a-valid-encrypted-secret"
        self.user.save(update_fields=["totp_secret_encrypted"])

        response = self.client.post(
            reverse("login"),
            {"email": self.email, "password": "Strong-test-password-123!"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "authenticator setup needs to be repaired")
        self.assertFalse(self.client.session.get("login_otp_user_id"))
        self.assertEqual(self.user.login_otps.count(), 0)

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
