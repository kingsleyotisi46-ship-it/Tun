from decimal import Decimal

from django.core import mail
from django.test import TestCase, override_settings

from .email_utils import notify_admin_deposit_request, send_admin_notification
from .models import BankAccount, CustomUser, DepositRequest


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    ADMIN_EMAIL="admin@example.com",
)
class AdminDepositEmailTests(TestCase):
    def test_deposit_notification_is_sent_to_admin(self):
        user = CustomUser.objects.create_user(
            username="user@example.com",
            email="user@example.com",
            password="test-password",
            first_name="Test",
            last_name="User",
        )
        account = BankAccount.objects.create(
            user=user,
            account_number="1234567890121207",
            name="Main Checking",
            account_type="checking",
        )
        deposit = DepositRequest.objects.create(
            user=user,
            account=account,
            amount=Decimal("580.00"),
            currency="USD",
            payment_method="bank_transfer",
            status="pending",
        )

        self.assertTrue(notify_admin_deposit_request(deposit))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["admin@example.com"])
        self.assertIn("USD 580.00", mail.outbox[0].body)
        self.assertIn("/email-verify-deposit/", mail.outbox[0].alternatives[0][0])
        self.assertNotIn("/admin-verify-deposit/", mail.outbox[0].alternatives[0][0])

    @override_settings(ADMIN_EMAIL="admin@example.com,other@example.com")
    def test_admin_notifications_reject_multiple_recipients(self):
        self.assertFalse(send_admin_notification("Test", "Test message"))
        self.assertEqual(len(mail.outbox), 0)
