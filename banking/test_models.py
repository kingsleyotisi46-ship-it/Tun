"""
Unit tests for banking models
"""
import pytest
from django.db import IntegrityError, transaction
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.utils import timezone
from banking.models import (
    BankAccount, Transaction, Card, Loan, 
    Beneficiary, SavingsGoal, Bill, Transfer
)

User = get_user_model()


@pytest.fixture
def user():
    """Create a test user"""
    return User.objects.create_user(
        username='testuser@example.com',
        email='testuser@example.com',
        password='TestPass123!',
        first_name='Test',
        last_name='User'
    )


@pytest.fixture
def bank_account(user):
    """Create a test bank account"""
    return BankAccount.objects.create(
        user=user,
        account_number='1234567890',
        account_type='checking',
        balance=Decimal('1000.00'),
        currency='USD'
    )


@pytest.mark.django_db
class TestCustomUser:
    """Test CustomUser model"""
    
    def test_user_creation(self, user):
        assert user.email == 'testuser@example.com'
        assert user.get_full_name() == 'Test User'
        assert user.credit_score == 720
    
    def test_nonempty_customer_account_number_is_unique(self, user):
        user.account_number = "11122233344"
        user.save(update_fields=["account_number"])
        duplicate = User.objects.create_user(
            username="duplicate-account-number@example.com",
            email="duplicate-account-number@example.com",
            password="TestPass123!",
        )
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                duplicate.account_number = user.account_number
                duplicate.save(update_fields=["account_number"])

    def test_user_initials(self, user):
        assert user.initials == 'TU'
    
    def test_credit_score_label(self, user):
        user.credit_score = 850
        label, _, _ = user.credit_score_label
        assert label == 'Exceptional'
        
        user.credit_score = 600
        label, _, _ = user.credit_score_label
        assert label == 'Fair'


@pytest.mark.django_db
class TestBankAccount:
    """Test BankAccount model"""
    
    def test_account_creation(self, bank_account):
        assert bank_account.balance == Decimal('1000.00')
        assert bank_account.account_type == 'checking'
    
    def test_account_str(self, bank_account):
        assert str(bank_account) == " (****7890)"


@pytest.mark.django_db
class TestTransaction:
    """Test Transaction model"""
    
    def test_transaction_debit(self, bank_account):
        initial_balance = bank_account.balance
        transaction = Transaction.objects.create(
            account=bank_account,
            name='Test debit',
            category='other',
            amount=Decimal('-100.00'),
            description='Test debit'
        )
        assert transaction.account == bank_account
        assert transaction.amount == Decimal('-100.00')
        assert bank_account.balance == initial_balance
    
    def test_transaction_credit(self, bank_account):
        initial_balance = bank_account.balance
        transaction = Transaction.objects.create(
            account=bank_account,
            name='Test credit',
            category='income',
            amount=Decimal('200.00'),
            description='Test credit'
        )
        assert transaction.is_credit


@pytest.mark.django_db
class TestCard:
    """Test Card model"""
    
    def test_card_creation(self, user, bank_account):
        card = Card.objects.create(
            user=user,
            name='Test Card',
            number='4111111111111111',
            card_type='visa',
            credit_limit=Decimal('5000.00'),
            used=Decimal('1000.00')
        )
        assert card.available == Decimal('4000.00')
    
    def test_card_utilization(self, user, bank_account):
        card = Card.objects.create(
            user=user,
            name='Test Card',
            number='4111111111111111',
            card_type='visa',
            credit_limit=Decimal('5000.00'),
            used=Decimal('2500.00')
        )
        assert card.usage_percent == 50


@pytest.mark.django_db
class TestLoan:
    """Test Loan model"""
    
    def test_loan_monthly_payment(self, user, bank_account):
        loan = Loan.objects.create(
            user=user,
            loan_type='personal',
            amount=Decimal('10000.00'),
            outstanding_balance=Decimal('10000.00'),
            interest_rate=Decimal('10.0'),
            term_months=12,
            monthly_payment=Decimal('879.16')
        )
        assert loan.monthly_payment > 0
        assert loan.amount > loan.outstanding_balance - Decimal('0.01')
    
    def test_loan_progress(self, user, bank_account):
        loan = Loan.objects.create(
            user=user,
            loan_type='personal',
            amount=Decimal('10000.00'),
            outstanding_balance=Decimal('5000.00'),
            interest_rate=Decimal('10.0'),
            term_months=12,
            monthly_payment=Decimal('879.16')
        )
        assert loan.progress_percent == 50


@pytest.mark.django_db
class TestBeneficiary:
    """Test Beneficiary model"""
    
    def test_beneficiary_creation(self, user):
        beneficiary = Beneficiary.objects.create(
            user=user,
            nickname='John',
            full_name='John Doe',
            account_number='9876543210',
            bank_name='Test Bank'
        )
        assert str(beneficiary) == 'John (9876543210)'


@pytest.mark.django_db
class TestSavingsGoal:
    """Test SavingsGoal model"""
    
    def test_goal_progress(self, user):
        goal = SavingsGoal.objects.create(
            user=user,
            name='Vacation',
            target_amount=Decimal('5000.00'),
            current_amount=Decimal('2500.00'),
            deadline=timezone.now().date()
        )
        assert goal.progress_percent == 50
        assert not goal.is_achieved
        
        goal.current_amount = Decimal('5000.00')
        goal.save()
        assert goal.progress_percent == 100
