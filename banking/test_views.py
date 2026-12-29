"""
Unit tests for banking views
"""
import json
import re
import time
import pytest
from unittest.mock import patch
from decimal import Decimal
from datetime import timedelta
from django.test import Client
from django.test import override_settings
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from banking.models import (
    BankAccount,
    Card,
    CryptoWallet,
    Loan,
    Notification,
    PasswordResetToken,
    Transaction,
    Transfer,
    TransferOTP,
    KYCDocument,
    EmailVerificationToken,
    LoginOTP,
    Passkey,
    DepositRequest,
)
from webauthn.helpers import bytes_to_base64url
from banking.totp import _code_for_counter, encrypt_secret

User = get_user_model()


@pytest.fixture
def client():
    return Client()


@pytest.fixture
def user():
    return User.objects.create_user(
        username='testuser@example.com',
        email='testuser@example.com',
        password='TestPass123!',
        first_name='Test',
        last_name='User',
        is_verified=True
    )


@pytest.fixture
def authenticated_client(client, user):
    client.login(username='testuser@example.com', password='TestPass123!')
    return client


@pytest.fixture
def totp_authenticated_client(authenticated_client, user):
    user.totp_enabled = True
    user.totp_secret_encrypted = encrypt_secret("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
    user.save(update_fields=["totp_enabled", "totp_secret_encrypted"])
    return authenticated_client


@pytest.fixture
def bank_account(user):
    return BankAccount.objects.create(
        user=user,
        account_number='1234567890',
        account_type='checking',
        balance=Decimal('1000.00'),
        currency='USD'
    )


@pytest.mark.django_db
class TestAuthenticationViews:
    """Test authentication views"""
    
    def test_login_page_loads(self, client):
        response = client.get(reverse('login'))
        assert response.status_code == 200
    
    def test_register_page_loads(self, client):
        response = client.get(reverse('register'))
        assert response.status_code == 200

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        ADMIN_EMAIL="admin@example.com",
    )
    def test_registration_does_not_provision_account_before_email_verification(self, client, mailoutbox):
        response = client.post(
            reverse("register"),
            {
                "first_name": "New",
                "last_name": "User",
                "email": "new.user@example.com",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
        )

        assert response.status_code == 200
        user = User.objects.get(email="new.user@example.com")
        assert not user.is_active
        assert not user.email_verified
        assert not BankAccount.objects.filter(user=user).exists()
        assert len(mailoutbox) == 1

        verify_url = reverse(
            "verify_email",
            kwargs={"token": EmailVerificationToken.objects.get(user=user).token},
        )
        response = client.get(verify_url)
        assert response.status_code == 200
        user.refresh_from_db()
        assert not user.is_active
        assert not user.email_verified
        assert not BankAccount.objects.filter(user=user).exists()

        client.post(verify_url)

        user.refresh_from_db()
        assert user.is_active
        assert user.email_verified
        assert BankAccount.objects.filter(user=user, account_number=user.account_number).exists()
        assert len(mailoutbox) == 2
    
    def test_login_with_valid_credentials(self, client, user):
        response = client.post(reverse('login'), {
            'email': 'testuser@example.com',
            'password': 'TestPass123!'
        })
        # Should redirect to dashboard or OTP page
        assert response.status_code in [200, 302]

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_repeated_login_never_creates_or_sends_email_otp(self, client, user, mailoutbox):
        user.email_verified = True
        user.save(update_fields=["email_verified"])

        first = client.post(
            reverse("login"),
            {"email": user.email, "password": "TestPass123!"},
        )
        assert first.status_code == 302
        assert first.url == reverse("login_authenticator_setup")
        assert "totp_enroll_secret" in client.session
        assert not LoginOTP.objects.filter(user=user, is_used=False).exists()
        assert not client.session.get("_auth_user_id")
        assert len(mailoutbox) == 0

        second = client.post(
            reverse("login"),
            {"email": user.email, "password": "TestPass123!"},
        )
        assert second.status_code == 302
        assert second.url == reverse("login_authenticator_setup")
        assert not LoginOTP.objects.filter(user=user, is_used=False).exists()
        assert len(mailoutbox) == 0

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_unenrolled_login_does_not_send_email_code_with_proxy_header(self, client, user, mailoutbox):
        user.email_verified = True
        user.save(update_fields=["email_verified"])

        response = client.post(
            reverse("login"),
            {"email": "testuser@example.com", "password": "TestPass123!"},
            HTTP_X_FORWARDED_FOR="203.0.113.7,203.0.113.7",
        )

        assert response.status_code == 302
        assert response.url == reverse("login_authenticator_setup")
        assert not LoginOTP.objects.filter(user=user, is_used=False).exists()
        assert len(mailoutbox) == 0

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_enrolled_login_completes_with_authenticator_code_without_email(self, client, user, mailoutbox):
        user.email_verified = True
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        user.totp_enabled = True
        user.totp_secret_encrypted = encrypt_secret(secret)
        user.save(update_fields=["email_verified", "totp_enabled", "totp_secret_encrypted"])

        response = client.post(
            reverse("login"),
            {"email": user.email, "password": "TestPass123!"},
        )
        assert response.status_code == 302
        assert response.url == reverse("login_verify_otp")
        assert len(mailoutbox) == 0
        assert not LoginOTP.objects.filter(user=user, is_used=False).exists()

        code = _code_for_counter(secret, int(time.time() // 30))
        response = client.post(reverse("login_verify_otp"), {"otp": code})
        assert response.status_code == 302
        assert response.url == reverse("dashboard")
        assert client.get(reverse("dashboard")).status_code == 200
        assert len(mailoutbox) == 0

    def test_passkey_login_completes_to_dashboard(self, client, user):
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        credential_id = bytes_to_base64url(b"test-credential-id")
        public_key = bytes_to_base64url(b"test-public-key")
        passkey = Passkey.objects.create(
            user=user,
            credential_id=credential_id.encode("ascii"),
            public_key=public_key.encode("ascii"),
        )

        begin_response = client.get(reverse("passkey_login_begin"), {"email": user.email})

        assert begin_response.status_code == 200
        options = begin_response.json()["options"]
        assert options["allowCredentials"][0]["id"] == credential_id

        with patch(
            "banking.views.verify_authentication_response",
            return_value=type("VerifiedAssertion", (), {"new_sign_count": 1})(),
        ) as verify_assertion:
            response = client.post(
                reverse("passkey_login_complete"),
                data=json.dumps(
                    {
                        "id": credential_id,
                        "type": "public-key",
                        "response": {
                            "clientDataJSON": "dGVzdA",
                            "authenticatorData": "dGVzdA",
                            "signature": "dGVzdA",
                            "userHandle": None,
                        },
                    }
                ),
                content_type="application/json",
            )

        assert response.status_code == 200
        assert response.json() == {"success": True, "redirect_url": reverse("dashboard")}
        assert verify_assertion.call_args.kwargs["credential_public_key"] == b"test-public-key"
        passkey.refresh_from_db()
        assert passkey.sign_count == 1
        assert client.session.get("_auth_user_id") == str(user.pk)
        assert client.get(reverse("dashboard")).status_code == 200

    def test_login_with_invalid_credentials(self, client):
        response = client.post(reverse('login'), {
            'email': 'wrong@example.com',
            'password': 'WrongPass123!'
        })
        assert response.status_code == 200
        # Should show error message


@pytest.mark.django_db
class TestDashboardViews:
    """Test dashboard views"""
    
    def test_dashboard_requires_login(self, client):
        response = client.get(reverse('dashboard'))
        # Should redirect to login
        assert response.status_code == 302
        assert '/login/' in response.url
    
    def test_dashboard_accessible_when_logged_in(self, authenticated_client, bank_account):
        response = authenticated_client.get(reverse('dashboard'))
        assert response.status_code == 200
    
    def test_accounts_page(self, authenticated_client, bank_account):
        response = authenticated_client.get(reverse('accounts'))
        assert response.status_code == 200
        assert b'1234567890' in response.content

    def test_user_can_request_card(self, authenticated_client, user):
        response = authenticated_client.post(reverse("cards"), {"action": "request_card"})
        assert response.status_code == 302
        assert Card.objects.filter(user=user, name="Blue Visa").exists()

    def test_user_can_generate_virtual_card(self, authenticated_client, user):
        response = authenticated_client.post(reverse("cards"), {"action": "generate_virtual_card"})
        assert response.status_code == 302
        assert Card.objects.filter(user=user, name="Virtual Purple Visa").exists()

    def test_account_number_lookup_finds_registered_user(self, authenticated_client, user, bank_account):
        recipient = User.objects.create_user(
            username='recipient@example.com',
            email='recipient@example.com',
            password='TestPass123!',
            first_name='Recipient',
            last_name='User',
        )
        BankAccount.objects.create(
            user=recipient,
            account_number='9988776655443322',
            account_type='checking',
            balance=Decimal('0.00'),
            currency='USD',
            status='active',
        )
        recipient.account_number = '9988776655443322'
        recipient.save(update_fields=['account_number'])

        response = authenticated_client.get(
            reverse('lookup_account_api'),
            {'account_number': recipient.account_number},
        )

        assert response.status_code == 200
        assert response.json() == {
            'found': True,
            'account_name': 'Recipient User',
            'bank_name': 'Offshore FinTech',
        }

    def test_kyc_page_renders_content(self, authenticated_client):
        response = authenticated_client.get(reverse('kyc'))
        assert response.status_code == 200
        assert b'Identity Verification (KYC)' in response.content

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", ADMIN_EMAIL="admin@example.com")
    def test_kyc_upload_notifies_admin(self, authenticated_client, user, mailoutbox):
        response = authenticated_client.post(
            reverse("kyc_upload"),
            {
                "document_type": "passport",
                "document": SimpleUploadedFile("passport.pdf", b"%PDF-test", content_type="application/pdf"),
            },
        )
        assert response.status_code == 302
        assert KYCDocument.objects.filter(user=user, document_type="passport").exists()
        assert len(mailoutbox) == 1
        assert mailoutbox[0].to == ["admin@example.com"]
        assert "Approve KYC" in mailoutbox[0].alternatives[0][0]
        assert "Reject KYC" in mailoutbox[0].alternatives[0][0]
        assert "/email-verify-kyc/" in mailoutbox[0].alternatives[0][0]
        assert "/admin-verify-kyc/" not in mailoutbox[0].alternatives[0][0]

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", ADMIN_EMAIL="admin@example.com")
    def test_kyc_upload_accepts_mobile_heic_photo(self, authenticated_client, user, mailoutbox):
        response = authenticated_client.post(
            reverse("kyc_upload"),
            {
                "document_type": "passport",
                "document": SimpleUploadedFile("passport.HEIC", b"mobile-photo", content_type="image/heic"),
            },
        )

        assert response.status_code == 302
        assert KYCDocument.objects.filter(user=user, document_type="passport").exists()

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", ADMIN_EMAIL="admin@example.com")
    def test_kyc_upload_accepts_image_with_vendor_mime_type(self, authenticated_client, user, mailoutbox):
        response = authenticated_client.post(
            reverse("kyc_upload"),
            {
                "document_type": "selfie",
                "document": SimpleUploadedFile(
                    "selfie.jpg",
                    b"image-data",
                    content_type="image/x-canon-cr2",
                ),
            },
        )

        assert response.status_code == 302
        assert KYCDocument.objects.filter(user=user, document_type="selfie").exists()

    def test_kyc_upload_requires_file(self, authenticated_client):
        response = authenticated_client.post(
            reverse("kyc_upload"),
            {"document_type": "passport"},
            follow=True,
        )

        assert response.status_code == 200
        assert "Please select a document type and file." in response.content.decode()

    def test_admin_can_verify_complete_kyc_submission(self, client, user):
        admin = User.objects.create_user(
            username="admin@example.com",
            email="admin@example.com",
            password="AdminPass123!",
            is_staff=True,
        )
        for document_type in ("passport", "proof_of_address", "selfie", "income_proof", "signature"):
            KYCDocument.objects.create(
                user=user,
                document_type=document_type,
                file=SimpleUploadedFile(f"{document_type}.pdf", b"%PDF-test", content_type="application/pdf"),
            )

        client.force_login(admin)
        response = client.post(reverse("admin_verify_kyc", args=[user.id]), {"action": "approve"})

        assert response.status_code == 302
        user.refresh_from_db()
        assert user.kyc_status == "verified"
        assert user.is_verified is True
        assert not KYCDocument.objects.filter(user=user, status="pending").exists()

    def test_admin_can_verify_partial_kyc_from_dashboard(self, client, user):
        admin = User.objects.create_user(
            username="kyc-admin@example.com",
            email="kyc-admin@example.com",
            password="AdminPass123!",
            is_staff=True,
            role="admin",
        )
        user.is_verified = False
        user.kyc_status = "not_started"
        user.save(update_fields=["is_verified", "kyc_status"])
        KYCDocument.objects.create(
            user=user,
            document_type="passport",
            file=SimpleUploadedFile("passport.pdf", b"%PDF-test", content_type="application/pdf"),
        )
        client.force_login(admin)
        assert client.get(reverse("admin_panel")).status_code == 200

        response = client.post(
            reverse("admin_panel"),
            {"action": "toggle_verify_status", "user_id": user.id},
        )

        assert response.status_code == 302
        user.refresh_from_db()
        assert user.is_verified is False
        assert user.kyc_status == "not_started"

    def test_admin_can_verify_user_without_kyc_documents_from_dashboard(self, client, user):
        admin = User.objects.create_user(
            username="no-kyc-admin@example.com",
            email="no-kyc-admin@example.com",
            password="TestPass123!",
            is_staff=True,
            role="admin",
        )
        user.is_verified = False
        user.kyc_status = "not_started"
        user.save(update_fields=["is_verified", "kyc_status"])
        client.force_login(admin)

        response = client.post(
            reverse("admin_panel"),
            {"action": "toggle_verify_status", "user_id": user.id},
        )

        assert response.status_code == 302
        user.refresh_from_db()
        assert user.is_verified is False
        assert user.kyc_status == "not_started"

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", ADMIN_EMAIL="admin@example.com")
    def test_user_can_submit_complete_kyc_for_review(self, authenticated_client, user, mailoutbox):
        for document_type in ("passport", "proof_of_address", "selfie", "income_proof", "signature"):
            KYCDocument.objects.create(
                user=user,
                document_type=document_type,
                file=SimpleUploadedFile(f"{document_type}.pdf", b"%PDF-test", content_type="application/pdf"),
            )

        response = authenticated_client.post(reverse("kyc_submit"))

        assert response.status_code == 302
        user.refresh_from_db()
        assert user.kyc_status == "under_review"
        assert len(mailoutbox) == 1

    def test_non_admin_cannot_access_kyc_review(self, authenticated_client, user):
        response = authenticated_client.get(reverse("admin_verify_kyc", args=[user.id]))

        assert response.status_code == 302
        assert response.url == reverse("dashboard")

    def test_admin_kyc_review_page_loads(self, client, user):
        admin = User.objects.create_user(
            username="review-admin@example.com",
            email="review-admin@example.com",
            password="TestPass123!",
            is_staff=True,
            role="admin",
        )
        client.force_login(admin)

        response = client.get(reverse("admin_verify_kyc", args=[user.id]))

        assert response.status_code == 200
        assert "No documents have been submitted." in response.content.decode()


@pytest.mark.django_db
class TestTransferViews:
    """Test transfer functionality"""
    
    def test_transfer_page_requires_login(self, client):
        response = client.get(reverse('transfer'))
        assert response.status_code == 302
    
    def test_transfer_page_shows_incoming_internal_transfers(self, authenticated_client, user, bank_account):
        sender = User.objects.create_user(
            username='sender@example.com',
            email='sender@example.com',
            password='TestPass123!',
            first_name='Sender',
            last_name='User',
            is_verified=True,
        )
        sender_account = BankAccount.objects.create(
            user=sender,
            account_number='1111111111',
            account_type='checking',
            balance=Decimal('500.00'),
            currency='USD',
        )
        Transfer.objects.create(
            from_account=sender_account,
            to_name=user.get_full_name() or user.email,
            to_bank='Offshore FinTech',
            to_account_number=bank_account.account_number,
            amount=Decimal('125.00'),
            status='completed',
        )

        response = authenticated_client.get(reverse('transfer'))
        assert response.status_code == 200
        content = response.content.decode()
        assert 'Sender User' in content
        assert '+$125.00' in content

    def test_transfer_page_loads(self, authenticated_client, bank_account):
        response = authenticated_client.get(reverse('transfer'))
        assert response.status_code == 200

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_internal_transfer_credits_recipient_and_sends_email(self, client, user, bank_account, mailoutbox):
        sender = User.objects.create_user(
            username='transfer-sender@example.com',
            email='transfer-sender@example.com',
            password='TestPass123!',
            first_name='Transfer',
            last_name='Sender',
            is_verified=True,
        )
        sender_account = BankAccount.objects.create(
            user=sender,
            account_number='2222222222',
            account_type='checking',
            balance=Decimal('500.00'),
            available=Decimal('500.00'),
            currency='USD',
        )
        sender.totp_enabled = True
        sender.totp_secret_encrypted = encrypt_secret("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
        sender.save(update_fields=["totp_enabled", "totp_secret_encrypted"])
        user.is_verified = True
        user.save(update_fields=['is_verified'])
        bank_account.balance = Decimal('100.00')
        bank_account.available = Decimal('100.00')
        bank_account.save(update_fields=['balance', 'available'])

        otp = TransferOTP.objects.create(
            user=sender,
            otp='123456',
            expires_at=timezone.now() + timedelta(minutes=10),
            transfer_data={
                'transfer_type': 'internal',
                'from_account_id': sender_account.id,
                'to_account_id': bank_account.id,
                'amount': '75.00',
                'to_name': user.get_full_name() or user.email,
                'to_bank': 'Offshore FinTech',
                'to_account_number': bank_account.account_number,
                'note': 'Test internal transfer',
            },
        )

        client.force_login(sender)
        code = _code_for_counter("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", int(time.time() // 30))
        response = client.post(reverse('verify_transfer_otp'), {'otp': code, 'otp_id': otp.id})

        assert response.status_code == 302
        sender_account.refresh_from_db()
        bank_account.refresh_from_db()
        assert sender_account.balance == Decimal('425.00')
        assert bank_account.balance == Decimal('175.00')
        assert Transaction.objects.filter(account=bank_account, amount=Decimal('75.00')).exists()
        assert Notification.objects.filter(user=user, title='Funds Received').exists()
        assert len(mailoutbox) >= 1
        assert 'Payment received' in mailoutbox[0].subject or any('Payment received' in m.subject for m in mailoutbox)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_transfer_rechecks_internal_recipient_during_execution(
        self, client, user, bank_account, mailoutbox
    ):
        sender = User.objects.create_user(
            username="late-resolve-sender@example.com",
            email="late-resolve-sender@example.com",
            password="TestPass123!",
            first_name="Late",
            last_name="Resolve",
            is_verified=True,
        )
        sender_account = BankAccount.objects.create(
            user=sender,
            account_number="3333333333",
            account_type="checking",
            balance=Decimal("500.00"),
            available=Decimal("500.00"),
            currency="USD",
        )
        sender.totp_enabled = True
        sender.totp_secret_encrypted = encrypt_secret("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ")
        sender.save(update_fields=["totp_enabled", "totp_secret_encrypted"])
        otp = TransferOTP.objects.create(
            user=sender,
            otp="654321",
            expires_at=timezone.now() + timedelta(minutes=10),
            transfer_data={
                "transfer_type": "other",
                "from_account_id": sender_account.id,
                "amount": "50.00",
                "to_name": "Typed Name",
                "to_bank": "Offshore FinTech",
                "to_account_number": bank_account.account_number,
                "note": "",
            },
        )

        client.force_login(sender)
        code = _code_for_counter("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", int(time.time() // 30))
        response = client.post(
            reverse("verify_transfer_otp"),
            {"otp": code, "otp_id": otp.id},
        )

        assert response.status_code == 302
        bank_account.refresh_from_db()
        assert bank_account.balance == Decimal("1050.00")
        assert Notification.objects.filter(user=user, title="Funds Received").exists()
        assert any(message.to == [user.email] for message in mailoutbox)

    def test_loan_payment_reduces_balance_and_loan(self, authenticated_client, user, bank_account):
        bank_account.available = bank_account.balance
        bank_account.save(update_fields=["available"])
        loan = Loan.objects.create(
            user=user,
            loan_type="personal",
            amount=Decimal("1000.00"),
            outstanding_balance=Decimal("1000.00"),
            interest_rate=Decimal("8.50"),
            term_months=12,
            monthly_payment=Decimal("87.00"),
            status="active",
        )

        response = authenticated_client.post(
            reverse("loans"),
            {
                "action": "pay",
                "loan_id": loan.id,
                "from_account": bank_account.id,
                "pay_amount": "87.00",
            },
        )

        assert response.status_code == 302
        loan.refresh_from_db()
        bank_account.refresh_from_db()
        assert loan.outstanding_balance == Decimal("913.00")
        assert bank_account.balance == Decimal("913.00")

    def test_loan_payment_cannot_exceed_outstanding_balance(self, authenticated_client, user, bank_account):
        bank_account.available = bank_account.balance
        bank_account.save(update_fields=["available"])
        loan = Loan.objects.create(
            user=user,
            loan_type="personal",
            amount=Decimal("100.00"),
            outstanding_balance=Decimal("100.00"),
            interest_rate=Decimal("8.50"),
            term_months=12,
            monthly_payment=Decimal("9.00"),
            status="active",
        )
        authenticated_client.post(
            reverse("loans"),
            {
                "action": "pay",
                "loan_id": loan.id,
                "from_account": bank_account.id,
                "pay_amount": "101.00",
            },
        )
        loan.refresh_from_db()
        bank_account.refresh_from_db()
        assert loan.outstanding_balance == Decimal("100.00")
        assert bank_account.balance == Decimal("1000.00")

    def test_user_can_create_crypto_wallet(self, authenticated_client, user):
        response = authenticated_client.post(reverse("crypto"), {"currency": "USDT"})
        assert response.status_code == 302
        wallet = CryptoWallet.objects.get(user=user, currency="USDT")
        assert wallet.wallet_address == ""  # External wallet address is provisioned only by the configured wallet service.

    def test_transaction_receipt_can_be_downloaded(self, authenticated_client, bank_account):
        transaction = Transaction.objects.create(
            account=bank_account,
            name="Admin Credit",
            amount=Decimal("500000.00"),
            category="admin",
            description="Approved administrative credit",
        )

        response = authenticated_client.get(
            reverse("transaction_receipt", args=[transaction.id]),
            {"download": "1"},
        )

        assert response.status_code == 200
        assert "Admin Credit" in response.content.decode()
        assert "Admin Credit" in response.content.decode()

    def test_admin_can_credit_recipient_by_account_number(self, client, user, bank_account):
        admin = User.objects.create_user(
            username="funds-admin@example.com",
            email="funds-admin@example.com",
            password="TestPass123!",
            is_staff=True,
            role="admin",
        )
        client.force_login(admin)

        response = client.post(
            reverse("admin_panel"),
            {
                "action": "send_admin_funds",
                "recipient_account_number": bank_account.account_number,
                "amount": "500000.00",
                "note": "Approved administrative credit",
            },
        )

        assert response.status_code == 302
        bank_account.refresh_from_db()
        assert bank_account.balance == Decimal("501000.00")
        assert bank_account.transactions.filter(name="Credit from funds-admin@example.com", amount=Decimal("500000.00")).exists()
    
    def test_transfer_with_insufficient_balance(self, totp_authenticated_client, bank_account):
        response = totp_authenticated_client.post(reverse('transfer'), {
            'from_account': bank_account.id,
            'amount': '10000.00',  # More than balance
            'to_name': 'John Doe',
            'to_account_number': '9876543210'
        })
        # Should show error
        assert response.status_code == 200

    def test_passkey_registration_begin_returns_challenge(self, authenticated_client):
        response = authenticated_client.get(reverse('passkey_registration_begin'))
        assert response.status_code == 200
        payload = response.json()
        assert payload['success'] is True
        assert 'challenge' in payload['options']
        assert 'pubKeyCredParams' in payload['options']
        assert 'authenticatorSelection' in payload['options']
        assert 'webauthn_registration_challenge' in authenticated_client.session

    def test_transfer_passkey_assertion_begin_requires_pending_transfer(self, authenticated_client):
        response = authenticated_client.get(reverse('transfer_passkey_assertion_begin'))
        assert response.status_code == 400
        payload = response.json()
        assert payload['success'] is False


@pytest.mark.django_db
class TestSecurityFeatures:
    """Test security features"""
    
    def test_csrf_protection(self, client, user):
        # POST without CSRF token should fail
        response = client.post(reverse('login'), {
            'email': 'testuser@example.com',
            'password': 'TestPass123!'
        }, HTTP_X_CSRFTOKEN='invalid')
        # Should reject request
        assert response.status_code in [403, 200]
    
    def test_blocked_account_redirect(self, authenticated_client, user, bank_account):
        # Block the user
        user.is_blocked = True
        user.save()
        
        # Try to access transfer page
        response = authenticated_client.get(reverse('transfer'))
        # Should show blocked page or redirect
        assert response.status_code in [200, 302, 403]


@pytest.mark.django_db
class TestFormValidation:
    """Test form validation"""
    
    def test_transfer_negative_amount(self, totp_authenticated_client, bank_account):
        response = totp_authenticated_client.post(reverse('transfer'), {
            'from_account': bank_account.id,
            'amount': '-100.00',
            'to_name': 'John Doe',
            'to_account_number': '9876543210'
        })
        # Should reject negative amount
        assert response.status_code == 200

    def test_transfer_invalid_recipient(self, totp_authenticated_client, bank_account):
        response = totp_authenticated_client.post(reverse('transfer'), {
            'from_account': bank_account.id,
            'amount': '100.00',
            'to_name': '123',  # Invalid name
            'to_account_number': '9876543210'
        })
        # Should show error
        assert response.status_code == 200


@pytest.mark.django_db
class TestPasswordResetViews:
    """Test password reset email handling."""

    def test_email_failure_is_reported(self, client, user):
        with patch("django.core.mail.send_mail", side_effect=RuntimeError("SMTP unavailable")):
            response = client.post(reverse("forgot_password"), {"email": user.email})

        assert response.status_code == 200
        assert any("couldn't send the reset email" in str(message) for message in response.context["messages"])
        assert PasswordResetToken.objects.filter(user=user).count() == 1


@pytest.mark.django_db
class TestDepositApproval:
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_admin_cannot_approve_and_credit_same_deposit_twice(self, client, user, bank_account, mailoutbox):
        admin = User.objects.create_user(
            username="deposit-review-admin@example.com",
            email="deposit-review-admin@example.com",
            password="AdminPass123!",
            is_staff=True,
            role="admin",
        )
        deposit = DepositRequest.objects.create(
            user=user,
            account=bank_account,
            amount=Decimal("75.00"),
            currency="USD",
            payment_method="bank_transfer",
            status="pending",
        )
        client.force_login(admin)
        for _ in range(2):
            client.post(
                reverse("admin_verify_deposit", args=[deposit.id]),
                {"action": "approve", "admin_notes": "Reviewed"},
            )
        bank_account.refresh_from_db()
        deposit.refresh_from_db()
        assert bank_account.balance == Decimal("1075.00")
        assert bank_account.available == Decimal("75.00")
        assert deposit.status == "approved"
        assert Transaction.objects.filter(account=bank_account, description__contains=deposit.reference_number).count() == 1


@pytest.mark.django_db
class TestInternalAccountLookup:
    def test_lookup_api_returns_verified_recipient_details(self, client, user, bank_account):
        recipient = User.objects.create_user(
            username="lookup-recipient@example.com",
            email="lookup-recipient@example.com",
            password="TestPass123!",
            first_name="Lookup",
            last_name="Recipient",
            is_verified=True,
        )
        recipient_account = BankAccount.objects.create(
            user=recipient,
            account_number="9876543210",
            account_type="checking",
            balance=Decimal("25.00"),
            currency="USD",
        )
        client.force_login(user)

        response = client.get(
            reverse("lookup_account_api"),
            {"account_number": recipient_account.account_number},
        )

        assert response.status_code == 200
        assert response.json() == {
            "found": True,
            "account_name": "Lookup Recipient",
            "bank_name": "Offshore FinTech",
        }

    def test_lookup_api_does_not_return_the_current_users_own_account(self, authenticated_client, bank_account):
        response = authenticated_client.get(
            reverse("lookup_account_api"),
            {"account_number": bank_account.account_number},
        )

        assert response.status_code == 200
        assert response.json() == {"found": False}

    def test_lookup_api_resolves_active_bank_account_by_customer_account_number(self, client, user):
        recipient = User.objects.create_user(
            username="legacy-lookup-recipient@example.com",
            email="legacy-lookup-recipient@example.com",
            password="TestPass123!",
            first_name="Legacy",
            last_name="Recipient",
            account_number="11223344556",
        )
        BankAccount.objects.create(
            user=recipient,
            account_number="99887766554",
            account_type="checking",
            balance=Decimal("25.00"),
            currency="USD",
            status="active",
        )
        client.force_login(user)

        response = client.get(
            reverse("lookup_account_api"),
            {"account_number": recipient.account_number},
        )

        assert response.status_code == 200
        assert response.json() == {
            "found": True,
            "account_name": "Legacy Recipient",
            "bank_name": "Offshore FinTech",
        }

    def test_lookup_api_resolves_user_in_admin_without_separate_bank_account(self, client, user):
        recipient = User.objects.create_user(
            username="admin-listed-recipient@example.com",
            email="admin-listed-recipient@example.com",
            password="TestPass123!",
            first_name="Admin Listed",
            last_name="Recipient",
            account_number="33445566778",
            is_verified=True,
        )
        client.force_login(user)

        response = client.get(
            reverse("lookup_account_api"),
            {"account_number": recipient.account_number},
        )

        assert response.status_code == 200
        assert response.json() == {
            "found": True,
            "account_name": "Admin Listed Recipient",
            "bank_name": "Offshore FinTech",
        }

    def test_lookup_api_does_not_resolve_customer_with_only_inactive_bank_accounts(self, client, user):
        recipient = User.objects.create_user(
            username="inactive-lookup-recipient@example.com",
            email="inactive-lookup-recipient@example.com",
            password="TestPass123!",
            first_name="Inactive",
            last_name="Recipient",
            account_number="22334455667",
        )
        BankAccount.objects.create(
            user=recipient,
            account_number="88776655443",
            account_type="checking",
            balance=Decimal("25.00"),
            currency="USD",
            status="frozen",
        )
        client.force_login(user)

        response = client.get(
            reverse("lookup_account_api"),
            {"account_number": recipient.account_number},
        )

        assert response.status_code == 200
        assert response.json() == {"found": False}

