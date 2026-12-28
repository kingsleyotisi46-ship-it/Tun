from django.db import models
from django.db.models import Q, UniqueConstraint
from django.contrib.auth.models import AbstractUser
from django.utils import timezone
from decimal import Decimal


class CustomUser(AbstractUser):
    ROLE_CHOICES = [("user", "User"), ("admin", "Admin")]
    KYC_STATUS_CHOICES = [
        ("not_started", "Not Started"),
        ("pending", "Pending Review"),
        ("under_review", "Under Review"),
        ("verified", "Verified"),
        ("rejected", "Rejected"),
    ]
    account_number = models.CharField(max_length=20, blank=True)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default="user")
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    nationality = models.CharField(max_length=100, blank=True)
    country_of_residence = models.CharField(max_length=100, blank=True)
    credit_score = models.IntegerField(default=720)
    is_blocked = models.BooleanField(default=False)
    is_verified = models.BooleanField(default=False)
    email_verified = models.BooleanField(default=False)
    # TOTP secret is encrypted at rest; recovery codes are stored as password hashes.
    totp_secret_encrypted = models.TextField(blank=True, default="")
    totp_enabled = models.BooleanField(default=False)
    totp_last_counter = models.BigIntegerField(default=-1)
    totp_recovery_codes = models.JSONField(default=list, blank=True)
    kyc_status = models.CharField(max_length=20, choices=KYC_STATUS_CHOICES, default="not_started")
    kyc_submitted_at = models.DateTimeField(null=True, blank=True)
    kyc_verified_at = models.DateTimeField(null=True, blank=True)
    profile_picture = models.ImageField(upload_to="profile_pictures/", null=True, blank=True)
    preferred_currency = models.CharField(max_length=3, default="USD")

    class Meta(AbstractUser.Meta):
        constraints = [
            UniqueConstraint(
                fields=["account_number"],
                condition=~Q(account_number=""),
                name="banking_unique_nonempty_customer_account_number",
            ),
        ]

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def initials(self):
        name = self.get_full_name()
        if name:
            parts = name.split()
            return "".join(p[0].upper() for p in parts[:2])
        return self.username[0].upper()

    @property
    def credit_score_percent(self):
        return round(max(0, min(100, (self.credit_score - 300) / (850 - 300) * 100)))

    @property
    def credit_score_label(self):
        s = self.credit_score
        if s >= 800:
            return ("Exceptional", "text-green-600", "bg-green-100")
        elif s >= 740:
            return ("Very Good", "text-blue-600", "bg-blue-100")
        elif s >= 670:
            return ("Good", "text-teal-600", "bg-teal-100")
        elif s >= 580:
            return ("Fair", "text-yellow-600", "bg-yellow-100")
        else:
            return ("Poor", "text-red-600", "bg-red-100")

    @property
    def kyc_complete(self):
        return self.kyc_status == "verified"


class AccountTier(models.Model):
    """Account tiers like Optimum, Platinum, Seafarer"""

    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    min_opening_deposit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    min_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    quarterly_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    fee_waived_if_min_balance = models.BooleanField(default=True)
    supported_currencies = models.CharField(max_length=50, default="USD,GBP,EUR,AUD")
    features = models.JSONField(default=list)  # List of feature strings
    is_active = models.BooleanField(default=True)
    sort_order = models.IntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name

    @property
    def currency_list(self):
        return [c.strip() for c in self.supported_currencies.split(",")]


