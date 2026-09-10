"""
Django management command to add historical transactions for a user.
Makes an account look like it has been active for years.

Usage:
  python manage.py add_history user@example.com --years=5
  python manage.py add_history user@example.com --years=5 --company="Elite Wealth Capital"
  python manage.py add_history --list  # List all users
"""

import random
from decimal import Decimal
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db import models
from banking.models import CustomUser, Transaction, LoginActivity, Notification, Beneficiary, SavingsGoal


class Command(BaseCommand):
    help = "Add historical transactions to make an account look old and active"

    # Transaction templates
    INCOME_SOURCES = [
        ("Salary Deposit", "income", (2500, 8000)),
        ("Direct Deposit - Payroll", "income", (2000, 6000)),
        ("Wire Transfer Received", "income", (500, 15000)),
        ("ACH Credit", "income", (100, 5000)),
        ("Dividend Payment", "income", (50, 500)),
        ("Interest Credit", "income", (5, 100)),
        ("Refund - {company}", "income", (20, 500)),
        ("Cashback Reward", "income", (5, 50)),
    ]

    SHOPPING_EXPENSES = [
        ("Amazon.com", "shopping", (15, 300)),
        ("Walmart", "shopping", (30, 200)),
        ("Target", "shopping", (25, 150)),
        ("Best Buy", "shopping", (50, 800)),
        ("Apple Store", "shopping", (100, 1500)),
        ("IKEA", "shopping", (50, 500)),
        ("Home Depot", "shopping", (30, 400)),
        ("Costco", "shopping", (80, 300)),
    ]

    FOOD_EXPENSES = [
        ("Starbucks", "food", (5, 25)),
        ("McDonald's", "food", (8, 30)),
        ("Uber Eats", "food", (15, 60)),
        ("DoorDash", "food", (20, 70)),
        ("Whole Foods", "food", (40, 200)),
        ("Trader Joe's", "food", (30, 150)),
        ("Chipotle", "food", (12, 35)),
        ("Local Restaurant", "food", (25, 100)),
    ]

    TRANSPORT_EXPENSES = [
        ("Uber", "transport", (10, 50)),
        ("Lyft", "transport", (8, 45)),
        ("Shell Gas Station", "transport", (30, 80)),
        ("Chevron", "transport", (35, 90)),
        ("Parking Fee", "transport", (5, 25)),
        ("Metro Transit", "transport", (2, 10)),
        ("Car Wash", "transport", (15, 40)),
    ]

    BILLS_EXPENSES = [
        ("Electric Company", "bills", (80, 250)),
        ("Water Utility", "bills", (30, 80)),
        ("Internet - Comcast", "bills", (60, 120)),
        ("Phone - AT&T", "bills", (50, 150)),
        ("Netflix", "bills", (15, 25)),
        ("Spotify", "bills", (10, 15)),
        ("Insurance Premium", "bills", (100, 400)),
        ("Rent Payment", "bills", (1000, 3000)),
    ]

    ENTERTAINMENT_EXPENSES = [
        ("AMC Theaters", "entertainment", (15, 50)),
        ("Steam Games", "entertainment", (10, 60)),
        ("PlayStation Store", "entertainment", (20, 70)),
        ("Concert Tickets", "entertainment", (50, 300)),
        ("Gym Membership", "entertainment", (30, 80)),
        ("Disney+", "entertainment", (8, 15)),
    ]

    HEALTH_EXPENSES = [
        ("CVS Pharmacy", "health", (10, 100)),
        ("Walgreens", "health", (15, 80)),
        ("Doctor Visit Copay", "health", (25, 50)),
        ("Dental Office", "health", (100, 500)),
        ("Vision Center", "health", (50, 300)),
    ]

    TRANSFER_TEMPLATES = [
        ("Transfer to {name}", "transfer", (100, 2000)),
        ("Payment to {name}", "transfer", (50, 1000)),
        ("Wire to {name}", "transfer", (200, 5000)),
        ("Sent to {name}", "transfer", (25, 500)),
    ]

    RECIPIENT_NAMES = [
        "John Smith",
        "Maria Garcia",
        "James Johnson",
        "Sarah Williams",
        "Michael Brown",
        "Jennifer Davis",
        "Robert Miller",
        "Linda Wilson",
        "David Anderson",
        "Elizabeth Taylor",
        "William Thomas",
        "Patricia Moore",
    ]

    def add_arguments(self, parser):
        parser.add_argument("email", nargs="?", type=str, help="User email address")
        parser.add_argument("--years", type=int, default=5, help="How many years of history to add")
        parser.add_argument(
            "--company",
            type=str,
            default="Elite Wealth Capital",
            help="Featured company name for frequent transactions",
        )
        parser.add_argument(
            "--density",
            type=str,
            default="normal",
            choices=["light", "normal", "heavy"],
            help="Transaction density: light (2-4/week), normal (5-10/week), heavy (10-20/week)",
        )
        parser.add_argument(
            "--company-only",
            action="store_true",
            help="Generate only outgoing transactions to the featured company",
        )
        parser.add_argument("--list", action="store_true", help="List all available users")
        parser.add_argument("--search", type=str, help="Search users by name or email")

    def handle(self, *args, **options):
        # List all users
        if options["list"]:
            self.stdout.write(self.style.SUCCESS("\n=== All Users ===\n"))
            users = CustomUser.objects.filter(role="user").order_by("email")
            if not users.exists():
                self.stdout.write("No users found.")
                return
            for u in users:
                acct_count = u.bank_accounts.count()
                self.stdout.write(f"  {u.email} - {u.display_name} ({acct_count} accounts)")
            self.stdout.write(f"\nTotal: {users.count()} users")
            return

        # Search users
        if options["search"]:
            search = options["search"].lower()
            self.stdout.write(self.style.SUCCESS(f'\n=== Searching for "{search}" ===\n'))
            users = CustomUser.objects.filter(role="user").filter(
                models.Q(email__icontains=search)
                | models.Q(first_name__icontains=search)
                | models.Q(last_name__icontains=search)
            )
            if not users.exists():
                self.stdout.write(f'No users found matching "{search}"')
                return
            for u in users:
                self.stdout.write(f"  {u.email} - {u.display_name}")
            return

        email = options["email"]
        if not email:
            self.stderr.write(self.style.ERROR("Please provide a user email or use --list to see all users"))
            return

        years = options["years"]
        company = options["company"]
        density = options["density"]
        company_only = options["company_only"]

        # Try to find user with flexible matching
        user = CustomUser.objects.filter(email=email).first()

        # If not found, try partial match
        if not user:
            user = CustomUser.objects.filter(email__icontains=email.split("@")[0]).first()

        if not user:
            self.stderr.write(self.style.ERROR(f"User with email {email} not found"))
            self.stdout.write(self.style.WARNING("\nAvailable users:"))
            for u in CustomUser.objects.filter(role="user")[:20]:
                self.stdout.write(f"  - {u.email}")
            self.stdout.write("\nUse --list to see all users or --search to search")
            return

        accounts = user.bank_accounts.all()
        if not accounts.exists():
            self.stderr.write(self.style.ERROR(f"User {email} has no bank accounts"))
            return

        self.stdout.write(f"Found user: {user.display_name} ({user.email})")
        self.stdout.write(f"Bank accounts: {accounts.count()}")
        self.stdout.write(f"Adding {years} years of transaction history...")
        self.stdout.write(f"Featured company: {company}")

        # Density settings
        if density == "light":
            weekly_range = (2, 4)
        elif density == "heavy":
            weekly_range = (10, 20)
        else:
            weekly_range = (5, 10)

        # Calculate date range
        end_date = timezone.now()
        start_date = end_date - timedelta(days=years * 365)

        # Update user join date to match history
        if user.date_joined > start_date:
            user.date_joined = start_date - timedelta(days=random.randint(1, 30))
            user.save()
            self.stdout.write(f"Updated user join date to {user.date_joined.date()}")

        total_created = 0
        current_date = start_date

        while current_date < end_date:
            # Process one week at a time
            week_end = current_date + timedelta(days=7)
            num_transactions = random.randint(*weekly_range)

            for _ in range(num_transactions):
                # Random day within the week
                tx_date = current_date + timedelta(
                    days=random.randint(0, 6), hours=random.randint(6, 22), minutes=random.randint(0, 59)
                )

                if tx_date > end_date:
                    break

                # Pick random account
                account = random.choice(list(accounts))

                # Determine transaction type (weighted)
                if company_only:
                    tx_type = "company_out"
                else:
                    tx_type = random.choices(
                        ["income", "expense", "company_in", "company_out", "transfer"],
                        # Keep the featured-company withdrawals prominent in test histories.
                        weights=[5, 15, 20, 55, 5],
                        k=1,
                    )[0]

                counterparty_name = ""
                counterparty_account_name = ""

                if tx_type == "income":
                    template = random.choice(self.INCOME_SOURCES)
                    name = template[0].format(company=company)
                    category = template[1]
                    amount = Decimal(str(random.randint(*template[2])))
                    counterparty_name = company if "company" in name.lower() else "External sender"
                    counterparty_account_name = "External account"

                elif tx_type == "company_in":
                    # Money received from featured company
                    name = random.choice(
                        [
                            f"{company} - Investment Return",
                            f"{company} - Dividend Payment",
                            f"{company} - Bonus Payout",
                            f"{company} - Commission",
                            f"{company} - Profit Share",
                            f"Wire from {company}",
                            f"ACH from {company}",
                        ]
                    )
                    category = "income"
                    amount = Decimal(str(random.randint(500, 25000)))
                    counterparty_name = company
                    counterparty_account_name = "External account"

                elif tx_type == "company_out":
                    # Money withdrawn/sent to the featured company
                    name = random.choice(
                        [
                            f"Investment - {company}",
                            f"Transfer to {company}",
                            f"Payment to {company}",
                            f"{company} - Subscription",
                            f"{company} - Service Fee",
                            f"Wire to {company}",
                        ]
                    )
                    category = "transfer"
                    amount = -Decimal(str(random.randint(100, 10000)))
                    counterparty_name = company
                    counterparty_account_name = "External account"

                elif tx_type == "transfer":
                    template = random.choice(self.TRANSFER_TEMPLATES)
                    recipient = random.choice(self.RECIPIENT_NAMES)
                    name = template[0].format(name=recipient)
                    category = template[1]
                    amount = -Decimal(str(random.randint(*template[2])))
                    counterparty_name = recipient
                    counterparty_account_name = "External account"

                else:  # expense
                    expense_type = random.choices(
                        [
                            self.SHOPPING_EXPENSES,
                            self.FOOD_EXPENSES,
                            self.TRANSPORT_EXPENSES,
                            self.BILLS_EXPENSES,
                            self.ENTERTAINMENT_EXPENSES,
                            self.HEALTH_EXPENSES,
                        ],
                        weights=[20, 25, 15, 20, 10, 10],
                        k=1,
                    )[0]
                    template = random.choice(expense_type)
                    name = template[0]
                    category = template[1]
                    amount = -Decimal(str(random.randint(*template[2])))

                # Create transaction
                Transaction.objects.create(
                    account=account,
                    name=name,
                    amount=amount,
                    counterparty_name=counterparty_name,
                    counterparty_account_name=counterparty_account_name,
                    category=category,
                    date=tx_date,
                    description="Historical transaction",
                )
                total_created += 1

            current_date = week_end

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully created {total_created} transactions from {start_date.date()} to {end_date.date()}"
            )
        )

        # Add some very recent transactions (last 7 days) to ensure up-to-date activity
        recent_count = 0
        for days_ago in range(7):
            tx_date = end_date - timedelta(days=days_ago, hours=random.randint(8, 20))
            account = random.choice(list(accounts))

            # Mix of transaction types
            recent_txs = [
                (f"{company} - Dividend Payment", "income", random.randint(500, 3000)),
                ("Starbucks", "food", -random.randint(5, 15)),
                ("Amazon.com", "shopping", -random.randint(20, 100)),
                ("Direct Deposit - Payroll", "income", random.randint(2000, 5000)),
            ]
            tx = random.choice(recent_txs)
            counterparty_name = company if tx[0].startswith(f"{company} -") else (
                "Payroll provider" if tx[0] == "Direct Deposit - Payroll" else ""
            )
            Transaction.objects.create(
                account=account,
                name=tx[0],
                amount=Decimal(str(tx[2])),
                counterparty_name=counterparty_name,
                counterparty_account_name="External account" if counterparty_name else "",
                category=tx[1],
                date=tx_date,
                description="Recent transaction",
            )
            recent_count += 1

        self.stdout.write(f"  Added {recent_count} recent transactions (last 7 days)")

        # Show summary
        for account in accounts:
            tx_count = account.transactions.count()
            self.stdout.write(f"  {account.name}: {tx_count} total transactions")

        # Add login history
        self._add_login_history(user, start_date, end_date)

        # Add notifications
        self._add_notifications(user, start_date, end_date, company)

        # Add beneficiaries
        self._add_beneficiaries(user, company)

        # Add savings goals (completed)
        self._add_savings_goals(user, start_date)

    def _add_login_history(self, user, start_date, end_date):
        """Add historical login activity."""
        DEVICES = ["Desktop", "Mobile", "Tablet"]
        BROWSERS = ["Chrome", "Safari", "Firefox", "Edge", "Samsung Browser"]
        LOCATIONS = [
            "New York, US",
            "Los Angeles, US",
            "Chicago, US",
            "Houston, US",
            "Bangkok, Thailand",
            "Singapore",
            "London, UK",
            "Tokyo, Japan",
            "Hong Kong",
            "Sydney, Australia",
        ]

        current = start_date
        login_count = 0

        while current < end_date:
            # 2-5 logins per week
            for _ in range(random.randint(2, 5)):
                login_time = current + timedelta(
                    days=random.randint(0, 6), hours=random.randint(6, 23), minutes=random.randint(0, 59)
                )
                if login_time > end_date:
                    break

                device = random.choice(DEVICES)
                a = random.randint(1, 255)
                b = random.randint(1, 255)
                c = random.randint(1, 255)
                d = random.randint(1, 255)
                ip = f"{a}.{b}.{c}.{d}"
                LoginActivity.objects.create(
                    user=user,
                    device=device,
                    browser=random.choice(BROWSERS),
                    location=random.choice(LOCATIONS),
                    ip_address=ip,
                    status="success",
                    created_at=login_time,
                )
                login_count += 1

                # Occasional failed login attempt (5% chance)
                if random.random() < 0.05:
                    a = random.randint(1, 255)
                    b = random.randint(1, 255)
                    c = random.randint(1, 255)
                    d = random.randint(1, 255)
                    ip = f"{a}.{b}.{c}.{d}"
                    LoginActivity.objects.create(
                        user=user,
                        device=device,
                        browser=random.choice(BROWSERS),
                        location=random.choice(LOCATIONS),
                        ip_address=ip,
                        status="failed",
                        created_at=login_time - timedelta(minutes=random.randint(1, 10)),
                    )
                    login_count += 1

            current += timedelta(days=7)

        self.stdout.write(f"  Created {login_count} login history entries")

    def _add_notifications(self, user, start_date, end_date, company):
        """Add historical notifications."""
        NOTIFICATION_TEMPLATES = [
            ("Payment Received", "You received a payment of ${amount} from {source}.", "transaction"),
            ("Transfer Successful", "Your transfer of ${amount} to {recipient} was completed.", "transaction"),
            ("Bill Payment", "Your bill payment of ${amount} was processed successfully.", "transaction"),
            ("Direct Deposit", "Direct deposit of ${amount} has been credited to your account.", "transaction"),
            ("Security Alert", "A new login was detected from {location}.", "security"),
            ("Account Update", "Your profile information was updated successfully.", "account"),
            ("Monthly Statement", "Your monthly statement for {month} is now available.", "account"),
            ("Investment Update", "{company} dividend of ${amount} has been credited.", "transaction"),
            ("Wire Transfer", "Wire transfer from {company} received: ${amount}.", "transaction"),
            ("Low Balance Alert", "Your account balance has fallen below $500.", "account"),
            ("New Feature", "Check out our new mobile banking features!", "promo"),
            ("Security Tip", "Keep your account secure: Enable two-factor authentication.", "security"),
        ]

        current = start_date
        notif_count = 0

        while current < end_date:
            # 2-8 notifications per month
            for _ in range(random.randint(2, 8)):
                notif_time = current + timedelta(
                    days=random.randint(0, 29), hours=random.randint(8, 20), minutes=random.randint(0, 59)
                )
                if notif_time > end_date:
                    break

                template = random.choice(NOTIFICATION_TEMPLATES)
                title = template[0]
                message = template[1].format(
                    amount=random.randint(50, 5000),
                    source=random.choice(self.RECIPIENT_NAMES + [company]),
                    recipient=random.choice(self.RECIPIENT_NAMES),
                    location=random.choice(["New York", "Los Angeles", "Chicago", "Bangkok"]),
                    month=notif_time.strftime("%B %Y"),
                    company=company,
                )

                Notification.objects.create(
                    user=user,
                    title=title,
                    message=message,
                    notification_type=template[2],
                    is_read=True,  # Historical notifications are read
                    created_at=notif_time,
                )
                notif_count += 1

            current += timedelta(days=30)

        # Add a few recent unread notifications
        recent_templates = [
            ("New Transaction", f"{company} payment received: $2, 500", "transaction"),
            ("Statement Ready", "Your March 2026 statement is available", "account"),
            ("Security Notice", "Login from new device detected", "security"),
        ]
        for t in recent_templates[: random.randint(1, 3)]:
            Notification.objects.create(
                user=user,
                title=t[0],
                message=t[1],
                notification_type=t[2],
                is_read=False,
                created_at=timezone.now() - timedelta(hours=random.randint(1, 48)),
            )
            notif_count += 1

        self.stdout.write(f"  Created {notif_count} notifications")

    def _add_beneficiaries(self, user, company):
        """Add saved beneficiaries."""
        existing = user.beneficiaries.count()
        if existing >= 5:
            self.stdout.write(f"  Beneficiaries already exist ({existing})")
            return

        beneficiaries_data = [
            (company, f"****{random.randint(1000, 9999)}", "Wire Transfer"),
            ("John Smith", f"****{random.randint(1000, 9999)}", "Personal"),
            ("Maria Garcia", f"****{random.randint(1000, 9999)}", "Personal"),
            ("ABC Electric Company", f"****{random.randint(1000, 9999)}", "Bills"),
            ("Landlord - Property Management", f"****{random.randint(1000, 9999)}", "Rent"),
        ]

        for full_name, acct, nickname in beneficiaries_data:
            Beneficiary.objects.get_or_create(
                user=user,
                full_name=full_name,
                defaults={
                    "account_number": acct,
                    "bank_name": random.choice(["Chase Bank", "Bank of America", "Wells Fargo", "Citibank"]),
                    "nickname": nickname,
                },
            )

        self.stdout.write(f"  Added {len(beneficiaries_data)} beneficiaries")

    def _add_savings_goals(self, user, start_date):
        """Add completed and in-progress savings goals."""
        existing = user.savings_goals.count()
        if existing >= 3:
            self.stdout.write(f"  Savings goals already exist ({existing})")
            return

        # (name, category, target, current, completed)
        goals_data = [
            ("Emergency Fund", "emergency", 10000, 10000, True),  # Completed
            ("Vacation Fund", "vacation", 5000, 5000, True),  # Completed
            ("New Car", "car", 25000, 18500, False),  # In progress
            ("Home Down Payment", "home", 50000, 32000, False),  # In progress
        ]

        for name, category, target, current, completed in goals_data[: random.randint(2, 4)]:
            SavingsGoal.objects.get_or_create(
                user=user,
                name=name,
                defaults={
                    "category": category,
                    "target_amount": Decimal(str(target)),
                    "current_amount": Decimal(str(current)),
                    "is_achieved": completed,
                    "deadline": start_date.date() + timedelta(days=random.randint(365, 730)) if not completed else None,
                },
            )

        self.stdout.write("  Added savings goals")
