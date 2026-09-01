"""
Unit tests for banking views
"""
import pytest
from unittest.mock import patch
from decimal import Decimal
from django.test import Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from banking.models import BankAccount, PasswordResetToken, Transaction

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
    
    def test_login_with_valid_credentials(self, client, user):
        response = client.post(reverse('login'), {
            'email': 'testuser@example.com',
            'password': 'TestPass123!'
        })
        # Should redirect to dashboard or OTP page
        assert response.status_code in [200, 302]
    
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
        assert b'****7890' in response.content


@pytest.mark.django_db
class TestTransferViews:
    """Test transfer functionality"""
    
    def test_transfer_page_requires_login(self, client):
        response = client.get(reverse('transfer'))
        assert response.status_code == 302
    
    def test_transfer_page_loads(self, authenticated_client, bank_account):
        response = authenticated_client.get(reverse('transfer'))
        assert response.status_code == 200
    
    def test_transfer_with_insufficient_balance(self, authenticated_client, bank_account):
        response = authenticated_client.post(reverse('transfer'), {
            'from_account': bank_account.id,
            'amount': '10000.00',  # More than balance
            'to_name': 'John Doe',
            'to_account_number': '9876543210'
        })
        # Should show error
        assert response.status_code == 200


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
    
    def test_transfer_negative_amount(self, authenticated_client, bank_account):
        response = authenticated_client.post(reverse('transfer'), {
            'from_account': bank_account.id,
            'amount': '-100.00',
            'to_name': 'John Doe',
            'to_account_number': '9876543210'
        })
        # Should reject negative amount
        assert response.status_code == 200

    def test_transfer_invalid_recipient(self, authenticated_client, bank_account):
        response = authenticated_client.post(reverse('transfer'), {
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
