from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.db import transaction
from .forms import AdminEmailAuthenticationForm

# Use email address instead of username on the built-in Django Admin login.
admin.site.login_form = AdminEmailAuthenticationForm
from .models import (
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
    ChequeBookRequest,
    FakeAccount,
    CryptoWallet,
    CryptoTransaction,
    DepositRequest,
    SupportTicket,
)


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = [
        "username",
        "email",
        "first_name",
        "last_name",
        "role",
        "credit_score",
        "available_balance",
        "is_staff",
    ]
    list_filter = ["role", "is_staff", "is_active"]
    fieldsets = UserAdmin.fieldsets + (
        ("Account Info", {"fields": ("account_number", "role", "phone", "address", "date_of_birth", "credit_score")}),
    )

    @admin.display(description="Available balance")
    def available_balance(self, user):
        accounts = user.bank_accounts.all()
        if not accounts:
            return "—"

        return ", ".join(
            f"{account.currency_symbol}{account.available:,.2f}"
            for account in accounts
        )


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = ["name", "user", "account_type", "balance", "status"]
    list_filter = ["account_type", "status"]


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ["name", "account", "amount", "category", "date"]
    list_filter = ["category"]


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = ["name", "user", "card_type", "credit_limit", "status"]


@admin.register(Bill)
class BillAdmin(admin.ModelAdmin):
    list_display = ["name", "user", "amount", "due_date", "is_paid", "auto_pay"]


@admin.register(Transfer)
class TransferAdmin(admin.ModelAdmin):
    list_display = ["from_account", "to_name", "amount", "status", "date"]


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ["user", "loan_type", "amount", "outstanding_balance", "status"]
    list_filter = ["loan_type", "status"]
    search_fields = ["user__username", "user__email", "purpose"]

    @transaction.atomic
    def save_model(self, request, obj, form, change):
        previous_status = None
        if change:
            previous_status = Loan.objects.select_for_update().get(pk=obj.pk).status

        if obj.status == "approved" and previous_status == "pending":
            if not obj.disbursement_account_id:
                self.message_user(
                    request,
                    "A disbursement account is required before approving this loan.",
                    level="error",
                )
                return

            account = BankAccount.objects.select_for_update().get(pk=obj.disbursement_account_id)
            account.balance += obj.amount
            account.available += obj.amount
            account.save(update_fields=["balance", "available"])
            Transaction.objects.create(
                account=account,
                name=f"{obj.get_loan_type_display()} Disbursement",
                amount=obj.amount,
                category="income",
            )
            obj.status = "active"

        super().save_model(request, obj, form, change)


@admin.register(Beneficiary)
class BeneficiaryAdmin(admin.ModelAdmin):
    list_display = ["user", "nickname", "full_name", "bank_name", "is_favorite"]


@admin.register(SavingsGoal)
class SavingsGoalAdmin(admin.ModelAdmin):
    list_display = ["user", "name", "category", "current_amount", "target_amount", "is_achieved"]


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["user", "title", "notification_type", "is_read", "created_at"]
    list_filter = ["notification_type", "is_read"]


@admin.register(LoginActivity)
class LoginActivityAdmin(admin.ModelAdmin):
    list_display = ["user", "ip_address", "device", "browser", "status", "created_at"]


@admin.register(ChequeBookRequest)
class ChequeBookRequestAdmin(admin.ModelAdmin):
    list_display = ["user", "account", "leaves", "status", "requested_at"]


@admin.register(FakeAccount)
class FakeAccountAdmin(admin.ModelAdmin):
    list_display = ["account_number", "account_name", "bank_name", "is_active", "created_by", "created_at"]
    list_filter = ["is_active", "bank_name"]
    search_fields = ["account_number", "account_name"]
    readonly_fields = ["created_at"]


@admin.register(CryptoWallet)
class CryptoWalletAdmin(admin.ModelAdmin):
    list_display = ["user", "currency", "balance", "wallet_address", "updated_at"]
    list_filter = ["currency"]
    search_fields = ["user__username", "user__email", "wallet_address"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(CryptoTransaction)
class CryptoTransactionAdmin(admin.ModelAdmin):
    list_display = ["wallet", "transaction_type", "amount", "tx_hash", "created_at"]
    list_filter = ["transaction_type", "wallet__currency"]
    search_fields = ["wallet__user__username", "tx_hash"]
    readonly_fields = ["created_at"]


@admin.register(DepositRequest)
class DepositRequestAdmin(admin.ModelAdmin):
    list_display = ["user", "amount", "currency", "payment_method", "status", "created_at"]
    list_filter = ["status", "payment_method", "currency"]
    search_fields = ["user__username", "user__email", "reference_number"]
    readonly_fields = ["created_at", "updated_at"]


@admin.register(SupportTicket)
class SupportTicketAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "subject", "status", "priority", "created_at"]
    list_filter = ["status", "priority"]
    search_fields = ["user__username", "user__email", "subject", "message"]
    readonly_fields = ["created_at", "updated_at"]