class BankAccount(models.Model):
    CURRENCY_CHOICES = [
        ("USD", "US Dollar ($)"),
        ("GBP", "British Pound (£)"),
        ("EUR", "Euro (€)"),
        ("AUD", "Australian Dollar (A$)"),
    ]
    TYPE_CHOICES = [
        ("checking", "Current Account"),
        ("savings", "Savings Account"),
        ("fixed_deposit", "Fixed Term Deposit"),
        ("investment", "Investment Account"),
        ("business", "Business Account"),
    ]
    STATUS_CHOICES = [("active", "Active"), ("frozen", "Frozen"), ("closed", "Closed")]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="bank_accounts")
    tier = models.ForeignKey(AccountTier, on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField(max_length=100)
    account_number = models.CharField(max_length=25, unique=True)
    account_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="checking")
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="USD")
    balance = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    available = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    # International banking fields
    iban = models.CharField(max_length=34, blank=True)
    swift_bic = models.CharField(max_length=11, blank=True)
    sort_code = models.CharField(max_length=10, blank=True)
    routing_number = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="active")
    opened_date = models.DateField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.masked_number})"

    @property
    def masked_number(self):
        return f"****{self.account_number[-4:]}"

    @property
    def icon(self):
        icons = {"checking": "💳", "savings": "🏦", "fixed_deposit": "📅", "investment": "📈", "business": "💼"}
        return icons.get(self.account_type, "💰")

    @property
    def currency_symbol(self):
        symbols = {"USD": "$", "GBP": "£", "EUR": "€", "AUD": "A$"}
        return symbols.get(self.currency, "$")

    @property
    def formatted_balance(self):
        return f"{self.currency_symbol}{self.balance:,.2f}"


class KYCDocument(models.Model):
    """KYC document uploads for verification"""

    DOCUMENT_TYPES = [
        ("passport", "Valid Passport"),
        ("national_id", "National ID Card"),
        ("drivers_license", "Driver's License"),
        ("proof_of_address", "Proof of Residential Address"),
        ("selfie", "Live Selfie Verification"),
        ("income_proof", "Proof of Income/Source of Funds"),
        ("signature", "Specimen Signature"),
        ("utility_bill", "Utility Bill"),
        ("bank_statement", "Bank Statement"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending Review"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="kyc_documents")
    document_type = models.CharField(max_length=30, choices=DOCUMENT_TYPES)
    file = models.FileField(upload_to="kyc_documents/%Y/%m/")
    file_name = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    rejection_reason = models.TextField(blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_documents"
    )

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.user.email} - {self.get_document_type_display()}"


class LoginOTP(models.Model):
    """OTP for secure login verification - sent to email"""

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="login_otps")
    otp = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    def __str__(self):
        return f"Login OTP for {self.user.email}"

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        return not self.is_used and not self.is_expired


class Transaction(models.Model):
    CATEGORY_CHOICES = [
        ("income", "Income"),
        ("shopping", "Shopping"),
        ("food", "Food & Dining"),
        ("transport", "Transport"),
        ("entertainment", "Entertainment"),
        ("bills", "Bills & Utilities"),
        ("health", "Health"),
        ("transfer", "Transfer"),
        ("admin", "Admin Adjustment"),
        ("other", "Other"),
    ]
    ICON_MAP = {
        "income": "💵",
        "shopping": "🛒",
        "food": "☕",
        "transport": "🚗",
        "entertainment": "🎬",
        "bills": "📄",
        "health": "🏥",
        "transfer": "💸",
        "admin": "👑",
        "other": "💳",
    }

    account = models.ForeignKey(BankAccount, on_delete=models.CASCADE, related_name="transactions")
    name = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    counterparty_name = models.CharField(max_length=200, blank=True)
    counterparty_account_name = models.CharField(max_length=100, blank=True)
    counterparty_account_number = models.CharField(max_length=30, blank=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    date = models.DateTimeField(default=timezone.now)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        sign = "+" if self.amount > 0 else ""
        return f"{self.name}: {sign}${self.amount}"

    @property
    def icon(self):
        return self.ICON_MAP.get(self.category, "💳")

    @property
    def is_credit(self):
        return self.amount > 0

    @property
    def absolute_amount(self):
        return abs(self.amount)

    @property
    def counterparty_masked_account_number(self):
        if not self.counterparty_account_number:
            return ""
        digits = self.counterparty_account_number.replace("-", "").replace(" ", "")
        return f"****{digits[-4:]}"


class Card(models.Model):
    TYPE_CHOICES = [("visa", "Visa"), ("mastercard", "Mastercard")]
    STATUS_CHOICES = [("active", "Active"), ("frozen", "Frozen"), ("blocked", "Blocked")]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="cards")
    name = models.CharField(max_length=100)
    number = models.CharField(max_length=25)
    expiry = models.CharField(max_length=7)
    card_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="visa")
    credit_limit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    used = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    rewards = models.IntegerField(default=0)
    cashback = models.DecimalField(max_digits=4, decimal_places=2, default=1.0)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="active")
    color = models.CharField(max_length=50, default="from-gray-800 to-gray-600")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} ({self.masked_number})"

    @property
    def masked_number(self):
        digits = self.number.replace(" ", "").replace("-", "")
        return f"{digits[:4]} &bull;&bull;&bull;&bull; &bull;&bull;&bull;&bull; {digits[-4:]}"

    @property
    def display_number(self):
        digits = self.number.replace(" ", "").replace("-", "")
        return f"{digits[:4]} •••• •••• {digits[-4:]}"

    @property
    def available(self):
        return self.credit_limit - self.used

    @property
    def usage_percent(self):
        if self.credit_limit:
            return int((self.used / self.credit_limit) * 100)
        return 0


