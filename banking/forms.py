from django import forms
from django.contrib.auth.forms import AuthenticationForm
from .models import CustomUser

INPUT_CLS = (
    "w-full px-4 py-3 border border-gray-200 rounded-xl "
    "focus:ring-2 focus:ring-green-500 focus:border-transparent"
)


class LoginForm(forms.Form):
    email = forms.EmailField(
        widget=forms.EmailInput(
            attrs={
                "class": INPUT_CLS,
                "placeholder": "john@example.com",
            }
        )
    )
    password = forms.CharField(
        widget=forms.PasswordInput(
            attrs={
                "class": INPUT_CLS,
                "placeholder": "••••••••",
            }
        )
    )


class RegisterForm(forms.ModelForm):
    password1 = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(
            attrs={
                "class": INPUT_CLS,
                "placeholder": "••••••••",
            }
        ),
    )
    password2 = forms.CharField(
        label="Confirm Password",
        widget=forms.PasswordInput(
            attrs={
                "class": INPUT_CLS,
                "placeholder": "••••••••",
            }
        ),
    )

    class Meta:
        model = CustomUser
        fields = ["first_name", "last_name", "email"]
        widgets = {
            "first_name": forms.TextInput(
                attrs={
                    "class": INPUT_CLS,
                    "placeholder": "John",
                }
            ),
            "last_name": forms.TextInput(
                attrs={
                    "class": INPUT_CLS,
                    "placeholder": "Smith",
                }
            ),
            "email": forms.EmailInput(
                attrs={
                    "class": INPUT_CLS,
                    "placeholder": "john@example.com",
                }
            ),
        }

    def clean(self):
        cleaned_data = super().clean()
        p1 = cleaned_data.get("password1")
        p2 = cleaned_data.get("password2")
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("Passwords do not match.")
        email = cleaned_data.get("email")
        if email:
            email = email.strip().lower()
            cleaned_data["email"] = email
        if email and CustomUser.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return cleaned_data


class TransferForm(forms.Form):
    from_account = forms.IntegerField()
    amount = forms.DecimalField(max_digits=15, decimal_places=2, min_value=0.01)
    to_name = forms.CharField(max_length=200, min_length=2)
    to_bank = forms.CharField(max_length=200, required=False)
    to_account_number = forms.CharField(max_length=30, required=False, min_length=8)
    note = forms.CharField(max_length=500, required=False)
    
    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount and amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        if amount and amount > 999999999:
            raise forms.ValidationError("Amount exceeds maximum limit.")
        return amount
    
    def clean_to_name(self):
        to_name = self.cleaned_data.get('to_name')
        if to_name and not to_name.replace(' ', '').isalpha():
            raise forms.ValidationError("Recipient name should only contain letters.")
        return to_name
    
    def clean_to_account_number(self):
        account_num = self.cleaned_data.get('to_account_number')
        if account_num and not account_num.replace('-', '').replace(' ', '').isdigit():
            raise forms.ValidationError("Account number should only contain digits.")
        return account_num


class LoanApplicationForm(forms.Form):
    loan_type = forms.ChoiceField(
        choices=[
            ('personal', 'Personal Loan'),
            ('home', 'Home Loan'),
            ('auto', 'Auto Loan'),
            ('business', 'Business Loan'),
            ('education', 'Education Loan'),
        ]
    )
    amount = forms.DecimalField(max_digits=15, decimal_places=2, min_value=1000)
    tenure_months = forms.IntegerField(min_value=6, max_value=360)
    purpose = forms.CharField(max_length=500, widget=forms.Textarea)
    account_id = forms.IntegerField()
    
    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if amount and amount < 1000:
            raise forms.ValidationError("Minimum loan amount is $1,000.")
        if amount and amount > 10000000:
            raise forms.ValidationError("Maximum loan amount is $10,000,000.")
        return amount
    
    def clean_tenure_months(self):
        tenure = self.cleaned_data.get('tenure_months')
        if tenure and tenure < 6:
            raise forms.ValidationError("Minimum loan tenure is 6 months.")
        if tenure and tenure > 360:
            raise forms.ValidationError("Maximum loan tenure is 30 years (360 months).")
        return tenure


class BeneficiaryForm(forms.Form):
    name = forms.CharField(max_length=200, min_length=2)
    account_number = forms.CharField(max_length=30, min_length=8)
    bank_name = forms.CharField(max_length=200)
    swift_code = forms.CharField(max_length=20, required=False)
    
    def clean_name(self):
        name = self.cleaned_data.get('name')
        if name and not name.replace(' ', '').isalpha():
            raise forms.ValidationError("Name should only contain letters.")
        return name
    
    def clean_account_number(self):
        account_num = self.cleaned_data.get('account_number')
        if account_num and not account_num.replace('-', '').replace(' ', '').isdigit():
            raise forms.ValidationError("Account number should only contain digits.")
        return account_num


class PasswordStrengthValidator:
    """Custom password validator for strong passwords"""
    
    def validate(self, password, user=None):
        if len(password) < 8:
            raise forms.ValidationError("Password must be at least 8 characters long.")
        if not any(char.isdigit() for char in password):
            raise forms.ValidationError("Password must contain at least one digit.")
        if not any(char.isupper() for char in password):
            raise forms.ValidationError("Password must contain at least one uppercase letter.")
        if not any(char.islower() for char in password):
            raise forms.ValidationError("Password must contain at least one lowercase letter.")
    
    def get_help_text(self):
        return "Password must be at least 8 characters with uppercase, lowercase, and numbers."


class AdminEmailAuthenticationForm(AuthenticationForm):
    """Django admin login form that asks for the administrator's email address."""

    username = forms.EmailField(
        label="Email address",
        widget=forms.EmailInput(
            attrs={
                "autofocus": True,
                "autocomplete": "email",
                "placeholder": "admin@example.com",
            }
        ),
    )

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()
