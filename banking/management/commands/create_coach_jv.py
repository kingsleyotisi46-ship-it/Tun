"""
Django management command to create the COACH_JV user account.
Run: python manage.py create_coach_jv
"""

from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal
import random
import string


class Command(BaseCommand):
    help = "Create COACH_JV (John Vasquez) account with full 8-year history"

    def handle(self, *args, **options):
        from banking.models import (
            CustomUser,
            BankAccount,
            Transaction,
            Card,
            Bill,
            Beneficiary,
            SavingsGoal,
            Notification,
            LoginActivity,
            CryptoWallet,
            CryptoTransaction,
        )

        # Check if user exists
        if CustomUser.objects.filter(email="johnvasquez@outlook.com").exists():
            self.stdout.write(self.style.WARNING("User johnvasquez@outlook.com already exists!"))
            return

        self.stdout.write("Creating COACH_JV (John Vasquez) account...")

        # Create user - username must be email for login to work
        user = CustomUser.objects.create_user(
            username="johnvasquez@outlook.com",
            email="johnvasquez@outlook.com",
            password="Coach2024!",
            first_name="John",
            last_name="Vasquez",
            role="user",
            phone="+1 (305) 555-8847",
            address="2847 Ocean Drive, Miami Beach, FL 33139",
            date_of_birth=date(1978, 6, 15),
            credit_score=812,
            is_verified=True,
            is_blocked=False,
        )
        user.date_joined = timezone.now() - timedelta(days=8 * 365 + 60)
        user.save()
        self.stdout.write(f"  ✓ User created: {user.username}")

        # Create bank accounts
        checking = BankAccount.objects.create(
            user=user,
            name="Premium Checking",
            account_number="4821093756",
            account_type="checking",
            balance=Decimal("586245.89"),
            available=Decimal("586245.89"),
            currency="USD",
            status="active",
            opened_date=date(2016, 3, 12),
        )
        savings = BankAccount.objects.create(
            user=user,
            name="High-Yield Savings",
            account_number="4821093891",
            account_type="savings",
            balance=Decimal("125680.00"),
            available=Decimal("125680.00"),
            interest_rate=Decimal("4.25"),
            currency="USD",
            status="active",
            opened_date=date(2016, 5, 8),
        )
        investment = BankAccount.objects.create(
            user=user,
            name="Investment Portfolio",
            account_number="4821094102",
            account_type="investment",
            balance=Decimal("342890.55"),
            available=Decimal("342890.55"),
            currency="USD",
            status="active",
            opened_date=date(2017, 1, 20),
        )
        accounts = [checking, savings, investment]
        self.stdout.write("  ✓ Created 3 bank accounts (Total: $1, 054, 816.44)")

        # Create crypto wallets
        btc_wallet = CryptoWallet.objects.create(
            user=user,
            currency="BTC",
            balance=Decimal("189.54000000"),
            wallet_address="bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh",
        )
        CryptoWallet.objects.create(
            user=user,
            currency="USDT",
            balance=Decimal("905.00"),
            wallet_address="0x742d35Cc6634C0532925a3b844Bc9e7595f2bD21",
        )
        self.stdout.write("  ✓ Created crypto wallets (189.54 BTC, $905 USDT)")

        # Create cards
        Card.objects.create(
            user=user,
            name="Platinum Rewards",
            number="4532890123456789",
            expiry="08/28",
            card_type="visa",
            credit_limit=Decimal("50000.00"),
            used=Decimal("8450.25"),
            rewards=125000,
            cashback=Decimal("2.0"),
            status="active",
            color="from-slate-800 to-slate-600",
        )
        Card.objects.create(
            user=user,
            name="Business Elite",
            number="5425678901234567",
            expiry="12/27",
            card_type="mastercard",
            credit_limit=Decimal("75000.00"),
            used=Decimal("12890.00"),
            rewards=89500,
            cashback=Decimal("1.5"),
            status="active",
            color="from-amber-700 to-amber-500",
        )
        self.stdout.write("  ✓ Created 2 credit cards")

        # Create beneficiaries
        beneficiaries_data = [
            ("Mike", "Michael Thompson", "Chase Bank", "9283746510", True),
            ("Sarah", "Sarah Williams", "Bank of America", "8374625190", True),
            ("Mom", "Maria Vasquez", "Wells Fargo", "7462839105", True),
            ("Business Partner", "Robert Chen", "Citibank", "6293847512", False),
            ("Gym Supplier", "FitPro Equipment Inc", "HSBC", "5847293610", False),
            ("David", "David Martinez", "Chase Bank", "4829374615", False),
            ("Accountant", "Jennifer Ross CPA", "First National", "3948271650", False),
            ("Real Estate", "Miami Realty LLC", "Bank of America", "2837465910", False),
        ]
        for nick, name, bank, acct, fav in beneficiaries_data:
            Beneficiary.objects.create(
                user=user,
                nickname=nick,
                full_name=name,
                bank_name=bank,
                account_number=acct,
                is_favorite=fav,
                last_transfer_at=timezone.now() - timedelta(days=random.randint(5, 365)),
            )
        self.stdout.write("  ✓ Created 8 beneficiaries")

        # Create savings goals
        SavingsGoal.objects.create(
            user=user,
            name="Beach House Fund",
            category="home",
            target_amount=Decimal("500000.00"),
            current_amount=Decimal("342500.00"),
            deadline=date(2026, 12, 31),
            linked_account=savings,
            is_achieved=False,
        )
        SavingsGoal.objects.create(
            user=user,
            name="Yacht Purchase",
            category="other",
            target_amount=Decimal("250000.00"),
            current_amount=Decimal("185000.00"),
            deadline=date(2027, 6, 15),
            is_achieved=False,
        )
        SavingsGoal.objects.create(
            user=user,
            name="Emergency Fund",
            category="emergency",
            target_amount=Decimal("100000.00"),
            current_amount=Decimal("100000.00"),
            is_achieved=True,
        )
        self.stdout.write("  ✓ Created 3 savings goals")

        # Create bills
        bills_data = [
            ("Electric Company", Decimal("285.00"), 15, "utilities", True, False),
            ("Internet & Cable", Decimal("189.99"), 22, "phone", True, False),
            ("Home Insurance", Decimal("450.00"), 1, "insurance", True, False),
            ("Netflix Premium", Decimal("22.99"), 10, "subscriptions", True, True),
            ("Gym Membership", Decimal("149.00"), 5, "other", True, True),
            ("Property Tax", Decimal("2850.00"), 28, "other", False, False),
        ]
        for name, amt, day, cat, auto, paid in bills_data:
            Bill.objects.create(
                user=user, name=name, amount=amt, due_date=date(2026, 4, day), category=cat, auto_pay=auto, is_paid=paid
            )
        self.stdout.write("  ✓ Created 6 bills")

        # Create notifications
        notifications_data = [
            ("Welcome to Premium Banking", "Your account has been verified.", "system", True, -2900),
            ("Large Deposit Received", "A deposit of $125, 000.00 was credited.", "transaction", True, -2850),
            ("Investment Portfolio Update", "Your quarterly returns are ready.", "transaction", True, -2700),
            ("Security Alert", "New device login detected from Miami, FL.", "security", True, -2500),
            ("Card Approved", "Your Platinum Rewards card has been approved.", "card", True, -2400),
            ("New Statement Available", "Your monthly statement is ready.", "system", False, -30),
            ("Savings Goal Progress", "You are 68% towards your Beach House Fund!", "system", False, -15),
            ("Rewards Milestone", "You have earned 125, 000 rewards points!", "promotion", False, -5),
        ]
        for title, msg, ntype, read, days in notifications_data:
            Notification.objects.create(
                user=user,
                title=title,
                message=msg,
                notification_type=ntype,
                is_read=read,
                created_at=timezone.now() + timedelta(days=days),
            )
        self.stdout.write("  ✓ Created 8 notifications")

        # Create login history
        devices = [
            ("Desktop", "Chrome", "Miami, FL", "success"),
            ("Mobile", "Safari", "Miami Beach, FL", "success"),
            ("Desktop", "Firefox", "Fort Lauderdale, FL", "success"),
        ]
        for i in range(15):
            dev = random.choice(devices)
            LoginActivity.objects.create(
                user=user,
                ip_address=f"192.168.{random.randint(1, 255)}.{random.randint(1, 255)}",
                device=dev[0],
                browser=dev[1],
                location=dev[2],
                status=dev[3],
                created_at=timezone.now() - timedelta(days=random.randint(1, 2900)),
            )
        self.stdout.write("  ✓ Created 15 login activities")

        # Generate 8 years of transaction history
        self.stdout.write("  Generating 8 years of transaction history...")

        INCOME_SOURCES = [
            ("Salary Deposit - Vasquez Coaching LLC", "income", (15000, 35000)),
            ("Client Payment Received", "income", (2000, 15000)),
            ("Wire Transfer - Investment Returns", "income", (5000, 50000)),
            ("Dividend Payment - Stock Portfolio", "income", (500, 5000)),
            ("Rental Income", "income", (3500, 4500)),
            ("Business Revenue Deposit", "income", (8000, 25000)),
        ]
        EXPENSES = [
            ("Amazon.com", "shopping", (50, 500)),
            ("Whole Foods Market", "food", (100, 400)),
            ("Ruth's Chris Steak House", "food", (200, 600)),
            ("Uber Black", "transport", (50, 150)),
            ("Shell Premium Gas", "transport", (80, 150)),
            ("Florida Power & Light", "bills", (200, 400)),
            ("AT&T Wireless", "bills", (150, 250)),
            ("CVS Pharmacy", "health", (30, 200)),
            ("Equinox Miami Beach", "health", (250, 350)),
            ("Netflix", "entertainment", (15, 25)),
            ("Miami Heat Tickets", "entertainment", (500, 2000)),
        ]
        TRANSFERS = ["Michael Thompson", "Sarah Williams", "Maria Vasquez", "Robert Chen", "David Martinez"]

        end_date = timezone.now()
        start_date = end_date - timedelta(days=8 * 365)
        current_date = start_date
        total_created = 0
        tx_batch = []

        while current_date < end_date:
            week_end = current_date + timedelta(days=7)
            num_tx = random.randint(8, 18)

            for _ in range(num_tx):
                tx_date = current_date + timedelta(
                    days=random.randint(0, 6), hours=random.randint(6, 22), minutes=random.randint(0, 59)
                )
                if tx_date > end_date:
                    break

                account = random.choice(accounts)
                tx_type = random.choices(
                    ["income", "expense", "transfer_out", "transfer_in"], weights=[20, 45, 20, 15], k=1
                )[0]

                if tx_type == "income":
                    tpl = random.choice(INCOME_SOURCES)
                    name, category = tpl[0], tpl[1]
                    amount = Decimal(str(random.randint(*tpl[2])))
                elif tx_type == "transfer_out":
                    recipient = random.choice(TRANSFERS)
                    name = f"Transfer to {recipient}"
                    category, amount = "transfer", -Decimal(str(random.randint(500, 15000)))
                elif tx_type == "transfer_in":
                    sender = random.choice(TRANSFERS)
                    name = f"Transfer from {sender}"
                    category, amount = "transfer", Decimal(str(random.randint(200, 8000)))
                else:
                    tpl = random.choice(EXPENSES)
                    name, category = tpl[0], tpl[1]
                    amount = -Decimal(str(random.randint(*tpl[2])))

                tx_batch.append(
                    Transaction(
                        account=account, name=name, amount=amount, category=category, date=tx_date, description=""
                    )
                )
                total_created += 1

            current_date = week_end

            if len(tx_batch) >= 500:
                Transaction.objects.bulk_create(tx_batch)
                tx_batch = []

        if tx_batch:
            Transaction.objects.bulk_create(tx_batch)

        self.stdout.write(f"  ✓ Created {total_created:, } transactions")

        # Crypto transactions
        crypto_txs = [
            ("deposit", Decimal("50.0"), "Initial BTC purchase", -2800),
            ("deposit", Decimal("25.0"), "BTC wire transfer", -2500),
            ("deposit", Decimal("75.0"), "Investment return", -2100),
            ("deposit", Decimal("30.0"), "Mining rewards", -1800),
            ("withdrawal", Decimal("-5.0"), "Withdrawal to cold storage", -1500),
            ("deposit", Decimal("20.0"), "Trading profit", -1200),
        ]
        for tx_type, amount, note, days_ago in crypto_txs:
            CryptoTransaction.objects.create(
                wallet=btc_wallet,
                transaction_type=tx_type,
                amount=amount,
                tx_hash="tx_" + "".join(random.choices(string.ascii_lowercase + string.digits, k=32)),
                note=note,
                created_at=timezone.now() + timedelta(days=days_ago),
            )
        self.stdout.write("  ✓ Created 6 crypto transactions")

        self.stdout.write(self.style.SUCCESS("\n✅ COACH_JV account created successfully!"))
        self.stdout.write(self.style.SUCCESS("   Login: COACH_JV / Coach2024!"))