class Bill(models.Model):
    CATEGORY_CHOICES = [
        ("utilities", "Utilities"),
        ("phone", "Phone & Internet"),
        ("insurance", "Insurance"),
        ("subscriptions", "Subscriptions"),
        ("credit", "Credit Cards"),
        ("loans", "Loans"),
        ("other", "Other"),
    ]
    ICON_MAP = {
        "utilities": "⚡",
        "phone": "📱",
        "insurance": "🛡️",
        "subscriptions": "📺",
        "credit": "💳",
        "loans": "🏦",
        "other": "📄",
    }

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="bills")
    name = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    due_date = models.DateField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    auto_pay = models.BooleanField(default=False)
    is_paid = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["due_date"]

    def __str__(self):
        return f"{self.name} - ${self.amount}"

    @property
    def icon(self):
        return self.ICON_MAP.get(self.category, "📄")


class Transfer(models.Model):
    STATUS_CHOICES = [("pending", "Pending"), ("completed", "Completed"), ("failed", "Failed")]

    from_account = models.ForeignKey(BankAccount, on_delete=models.CASCADE, related_name="outgoing_transfers")
    to_name = models.CharField(max_length=200)
    to_bank = models.CharField(max_length=200, blank=True)
    to_account_number = models.CharField(max_length=30, blank=True)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    note = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="completed")
    date = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return f"Transfer to {self.to_name}: ${self.amount}"


class Loan(models.Model):
    TYPE_CHOICES = [
        ("personal", "Personal Loan"),
        ("home", "Home Loan"),
        ("auto", "Auto Loan"),
        ("business", "Business Loan"),
        ("education", "Education Loan"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending Review"),
        ("approved", "Approved"),
        ("active", "Active"),
        ("paid_off", "Paid Off"),
        ("rejected", "Rejected"),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="loans")
    loan_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="personal")
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    outstanding_balance = models.DecimalField(max_digits=15, decimal_places=2)
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=8.5)
    term_months = models.IntegerField(default=36)
    monthly_payment = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default="active")
    purpose = models.TextField(blank=True)
    disbursement_account = models.ForeignKey(
        BankAccount, on_delete=models.SET_NULL, null=True, blank=True, related_name="loan_disbursements"
    )
    start_date = models.DateField(default=timezone.now)
    next_payment_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_loan_type_display()} - ${self.amount}"

    @property
    def progress_percent(self):
        if self.amount > 0:
            paid = self.amount - self.outstanding_balance
            return int((paid / self.amount) * 100)
        return 0

    @property
    def icon(self):
        icons = {
            "personal": "💰",
            "home": "🏠",
            "auto": "🚗",
            "business": "💼",
            "education": "🎓",
        }
        return icons.get(self.loan_type, "💳")


