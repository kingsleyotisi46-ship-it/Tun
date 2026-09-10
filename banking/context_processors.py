from decimal import Decimal

from django.db.models import Sum


def dashboard_balance(request):
    if not request.user.is_authenticated:
        return {}

    total_balance = (
        request.user.bank_accounts.filter(status="active").aggregate(total=Sum("balance"))["total"]
        or Decimal("0")
    )
    currency_symbols = {
        "USD": "$",
        "EUR": "€",
        "GBP": "£",
        "NGN": "₦",
    }
    currency_code = request.user.preferred_currency or "USD"
    return {
        "header_balance": total_balance,
        "header_balance_display": f"{total_balance:,.2f}",
        "header_balance_currency": currency_symbols.get(currency_code, currency_code),
    }
