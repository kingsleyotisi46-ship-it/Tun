from django.test import TestCase, override_settings
from django.core import mail


class HealthCheckTest(TestCase):
    def test_health_endpoint_returns_ok(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {"status": "ok"})

class ContactFormEmailTest(TestCase):
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_contact_form_sends_to_support_and_sets_reply_to(self):
        response = self.client.post("/contact/", {
            "action": "contact",
            "first_name": "Jane",
            "last_name": "Doe",
            "email": "jane@example.com",
            "subject": "Account Support",
            "message": "Please help me.",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Message Sent!")
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["support@offshorebank.us"])
        self.assertEqual(message.from_email, "Offshore Bank <support@offshorebank.us>")
        self.assertEqual(message.reply_to, ["jane@example.com"])
        self.assertIn("Please help me.", message.body)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_invalid_contact_email_does_not_send(self):
        response = self.client.post("/contact/", {
            "action": "contact",
            "first_name": "Jane",
            "last_name": "Doe",
            "email": "not-an-email",
            "subject": "General Inquiry",
            "message": "Test",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "valid email address")
        self.assertEqual(len(mail.outbox), 0)