class Beneficiary(models.Model):
    """Saved transfer recipients."""

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="beneficiaries")
    nickname = models.CharField(max_length=100)
    full_name = models.CharField(max_length=200)
    bank_name = models.CharField(max_length=200)
    account_number = models.CharField(max_length=30)
    is_favorite = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_transfer_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-is_favorite", "nickname"]

    def __str__(self):
        return f"{self.nickname} ({self.account_number})"

    @property
    def initials(self):
        parts = self.full_name.split()
        return "".join(p[0].upper() for p in parts[:2]) if parts else "??"


class SavingsGoal(models.Model):
    CATEGORY_CHOICES = [
        ("emergency", "Emergency Fund"),
        ("vacation", "Vacation"),
        ("home", "Home Purchase"),
        ("car", "Car"),
        ("education", "Education"),
        ("retirement", "Retirement"),
        ("gadgets", "Electronics"),
        ("wedding", "Wedding"),
        ("other", "Other"),
    ]
    ICON_MAP = {
        "emergency": "🛡️",
        "vacation": "✈️",
        "home": "🏠",
        "car": "🚗",
        "education": "🎓",
        "retirement": "🌴",
        "gadgets": "💻",
        "wedding": "💍",
        "other": "🎯",
    }
    COLOR_MAP = {
        "emergency": "from-red-500 to-red-600",
        "vacation": "from-blue-500 to-blue-600",
        "home": "from-green-500 to-green-600",
        "car": "from-gray-700 to-gray-800",
        "education": "from-purple-500 to-purple-600",
        "retirement": "from-teal-500 to-teal-600",
        "gadgets": "from-indigo-500 to-indigo-600",
        "wedding": "from-pink-500 to-pink-600",
        "other": "from-amber-500 to-amber-600",
    }

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="savings_goals")
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="other")
    target_amount = models.DecimalField(max_digits=15, decimal_places=2)
    current_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    deadline = models.DateField(null=True, blank=True)
    linked_account = models.ForeignKey(
        BankAccount, on_delete=models.SET_NULL, null=True, blank=True, related_name="savings_goals"
    )
    is_achieved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} (${self.current_amount}/${self.target_amount})"

    @property
    def progress_percent(self):
        if self.target_amount > 0:
            return min(100, int((self.current_amount / self.target_amount) * 100))
        return 0

    @property
    def remaining(self):
        return max(Decimal("0"), self.target_amount - self.current_amount)

    @property
    def icon(self):
        return self.ICON_MAP.get(self.category, "🎯")

    @property
    def color(self):
        return self.COLOR_MAP.get(self.category, "from-amber-500 to-amber-600")


class Notification(models.Model):
    TYPE_CHOICES = [
        ("transaction", "Transaction"),
        ("security", "Security"),
        ("loan", "Loan"),
        ("card", "Card"),
        ("promotion", "Promotion"),
        ("system", "System"),
    ]
    ICON_MAP = {
        "transaction": "💸",
        "security": "🔒",
        "loan": "💰",
        "card": "💳",
        "promotion": "🎁",
        "system": "⚙️",
    }
    COLOR_MAP = {
        "transaction": "bg-green-100 text-green-600",
        "security": "bg-red-100 text-red-600",
        "loan": "bg-blue-100 text-blue-600",
        "card": "bg-purple-100 text-purple-600",
        "promotion": "bg-amber-100 text-amber-600",
        "system": "bg-gray-100 text-gray-600",
    }

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=200)
    message = models.TextField()
    notification_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default="system")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({'read' if self.is_read else 'unread'})"

    @property
    def icon(self):
        return self.ICON_MAP.get(self.notification_type, "🔔")

    @property
    def color_class(self):
        return self.COLOR_MAP.get(self.notification_type, "bg-gray-100 text-gray-600")


