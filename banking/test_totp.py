from django.test import SimpleTestCase, override_settings

from .totp import decrypt_secret, encrypt_secret, matching_counter, provisioning_uri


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
