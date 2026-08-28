import os

from django.core.management.base import BaseCommand
from django.utils import timezone
from decimal import Decimal
from datetime import date, timedelta

from banking.models import (
    CustomUser,
    BankAccount,
    Transaction,
    Card,
    Bill,
    Transfer,
    Loan,
    Beneficiary,
    SavingsGoal,
    Notification,
    LoginActivity,
)


class Command(BaseCommand):
    help = "Seed the database with demo data"

    def handle(self, *args, **kwargs):
        self.stdout.write("Seeding demo data...")

        # Create demo user
        if not CustomUser.objects.filter(username="john@example.com").exists():
            user = CustomUser.objects.create_user(
                username="john@example.com",
                email="john@example.com",
                password="password123",
                first_name="John",
                last_name="Smith",
                role="user",
                account_number="****4521",
                phone="1-555-234-5678",
                credit_score=742,
            )
            self.stdout.write("  Created user: john@example.com / password123")
        else:
            user = CustomUser.objects.get(username="john@example.com")
            self.stdout.write("  User already exists")

        # Create admin user
        if not CustomUser.objects.filter(username="admin@offshorebank.us").exists():
            CustomUser.objects.create_user(
                username="admin@offshorebank.us",
                email="admin@offshorebank.us",
                password=os.environ.get("DEMO_ADMIN_PASSWORD"),
                first_name="Admin",
                last_name="User",
                role="admin",
                account_number="****0001",
                is_staff=True,
                credit_score=800,
            )
            self.stdout.write("  Created admin: admin@offshorebank.us (password supplied by environment)")
        else:
            self.stdout.write("  Admin already exists")

        # Create bank accounts
        if not user.bank_accounts.exists():
            checking = BankAccount.objects.create(
                user=user,
                name="Main Checking",
                account_number="1234-5678-9012-4521",
                account_type="checking",
                balance=Decimal("24850.00"),
                available=Decimal("24350.00"),
                interest_rate=Decimal("0.01"),
                opened_date=date(2020, 3, 15),
            )
            savings = BankAccount.objects.create(
                user=user,
                name="Premium Savings",
                account_number="1234-5678-9012-7832",
                account_type="savings",
                balance=Decimal("158420.50"),
                available=Decimal("158420.50"),
                interest_rate=Decimal("2.50"),
                opened_date=date(2019, 8, 22),
            )
            investment = BankAccount.objects.create(
                user=user,
                name="Investment Account",
                account_number="1234-5678-9012-9012",
                account_type="investment",
                balance=Decimal("45200.00"),
                available=Decimal("45200.00"),
                interest_rate=Decimal("4.20"),
                opened_date=date(2021, 1, 10),
            )
            self.stdout.write("  Created bank accounts")

            # Transactions
            tx_data = [
                (checking, "Salary Deposit", Decimal("5200.00"), "income", 0),
                (checking, "Amazon Prime", Decimal("-14.99"), "shopping", 1),
                (checking, "Netflix", Decimal("-15.99"), "entertainment", 1),
                (checking, "Uber Ride", Decimal("-24.50"), "transport", 2),
                (checking, "Starbucks", Decimal("-6.75"), "food", 3),
                (checking, "Electric Bill", Decimal("-125.50"), "bills", 5),
                (checking, "Grocery Store", Decimal("-89.20"), "food", 6),
                (checking, "Gas Station", Decimal("-65.50"), "transport", 7),
                (checking, "Restaurant Dinner", Decimal("-48.00"), "food", 8),
                (checking, "Spotify", Decimal("-9.99"), "entertainment", 9),
                (checking, "Pharmacy", Decimal("-32.50"), "health", 10),
                (savings, "Interest Credit", Decimal("329.38"), "income", 30),
                (investment, "Dividend Payment", Decimal("180.00"), "income", 15),
                (checking, "Online Shopping", Decimal("-199.00"), "shopping", 12),
                (checking, "Insurance Premium", Decimal("-250.00"), "bills", 20),
            ]
            for acc, name, amount, cat, days_ago in tx_data:
                Transaction.objects.create(
                    account=acc,
                    name=name,
                    amount=amount,
                    category=cat,
                    date=timezone.now() - timezone.timedelta(days=days_ago),
                )
            self.stdout.write("  Created transactions")

            # Transfers
            Transfer.objects.create(
                from_account=checking,
                to_name="Sarah Johnson",
                to_bank="Chase Bank",
                to_account_number="****8834",
                amount=Decimal("500.00"),
                note="Dinner split",
                status="completed",
                date=timezone.now() - timezone.timedelta(hours=2),
            )
            Transfer.objects.create(
                from_account=checking,
                to_name="Rent Payment",
                to_bank="External",
                to_account_number="****2291",
                amount=Decimal("2000.00"),
                status="completed",
                date=timezone.now() - timezone.timedelta(days=13),
            )
            self.stdout.write("  Created transfers")
        else:
            checking = user.bank_accounts.filter(account_type="checking").first()
            self.stdout.write("  Bank accounts already exist")

        # Cards
        if not user.cards.exists():
            Card.objects.create(
                user=user,
                name="Platinum Card",
                number="4521000000008834",
                expiry="09/28",
                card_type="visa",
                credit_limit=Decimal("50000"),
                used=Decimal("12450"),
                rewards=45230,
                cashback=Decimal("2.5"),
                color="from-gray-800 to-gray-600",
            )
            Card.objects.create(
                user=user,
                name="Gold Rewards",
                number="5421000000002291",
                expiry="03/27",
                card_type="mastercard",
                credit_limit=Decimal("25000"),
                used=Decimal("8200"),
                rewards=28500,
                cashback=Decimal("1.5"),
                color="from-amber-500 to-yellow-600",
            )
            self.stdout.write("  Created cards")

        # Bills
        if not user.bills.exists():
            today = date.today()
            bills_data = [
                ("Electric Company", Decimal("125.50"), today + timedelta(days=3), "utilities", True),
                ("Internet Service", Decimal("79.99"), today + timedelta(days=5), "phone", True),
                ("Water & Sewer", Decimal("45.00"), today + timedelta(days=8), "utilities", False),
                ("Phone Bill", Decimal("85.00"), today + timedelta(days=11), "phone", False),
                ("Insurance Premium", Decimal("250.00"), today + timedelta(days=13), "insurance", True),
            ]
            for name, amount, due, cat, auto in bills_data:
                Bill.objects.create(
                    user=user,
                    name=name,
                    amount=amount,
                    due_date=due,
                    category=cat,
                    auto_pay=auto,
                )
            self.stdout.write("  Created bills")

        # Loans
        if not user.loans.exists() and checking:
            Loan.objects.create(
                user=user,
                loan_type="home",
                amount=Decimal("250000"),
                outstanding_balance=Decimal("218500.00"),
                interest_rate=Decimal("5.5"),
                term_months=360,
                monthly_payment=Decimal("1419.47"),
                disbursement_account=checking,
                status="active",
                purpose="Home purchase - 123 Main Street",
                next_payment_date=date.today() + timedelta(days=15),
                start_date=date(2021, 6, 1),
            )
            Loan.objects.create(
                user=user,
                loan_type="auto",
                amount=Decimal("32000"),
                outstanding_balance=Decimal("18750.00"),
                interest_rate=Decimal("4.9"),
                term_months=60,
                monthly_payment=Decimal("604.12"),
                disbursement_account=checking,
                status="active",
                purpose="2021 Toyota Camry",
                next_payment_date=date.today() + timedelta(days=22),
                start_date=date(2022, 1, 15),
            )
            self.stdout.write("  Created loans")

        # Beneficiaries
        if not user.beneficiaries.exists():
            bens = [
                ("Sarah J.", "Sarah Johnson", "Chase Bank", "****8834", True),
                ("Mike W.", "Mike Wilson", "Bank of America", "****2291", False),
                ("Emily B.", "Emily Brown", "Wells Fargo", "****5567", True),
                ("David L.", "David Lee", "Citibank", "****9912", False),
                ("Mom", "Mary Smith", "Offshore FinTech", "****3301", True),
            ]
            for nick, full, bank, acc, fav in bens:
                Beneficiary.objects.create(
                    user=user,
                    nickname=nick,
                    full_name=full,
                    bank_name=bank,
                    account_number=acc,
                    is_favorite=fav,
                )
            self.stdout.write("  Created beneficiaries")

        # Savings Goals
        if not user.savings_goals.exists() and checking:
            SavingsGoal.objects.create(
                user=user,
                name="Emergency Fund",
                category="emergency",
                target_amount=Decimal("20000"),
                current_amount=Decimal("12500"),
                linked_account=checking,
            )
            SavingsGoal.objects.create(
                user=user,
                name="Dream Vacation",
                category="vacation",
                target_amount=Decimal("5000"),
                current_amount=Decimal("1800"),
                deadline=date.today() + timedelta(days=180),
            )
            SavingsGoal.objects.create(
                user=user,
                name="New Laptop",
                category="gadgets",
                target_amount=Decimal("2000"),
                current_amount=Decimal("2000"),
                is_achieved=True,
            )
            self.stdout.write("  Created savings goals")

        # Notifications
        if not user.notifications.exists():
            notifs = [
                (
                    "Transfer of $500 completed",
                    "Your transfer to Sarah Johnson was successful.",
                    "transaction",
                    True,
                    0,
                ),
                ("Bill payment due soon", "Electric Company bill of $125.50 is due in 3 days.", "system", False, 1),
                ("Security Alert", "New login detected from Chrome on Desktop.", "security", False, 2),
                ("Loan Payment Due", "Your home loan payment of $1, 419.47 is due in 15 days.", "loan", False, 5),
                ("Savings Goal Update", "You're 62% toward your Emergency Fund goal!", "promotion", True, 7),
                ("New Feature Available", "You can now request a cheque book online.", "system", True, 10),
            ]
            for title, msg, ntype, read, days in notifs:
                Notification.objects.create(
                    user=user,
                    title=title,
                    message=msg,
                    notification_type=ntype,
                    is_read=read,
                    created_at=timezone.now() - timezone.timedelta(days=days),
                )
            self.stdout.write("  Created notifications")

        # Login Activity
        if not user.login_activities.exists():
            activities = [
                ("192.168.1.1", "Desktop", "Chrome", "New York, US", "success", 0),
                ("192.168.1.1", "Mobile", "Safari", "New York, US", "success", 1),
                ("192.168.1.100", "Desktop", "Firefox", "New York, US", "success", 3),
                ("10.0.0.5", "Desktop", "Chrome", "Boston, US", "failed", 5),
                ("192.168.1.1", "Desktop", "Chrome", "New York, US", "success", 7),
            ]
            for ip, device, browser, loc, status, days in activities:
                LoginActivity.objects.create(
                    user=user,
                    ip_address=ip,
                    device=device,
                    browser=browser,
                    location=loc,
                    status=status,
                    created_at=timezone.now() - timezone.timedelta(days=days),
                )
            self.stdout.write("  Created login activity")

        self.stdout.write(self.style.SUCCESS("\nDemo data seeded successfully!"))
        self.stdout.write("  User login:  john@example.com / password123")
        self.stdout.write("  Admin login: admin@offshorebank.us (use the privately configured password)")
        self.stdout.write("  Admin panel: /admin-panel/")