class LoginActivity(models.Model):
    STATUS_CHOICES = [("success", "Success"), ("failed", "Failed")]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="login_activities")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    device = models.CharField(max_length=200, default="Unknown Device")
    browser = models.CharField(max_length=100, default="Unknown Browser")
    location = models.CharField(max_length=200, default="Unknown Location")
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="success")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} - {self.status} at {self.created_at}"


class ChequeBookRequest(models.Model):
    LEAVES_CHOICES = [(25, "25 Leaves"), (50, "50 Leaves"), (100, "100 Leaves")]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("processing", "Processing"),
        ("dispatched", "Dispatched"),
        ("delivered", "Delivered"),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="chequebook_requests")
    account = models.ForeignKey(BankAccount, on_delete=models.CASCADE, related_name="chequebook_requests")
    leaves = models.IntegerField(choices=LEAVES_CHOICES, default=25)
    delivery_address = models.TextField()
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default="pending")
    requested_at = models.DateTimeField(auto_now_add=True)
    tracking_number = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["-requested_at"]

    def __str__(self):
        return f"Cheque Book ({self.leaves} leaves) - {self.status}"


class FakeAccount(models.Model):
    """
    Admin-managed account directory.
    When a user types an account number in the Transfer form, the system
    looks it up here and displays the corresponding account_name automatically.
    """

    account_number = models.CharField(max_length=30, unique=True)
    account_name = models.CharField(max_length=200)
    bank_name = models.CharField(max_length=200, default="Offshore FinTech")
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="fake_accounts_created"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["account_name"]
        verbose_name = "Fake Account"
        verbose_name_plural = "Fake Accounts"

    def __str__(self):
        return f"{self.account_name} ({self.account_number})"


