import secrets

from .models import BankAccount, CustomUser


def generate_unique_account_number():
    """Generate an unused numeric account number for newly created records."""
    existing = set(CustomUser.objects.values_list("account_number", flat=True))
    existing.update(BankAccount.objects.values_list("account_number", flat=True))
    for _ in range(1000):
        candidate = str(secrets.randbelow(90_000_000_000) + 10_000_000_000)
        if candidate not in existing:
            return candidate
    raise RuntimeError("Unable to generate a unique 11-digit account number")
