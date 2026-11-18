"""Restricted MCP tools for the Offshore FinTech virtual-account admin workflow.

The MCP endpoint is disabled unless ADMIN_MCP_API_KEY is configured.
Never expose passwords, password hashes, OTPs, card PANs, or database credentials.
"""
import hmac
import logging
import os
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import BankAccount, Loan, Notification, Transaction

logger = logging.getLogger("banking.admin_mcp")
User = get_user_model()


def _audit_notice(user, title, message):
    Notification.objects.create(
        user=user, title=title, message=message, notification_type="security"
    )
    logger.warning("ADMIN_MCP_AUDIT %s", message)


def search_customers(query: str, limit: int = 10) -> dict:
    """Search customers by name, email, username, phone, or account number. Returns limited identifying details only."""
    query = (query or "").strip()
    if len(query) < 3:
        return {"error": "Enter at least 3 characters."}
    limit = max(1, min(int(limit), 25))
    users = User.objects.filter(
        Q(first_name__icontains=query) | Q(last_name__icontains=query) |
        Q(username__icontains=query) | Q(email__icontains=query) |
        Q(phone__icontains=query) | Q(account_number__icontains=query) |
        Q(bank_accounts__account_number__icontains=query)
    ).distinct().order_by("id")[:limit]
    return {"customers": [
        {"id": u.id, "name": u.get_full_name() or u.username, "email": u.email,
         "phone": u.phone, "account_number": u.account_number,
         "kyc_status": u.kyc_status, "is_blocked": u.is_blocked}
        for u in users
    ]}


def get_customer_details(customer_id: int) -> dict:
    """View one customer's profile, account balances, recent transaction summaries, and loan statuses. Sensitive credentials and full card numbers are never returned."""
    try:
        user = User.objects.get(pk=int(customer_id))
    except (User.DoesNotExist, ValueError, TypeError):
        return {"error": "Customer not found."}
    accounts = BankAccount.objects.filter(user=user).order_by("id")
    account_data = []
    for account in accounts:
        txns = Transaction.objects.filter(account=account).order_by("-date")[:10]
        account_data.append({
            "account_id": account.id, "name": account.name,
            "account_number": account.masked_number, "currency": account.currency,
            "balance": str(account.balance), "available": str(account.available),
            "status": account.status,
            "recent_transactions": [
                {"date": t.date.isoformat(), "description": t.name,
                 "amount": str(t.amount), "category": t.category}
                for t in txns
            ],
        })
    loans = Loan.objects.filter(user=user).order_by("-created_at")[:10]
    return {
        "customer": {"id": user.id, "name": user.get_full_name() or user.username,
            "username": user.username, "email": user.email, "phone": user.phone,
            "address": user.address, "account_number": user.account_number,
            "role": user.role, "is_blocked": user.is_blocked,
            "is_verified": user.is_verified, "email_verified": user.email_verified,
            "kyc_status": user.kyc_status, "date_joined": user.date_joined.isoformat()},
        "accounts": account_data,
        "loans": [{"id": x.id, "type": x.loan_type, "amount": str(x.amount),
            "outstanding_balance": str(x.outstanding_balance), "status": x.status}
            for x in loans],
    }


def update_customer_profile(customer_id: int, reason: str, confirmation: str,
                            first_name: str = "", last_name: str = "",
                            email: str = "", phone: str = "") -> dict:
    """Update only a customer's first name, last name, email, or phone. Ask the user to confirm the exact proposed changes before calling; confirmation must be 'CONFIRM PROFILE UPDATE'. Every change creates an in-app audit notification."""
    if confirmation != "CONFIRM PROFILE UPDATE":
        return {"error": "Confirmation required. Show the proposed changes and ask for explicit approval first."}
    if len((reason or "").strip()) < 10:
        return {"error": "Provide an audit reason of at least 10 characters."}
    try:
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=int(customer_id))
            changes = {}
            for field, value in (("first_name", first_name), ("last_name", last_name),
                                 ("email", email), ("phone", phone)):
                if value != "":
                    value = value.strip()
                    if field == "email":
                        if not value or User.objects.filter(email__iexact=value).exclude(pk=user.pk).exists():
                            return {"error": "Email is empty or already used by another account."}
                    changes[field] = value
            if not changes:
                return {"error": "No profile fields supplied."}
            before = {k: getattr(user, k) for k in changes}
            for key, value in changes.items():
                setattr(user, key, value)
            user.save(update_fields=list(changes.keys()))
            _audit_notice(user, "Profile updated by administrator",
                f"Profile fields changed: {', '.join(changes)}. Reason: {reason.strip()}.")
        return {"success": True, "customer_id": user.id,
                "changed_fields": list(changes), "previous_values": before,
                "new_values": changes}
    except (User.DoesNotExist, ValueError, TypeError):
        return {"error": "Customer not found."}