class DepositRequest(models.Model):
    """User deposit requests that require admin verification."""

    STATUS_CHOICES = [
        ("pending", "Pending Verification"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    PAYMENT_METHOD_CHOICES = [
        ("bank_transfer", "Bank Transfer"),
        ("card", "Credit/Debit Card"),
        ("crypto", "Cryptocurrency"),
        ("mobile_money", "Mobile Money"),
        ("other", "Other"),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="deposit_requests")
    account = models.ForeignKey(
        "BankAccount", on_delete=models.SET_NULL, null=True, blank=True, related_name="deposits"
    )
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    currency = models.CharField(max_length=3, default="USD")
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default="bank_transfer")
    reference_number = models.CharField(max_length=100, blank=True)
    screenshot = models.ImageField(upload_to="deposits/", null=True, blank=True)
    notes = models.TextField(blank=True, help_text="Additional notes from user")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")

    # Admin fields
    verified_by = models.ForeignKey(
        CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="verified_deposits"
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    admin_notes = models.TextField(blank=True, help_text="Internal admin notes")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Deposit Request"
        verbose_name_plural = "Deposit Requests"

    def __str__(self):
        return f"{self.user.email} - {self.currency} {self.amount:,.2f} ({self.get_status_display()})"

    @property
    def is_pending(self):
        return self.status == "pending"


class WithdrawalRequest(models.Model):
    """User withdrawal requests that require administrator review."""

    STATUS_CHOICES = [
        ("pending", "Pending Review"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="withdrawal_requests")
    account = models.ForeignKey(
        "BankAccount", on_delete=models.SET_NULL, null=True, blank=True, related_name="withdrawals"
    )
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    currency = models.CharField(max_length=3, default="USD")
    destination = models.CharField(max_length=255)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    reviewed_by = models.ForeignKey(
        CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_withdrawals"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    admin_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.email} - {self.currency} {self.amount:,.2f} ({self.get_status_display()})"

    @property
    def is_pending(self):
        return self.status == "pending"


class SupportTicket(models.Model):
    """Support tickets with optional screenshot attachments."""

    STATUS_CHOICES = [
        ("open", "Open"),
        ("in_progress", "In Progress"),
        ("resolved", "Resolved"),
        ("closed", "Closed"),
    ]

    PRIORITY_CHOICES = [
        ("low", "Low"),
        ("medium", "Medium"),
        ("high", "High"),
        ("urgent", "Urgent"),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="support_tickets")
    subject = models.CharField(max_length=200)
    message = models.TextField()
    screenshot = models.ImageField(upload_to="support/", null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open")
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default="medium")

    # Admin response
    admin_response = models.TextField(blank=True)
    responded_by = models.ForeignKey(
        CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name="responded_tickets"
    )
    responded_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Support Ticket"
        verbose_name_plural = "Support Tickets"

    def __str__(self):
        return f"Ticket #{self.id}: {self.subject} ({self.user.email})"


class CryptoWallet(models.Model):
    """Cryptocurrency wallet for USDT and BTC."""

    CURRENCY_CHOICES = [
        ("USDT", "Tether (USDT)"),
        ("BTC", "Bitcoin (BTC)"),
    ]
    ICON_MAP = {"USDT": "💵", "BTC": "₿"}
    COLOR_MAP = {
        "USDT": "from-green-500 to-green-600",
        "BTC": "from-orange-500 to-amber-500",
    }

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="crypto_wallets")
    currency = models.CharField(max_length=10, choices=CURRENCY_CHOICES)
    balance = models.DecimalField(max_digits=18, decimal_places=8, default=0)
    wallet_address = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ["user", "currency"]
        ordering = ["currency"]

    def __str__(self):
        return f"{self.user.username} - {self.currency}: {self.balance}"

    @property
    def icon(self):
        return self.ICON_MAP.get(self.currency, "💰")

    @property
    def color(self):
        return self.COLOR_MAP.get(self.currency, "from-gray-500 to-gray-600")

    @property
    def display_balance(self):
        if self.currency == "BTC":
            return f"{self.balance:,.8f}"
        return f"{self.balance:,.2f}"


class CryptoTransaction(models.Model):
    """Cryptocurrency transaction history."""

    TYPE_CHOICES = [
        ("deposit", "Deposit"),
        ("withdrawal", "Withdrawal"),
        ("transfer_in", "Transfer In"),
        ("transfer_out", "Transfer Out"),
    ]

    wallet = models.ForeignKey(CryptoWallet, on_delete=models.CASCADE, related_name="transactions")
    transaction_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    amount = models.DecimalField(max_digits=18, decimal_places=8)
    tx_hash = models.CharField(max_length=100, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        sign = "+" if self.amount > 0 else ""
        return f"{self.wallet.currency} {sign}{self.amount}"

    @property
    def is_credit(self):
        return self.amount > 0


class PasswordResetToken(models.Model):
    """Token for password reset - displayed in browser for demo purposes."""

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="reset_tokens")
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)

    def __str__(self):
        return f"Reset token for {self.user.email}"

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        return not self.is_used and not self.is_expired


class EmailVerificationToken(models.Model):
    """Token for email verification - displayed in browser for demo purposes."""

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="verification_tokens")
    token = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)

    def __str__(self):
        return f"Verification token for {self.user.email}"

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        return not self.is_used and not self.is_expired


class Passkey(models.Model):
    """WebAuthn credential used for secure transfer approval."""

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="passkeys")
    credential_id = models.BinaryField(unique=True)  # Binary, never display
    public_key = models.BinaryField()  # Binary, never display
    sign_count = models.BigIntegerField(default=0)
    name = models.CharField(max_length=80, blank=True, default="Passkey")
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Passkey for {self.user.email}"


class TransferOTP(models.Model):
    """One-time password for transfer verification - displayed in browser for demo."""

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name="transfer_otps")
    otp = models.CharField(max_length=6)
    transfer_data = models.JSONField()  # Store pending transfer details
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)

    def __str__(self):
        return f"OTP for {self.user.email}: {self.otp}"

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        return not self.is_used and not self.is_expired
