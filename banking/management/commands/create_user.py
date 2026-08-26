"""
Django management command to create a user with bank account.

Usage:
  python manage.py create_user email@example.com --name="John Doe" --balance=50000
"""

from django.core.management.base import BaseCommand
from django.utils import timezone
from decimal import Decimal
from datetime import timedelta
import random
from banking.models import CustomUser, BankAccount


class Command(BaseCommand):
    help = "Create a new user with bank account"

    def add_arguments(self, parser):
        parser.add_argument("email", type=str, help="User email address")
        parser.add_argument("--name", type=str, default="", help="Full name (First Last)")
        parser.add_argument("--password", type=str, default="password123", help="Password")
        parser.add_argument("--balance", type=float, default=10000, help="Initial account balance")
        parser.add_argument("--phone", type=str, default="", help="Phone number")
        parser.add_argument("--verified", action="store_true", help="Mark user as verified")

    def handle(self, *args, **options):
        email = options["email"]
        name = options["name"]
        password = options["password"]
        balance = Decimal(str(options["balance"]))
        phone = options["phone"]
        verified = options["verified"]

        # Check if user exists
        if CustomUser.objects.filter(email=email).exists():
            self.stderr.write(self.style.ERROR(f"User {email} already exists"))
            return

        # Parse name
        name_parts = name.split() if name else [email.split("@")[0].title()]
        first_name = name_parts[0] if name_parts else "User"
        last_name = name_parts[-1] if len(name_parts) > 1 else ""

        # Generate account number
        account_num = f"****{random.randint(1000, 9999)}"

        # Create user
        user = CustomUser.objects.create_user(
            username=email,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            role="user",
            account_number=account_num,
            phone=phone or f"1-555-{random.randint(100, 999)}-{random.randint(1000, 9999)}",
            credit_score=random.randint(680, 780),
            is_verified=verified,
        )

        self.stdout.write(self.style.SUCCESS(f"✓ Created user: {email}"))
        self.stdout.write(f"  Name: {user.display_name}")
        self.stdout.write(f"  Password: {password}")

        # Create bank accounts
        BankAccount.objects.create(
            user=user,
            name="Main Checking",
            account_number=f"1234-5678-{random.randint(1000, 9999)}-{random.randint(1000, 9999)}",
            account_type="checking",
            balance=balance,
            available=balance,
            interest_rate=Decimal("0.01"),
            opened_date=timezone.now().date() - timedelta(days=random.randint(30, 365)),
        )
        self.stdout.write(f"  ✓ Created checking account: ${balance:, .2f}")

        BankAccount.objects.create(
            user=user,
            name="Savings Account",
            account_number=f"1234-5678-{random.randint(1000, 9999)}-{random.randint(1000, 9999)}",
            account_type="savings",
            balance=balance * Decimal("0.5"),
            available=balance * Decimal("0.5"),
            interest_rate=Decimal("2.50"),
            opened_date=timezone.now().date() - timedelta(days=random.randint(30, 365)),
        )
        self.stdout.write(f'  ✓ Created savings account: ${balance * Decimal("0.5"):, .2f}')

        self.stdout.write(self.style.SUCCESS("\nUser ready! They can login with:"))
        self.stdout.write(f"  Email: {email}")
        self.stdout.write(f"  Password: {password}")

        if verified:
            self.stdout.write(self.style.SUCCESS("  Status: VERIFIED (can send funds)"))
        else:
            self.stdout.write(self.style.WARNING("  Status: Unverified (use admin panel to verify)"))
