"""
Django management command to create the Bhuppa Achara user account.
Run: python manage.py create_bhuppa
"""

from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta, date
from decimal import Decimal
import random
import string


class Command(BaseCommand):
    help = "Create Bhuppa Achara account with full 4-year history"

    def reset_sequences(self):
        """Reset PostgreSQL sequences to avoid primary key conflicts."""
        from django.db import connection

        tables = [
            "banking_card",
            "banking_bankaccount",
            "banking_transaction",
            "banking_bill",
            "banking_beneficiary",
            "banking_savingsgoal",
            "banking_notification",
            "banking_loginactivity",
            "banking_cryptowallet",
            "banking_cryptotransaction",
        ]
        with connection.cursor() as cursor:
            for table in tables:
                try:
                    query = (
                        f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                        f"COALESCE((SELECT MAX(id) FROM {table}), 1));"
                    )
                    cursor.execute(query)
                except Exception:
                    pass  # Skip if table doesn't exist or SQLite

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

        # Reset sequences for PostgreSQL
        self.reset_sequences()
        self.stdout.write("  ✓ Database sequences reset")

        # Check if user exists - delete and recreate
        if CustomUser.objects.filter(email="bupphaachara10@gmail.com").exists():
            CustomUser.objects.filter(email="bupphaachara10@gmail.com").delete()
            self.stdout.write("  ✓ Deleted existing user")

        self.stdout.write("Creating Bhuppa Achara account...")

        # Create user - username must be email for login to work
        user = CustomUser.objects.create_user(
            username="bupphaachara10@gmail.com",
            email="bupphaachara10@gmail.com",
            password="mylove1@",
            first_name="Bhuppa",
            last_name="Achara",
            role="user",
            phone="+66 98 765 4321",
            address="88 Sukhumvit Road, Khlong Toei, Bangkok 10110, Thailand",
            date_of_birth=date(1992, 3, 22),
            credit_score=745,
            is_verified=True,
            is_blocked=False,
        )
        user.date_joined = timezone.now() - timedelta(days=4 * 365 + 30)
        user.save()
        self.stdout.write(f"  ✓ User created: {user.username}")

        # Create bank accounts
        checking = BankAccount.objects.create(
            user=user,
            name="Everyday Checking",
            account_number="7729384651",
            account_type="checking",
            balance=Decimal("47600.00"),
            available=Decimal("47600.00"),
            currency="USD",
            status="active",
            opened_date=date(2022, 4, 12),
        )
        savings = BankAccount.objects.create(
            user=user,
            name="Growth Savings",
            account_number="7729384892",
            account_type="savings",
            balance=Decimal("18250.00"),
            available=Decimal("18250.00"),
            interest_rate=Decimal("3.85"),
            currency="USD",
            status="active",
            opened_date=date(2022, 6, 20),
        )
        accounts = [checking, savings]
        self.stdout.write("  ✓ Created 2 bank accounts (Total: $65, 850.00)")

        # Create crypto wallet
        usdt_wallet = CryptoWallet.objects.create(
            user=user,
            currency="USDT",
            balance=Decimal("2850.00"),
            wallet_address="0x3fC91A3afd70395Cd496C647d5a6CC9D4B2b7FAD",
        )
        self.stdout.write("  ✓ Created crypto wallet ($2, 850 USDT)")

        # Create card
        Card.objects.create(
            user=user,
            name="Cashback Plus",
            number="5412750398461023",
            expiry="06/28",
            card_type="mastercard",
            credit_limit=Decimal("15000.00"),
            used=Decimal("2180.50"),
            rewards=18500,
            cashback=Decimal("2.0"),
            status="active",
            color="from-rose-600 to-pink-500",
        )
        self.stdout.write("  ✓ Created 1 credit card")

        # Create beneficiaries
        beneficiaries_data = [
            ("Mom", "Siriwan Achara", "Bangkok Bank", "1029384756", True),
            ("Sister", "Nattaya Achara", "SCB", "3047586210", True),
            ("Elite Wealth", "Elite Wealth Capita LLC", "First National Bank", "8827364510", True),
            ("Landlord", "Tanawat Properties Co", "Bangkok Bank", "5067890432", False),
        ]
        for nick, name, bank, acct, fav in beneficiaries_data:
            Beneficiary.objects.create(
                user=user,
                nickname=nick,
                full_name=name,
                bank_name=bank,
                account_number=acct,
                is_favorite=fav,
                last_transfer_at=timezone.now() - timedelta(days=random.randint(3, 300)),
            )
        self.stdout.write("  ✓ Created 4 beneficiaries")

        # Create savings goals
        SavingsGoal.objects.create(
            user=user,
            name="Emergency Fund",
            category="emergency",
            target_amount=Decimal("25000.00"),
            current_amount=Decimal("18250.00"),
            deadline=date(2026, 12, 31),
            linked_account=savings,
            is_achieved=False,
        )
        SavingsGoal.objects.create(
            user=user,
            name="Travel Fund",
            category="travel",
            target_amount=Decimal("8000.00"),
            current_amount=Decimal("5200.00"),
            deadline=date(2026, 10, 15),
            is_achieved=False,
        )
        self.stdout.write("  ✓ Created 2 savings goals")

        # Create bills
        bills_data = [
            ("Internet Service", Decimal("89.99"), 18, "phone", True, True),
            ("Mobile Plan", Decimal("65.00"), 25, "phone", True, True),
            ("Rent Payment", Decimal("1850.00"), 1, "other", True, False),
            ("Netflix", Decimal("15.99"), 8, "subscriptions", True, True),
            ("Electric Bill", Decimal("125.00"), 20, "utilities", False, False),
        ]
        for name, amt, day, cat, auto, paid in bills_data:
            Bill.objects.create(
                user=user, name=name, amount=amt, due_date=date(2026, 4, day), category=cat, auto_pay=auto, is_paid=paid
            )
        self.stdout.write("  ✓ Created 5 bills")

        # Create notifications
        notifications_data = [
            ("Welcome to Digital Banking", "Your account has been verified successfully.", "system", True, -1460),
            ("Direct Deposit Received", "Your payment has been credited to your account.", "transaction", True, -1200),
            ("Security Update", "Your account security settings have been updated.", "security", True, -800),
            ("Payment Received", "You received $8, 300.00 from Elite Wealth Capita LLC.", "transaction", False, 0),
            ("Transfer Sent", "You sent $3, 500.00 to Elite Wealth Capita LLC.", "transaction", False, 0),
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
        self.stdout.write("  ✓ Created 5 notifications")

        # Create login history
        devices = [
            ("Mobile", "Safari", "Bangkok, Thailand", "success"),
            ("Desktop", "Chrome", "Bangkok, Thailand", "success"),
            ("Mobile", "Chrome", "Bangkok, Thailand", "success"),
        ]
        for i in range(12):
            dev = random.choice(devices)
            LoginActivity.objects.create(
                user=user,
                ip_address=f"203.150.{random.randint(1, 255)}.{random.randint(1, 255)}",
                device=dev[0],
                browser=dev[1],
                location=dev[2],
                status=dev[3],
                created_at=timezone.now() - timedelta(days=random.randint(1, 1460)),
            )
        self.stdout.write("  ✓ Created 12 login activities")

        # Generate 4 years of transaction history
        self.stdout.write("  Generating 4 years of transaction history...")

        INCOME_SOURCES = [
            ("Salary Deposit - Direct", "income", (3200, 4500)),
            ("Freelance Payment", "income", (800, 2500)),
            ("Elite Wealth Capita LLC - Investment Return", "income", (2000, 12000)),
            ("Elite Wealth Capita LLC - Dividend", "income", (500, 3000)),
            ("Refund - Online Purchase", "income", (50, 300)),
        ]
        EXPENSES = [
            ("Amazon.com", "shopping", (30, 350)),
            ("Walmart", "shopping", (45, 200)),
            ("Whole Foods Market", "food", (60, 180)),
            ("Uber Eats", "food", (15, 65)),
            ("Shell Gas Station", "transport", (40, 85)),
            ("Uber", "transport", (12, 45)),
            ("AT&T Wireless", "bills", (65, 85)),
            ("Spectrum Internet", "bills", (80, 100)),
            ("CVS Pharmacy", "health", (15, 120)),
            ("Planet Fitness", "health", (25, 35)),
            ("Netflix", "entertainment", (15, 23)),
            ("Spotify", "entertainment", (10, 15)),
            ("Target", "shopping", (25, 180)),
            ("Starbucks", "food", (6, 25)),
        ]
        TRANSFERS = ["Siriwan Achara", "Nattaya Achara", "Elite Wealth Capita LLC"]

        end_date = timezone.now() - timedelta(hours=2)  # Leave room for today's specific transactions
        start_date = end_date - timedelta(days=4 * 365)
        current_date = start_date
        total_created = 0
        tx_batch = []

        while current_date < end_date:
            week_end = current_date + timedelta(days=7)
            num_tx = random.randint(10, 22)

            for _ in range(num_tx):
                tx_date = current_date + timedelta(
                    days=random.randint(0, 6), hours=random.randint(7, 23), minutes=random.randint(0, 59)
                )
                if tx_date > end_date:
                    break

                account = random.choice(accounts)
                tx_type = random.choices(
                    ["income", "expense", "transfer_out", "transfer_in"], weights=[18, 50, 18, 14], k=1
                )[0]

                if tx_type == "income":
                    tpl = random.choice(INCOME_SOURCES)
                    name, category = tpl[0], tpl[1]
                    amount = Decimal(str(random.randint(*tpl[2])))
                elif tx_type == "transfer_out":
                    recipient = random.choice(TRANSFERS)
                    name = f"Transfer to {recipient}"
                    category, amount = "transfer", -Decimal(str(random.randint(300, 8000)))
                elif tx_type == "transfer_in":
                    sender = random.choice(TRANSFERS)
                    name = f"Transfer from {sender}"
                    category, amount = "transfer", Decimal(str(random.randint(200, 5000)))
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

        # TODAY'S SPECIFIC TRANSACTIONS - Elite Wealth Capita
        now = timezone.now()

        # Received $8, 300 from Elite Wealth Capita (morning)
        Transaction.objects.create(
            account=checking,
            name="Wire Transfer from Elite Wealth Capita LLC",
            amount=Decimal("8300.00"),
            category="income",
            date=now.replace(hour=9, minute=23, second=15),
            description="Investment return - Q2 2026 dividend payout",
        )

        # Sent $3, 500 back to Elite Wealth Capita (afternoon)
        Transaction.objects.create(
            account=checking,
            name="Wire Transfer to Elite Wealth Capita LLC",
            amount=Decimal("-3500.00"),
            category="transfer",
            date=now.replace(hour=14, minute=47, second=32),
            description="Reinvestment - Growth portfolio contribution",
        )

        self.stdout.write("  ✓ Created today's Elite Wealth Capita transactions (+$8, 300 / -$3, 500)")

        # Crypto transactions (simplified)
        crypto_txs = [
            (usdt_wallet, "deposit", Decimal("1500.0"), "Initial USDT deposit", -1200),
            (usdt_wallet, "deposit", Decimal("850.0"), "Trading profit", -600),
            (usdt_wallet, "deposit", Decimal("500.0"), "Staking reward", -180),
        ]
        for wallet, tx_type, amount, note, days_ago in crypto_txs:
            CryptoTransaction.objects.create(
                wallet=wallet,
                transaction_type=tx_type,
                amount=amount,
                tx_hash="tx_" + "".join(random.choices(string.ascii_lowercase + string.digits, k=32)),
                note=note,
                created_at=timezone.now() + timedelta(days=days_ago),
            )
        self.stdout.write("  ✓ Created 3 crypto transactions")

        self.stdout.write(self.style.SUCCESS("\n✅ Bhuppa Achara account created successfully!"))
        self.stdout.write(self.style.SUCCESS("   Login: bupphaachara10@gmail.com / mylove1@"))
        self.stdout.write(self.style.SUCCESS("   Checking Balance: $47, 600.00"))