def update_customer_controls(customer_id: int, reason: str, confirmation: str,
                             is_blocked: bool = None, is_verified: bool = None,
                             kyc_status: str = "") -> dict:
    """Change a customer's blocked, verified, or KYC status. Allowed KYC values: not_started, pending, under_review, verified, rejected. Ask for explicit approval before calling; confirmation must be 'CONFIRM CUSTOMER STATUS'. Each change is recorded in a customer notification and service audit log."""
    if confirmation != "CONFIRM CUSTOMER STATUS":
        return {"error": "Confirmation required. Present the proposed status changes and ask for explicit approval first."}
    if len((reason or "").strip()) < 10:
        return {"error": "Provide an audit reason of at least 10 characters."}
    if kyc_status and kyc_status not in {"not_started", "pending", "under_review", "verified", "rejected"}:
        return {"error": "Invalid KYC status."}
    try:
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=int(customer_id))
            changes = {}
            if is_blocked is not None: changes["is_blocked"] = bool(is_blocked)
            if is_verified is not None: changes["is_verified"] = bool(is_verified)
            if kyc_status: changes["kyc_status"] = kyc_status
            if not changes: return {"error": "No status changes supplied."}
            before = {k: getattr(user, k) for k in changes}
            for key, value in changes.items(): setattr(user, key, value)
            if kyc_status == "verified": user.kyc_verified_at = timezone.now()
            fields = list(changes)
            if kyc_status == "verified": fields.append("kyc_verified_at")
            user.save(update_fields=fields)
            _audit_notice(user, "Account status updated",
                f"Administrator changed {', '.join(changes)}. Reason: {reason.strip()}.")
        return {"success": True, "customer_id": user.id,
                "previous_values": before, "new_values": changes}
    except (User.DoesNotExist, ValueError, TypeError):
        return {"error": "Customer not found."}


def credit_virtual_account(account_id: int, amount: str, source_label: str,
                           reason: str, request_id: str, confirmation: str) -> dict:
    """Credit an existing virtual account. Maximum one credit of USD 10,000 per call. Ask the user to confirm the account, amount, source label, and reason before calling; confirmation must be 'CONFIRM VIRTUAL CREDIT'. Requires a unique request_id to prevent duplicate credits. Creates a ledger Transaction and customer Notification atomically. This is virtual balance only, not a real-money deposit."""
    if confirmation != "CONFIRM VIRTUAL CREDIT":
        return {"error": "Confirmation required. Show account, amount, sender label, and reason and ask for explicit approval first."}
    if len((reason or "").strip()) < 10 or not (source_label or "").strip():
        return {"error": "A source label and reason of at least 10 characters are required."}
    request_id = (request_id or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{12,64}", request_id):
        return {"error": "request_id must be 12-64 letters, numbers, underscores, or hyphens."}
    try:
        value = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError, TypeError):
        return {"error": "Invalid amount."}
    if value <= 0 or value > Decimal("10000.00"):
        return {"error": "Amount must be greater than zero and no more than 10,000.00."}
    try:
        with transaction.atomic():
            account = BankAccount.objects.select_for_update().select_related("user").get(pk=int(account_id))
            marker = f"[mcp:{request_id}]"
            if Transaction.objects.filter(account=account, description__contains=marker).exists():
                return {"error": "This request_id has already been processed; no additional credit was made."}
            if account.currency != "USD":
                return {"error": "This admin credit tool currently supports USD accounts only."}
            if account.status != "active":
                return {"error": "Only active accounts can receive a virtual credit."}
            account.balance += value
            account.available += value
            account.save(update_fields=["balance", "available"])
            Transaction.objects.create(
                account=account, name=source_label.strip()[:200], amount=value,
                counterparty_name="Offshore Bank Admin",
                counterparty_account_name=source_label.strip()[:100],
                category="admin", date=timezone.now(),
                description=f"Administrator virtual balance credit. Reason: {reason.strip()}. {marker}",
            )
            _audit_notice(account.user, "Virtual funds credited",
                f"{account.currency} {value:,.2f} was credited to account ending {account.account_number[-4:]} from {source_label.strip()}. Reason: {reason.strip()}.")
        return {"success": True, "account_id": account.id, "customer_id": account.user_id,
                "currency": account.currency, "credited_amount": str(value),
                "new_balance": str(account.balance), "request_id": request_id,
                "note": "Virtual balance only; no real-money funds moved."}
    except (BankAccount.DoesNotExist, ValueError, TypeError):
        return {"error": "Account not found."}
