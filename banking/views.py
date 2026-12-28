from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.hashers import make_password, check_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.conf import settings
from django.core.signing import BadSignature, SignatureExpired, TimestampSigner
from django.db import transaction as db_transaction
from django.db.models import Sum, Q
from django.utils import timezone
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timedelta
import os
import csv
import json
import dataclasses
import random
import secrets
import string
import logging
import urllib.request
import urllib.error
from enum import Enum
from django.http import HttpResponse, JsonResponse
from django.core.paginator import Paginator
from django.urls import reverse
from functools import wraps
from banking.account_numbers import generate_unique_account_number
from .totp import generate_secret, encrypt_secret, decrypt_secret, provisioning_uri, matching_counter, qr_data_uri

from webauthn import (
    generate_registration_options,
    generate_authentication_options,
    verify_registration_response,
    verify_authentication_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url, options_to_json
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    PublicKeyCredentialType,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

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
    PasswordResetToken,
    EmailVerificationToken,
    TransferOTP,
    AccountTier,
    KYCDocument,
    LoginOTP,
    WithdrawalRequest,
    DepositRequest,
    Passkey,
)
from .forms import LoginForm, RegisterForm


# Configure logger for banking operations
logger = logging.getLogger(__name__)

def _fetch_tatum_wallet(user_id):
    """Fetch a customer's provisioned Tatum deposit addresses from the private wallet service."""
    base_url = os.environ.get("TATUM_WALLET_SERVICE_URL", "").rstrip("/")
    token = os.environ.get("TATUM_WALLET_SERVICE_TOKEN", "")
    if not base_url or not token:
        return None
    request = urllib.request.Request(
        f"{base_url}/internal/wallets/{int(user_id)}",
        headers={"x-internal-token": token, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            data = json.loads(response.read().decode("utf-8"))
            return data if data.get("wallet_status") == "ready" else None
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
        return None


REQUIRED_KYC_DOCUMENT_TYPES = (
    "passport",
    "proof_of_address",
    "selfie",
    "income_proof",
    "signature",
)


def block_if_blocked(view_func):
    """Decorator that blocks users from performing transactions if their account is blocked."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated and hasattr(request.user, "is_blocked") and request.user.is_blocked:
            if request.method == "POST":
                messages.error(request, "⛔ Your account is totally blocked. Please contact customer care.")
                return redirect(request.path)
            # For GET requests on blocked pages, render the blocked page template
            return render(request, "banking/account_blocked.html", status=403)
        return view_func(request, *args, **kwargs)

    return wrapper


def json_auth_required(view_func):
    """Return JSON errors for authentication-protected browser API requests."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"success": False, "error": "Your session has expired. Please sign in again."}, status=401)
        if request.user.is_blocked:
            return JsonResponse({"success": False, "error": "This account is blocked."}, status=403)
        return view_func(request, *args, **kwargs)

    return wrapper


def csrf_failure_view(request, reason=""):
    if request.path.startswith("/dashboard/transfer/passkey/"):
        return JsonResponse(
            {"success": False, "error": "Security token expired. Refresh the page and try again."},
            status=403,
        )
    from django.views.csrf import csrf_failure

    return csrf_failure(request, reason=reason)


def _get_client_ip(request):
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",", 1)[0].strip()
    return request.META.get("REMOTE_ADDR", "127.0.0.1")


def _decode_passkey_value(value):
    """Decode base64url data stored as bytes in the Passkey binary fields."""
    if isinstance(value, bytes):
        value = value.decode("ascii")
    return base64url_to_bytes(value)


def _get_user_agent_info(request):
    ua = request.META.get("HTTP_USER_AGENT", "")
    if "Mobile" in ua or "Android" in ua:
        device = "Mobile"
    elif "Tablet" in ua or "iPad" in ua:
        device = "Tablet"
    else:
        device = "Desktop"
    if "Chrome" in ua:
        browser = "Chrome"
    elif "Firefox" in ua:
        browser = "Firefox"
    elif "Safari" in ua:
        browser = "Safari"
    elif "Edge" in ua:
        browser = "Edge"
    else:
        browser = "Unknown"
    return device, browser


def _webauthn_rp_id(request):
    host = request.get_host().split(":", 1)[0].strip().lower().rstrip(".")
    return host or "localhost"


def _webauthn_expected_origins(request):
    origins = {f"{request.scheme}://{request.get_host()}"}
    site_url = getattr(settings, "SITE_URL", "").rstrip("/")
    if site_url:
        origins.add(site_url)
    host = request.get_host().lower()
    if "localhost" in host or "127.0.0.1" in host or "0.0.0.0" in host:
        origins.update({"http://localhost", "http://localhost:8000", "http://127.0.0.1:8000"})
    return list(origins)


def _jsonify_webauthn(value):
    if isinstance(value, bytes):
        return bytes_to_base64url(value)
    if isinstance(value, Enum):
        return value.value
    if dataclasses.is_dataclass(value):
        payload = {}
        for field in dataclasses.fields(value):
            key = field.name
            # The Python WebAuthn library uses snake_case dataclass fields,
            # while the browser API requires camelCase dictionary keys.
            parts = key.split("_")
            key = parts[0] + "".join(part.capitalize() for part in parts[1:])
            payload[key] = _jsonify_webauthn(getattr(value, field.name))
        return payload
    if isinstance(value, dict):
        return {str(key): _jsonify_webauthn(val) for key, val in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonify_webauthn(item) for item in value]
    return value


def _load_json_body(request):
    if not request.body:
        return None
    try:
        return json.loads(request.body.decode("utf-8"))
    except (TypeError, ValueError):
        return None


def _account_number_variants(account_number):
    """Return the common unformatted/formatted forms of a numeric account number."""
    value = (account_number or "").strip()
    digits = value.replace("-", "").replace(" ", "")
    variants = {value}
    if digits.isdigit():
        variants.add(digits)
        if len(digits) == 16:
            variants.add("-".join(digits[index : index + 4] for index in range(0, 16, 4)))
    return variants


def _find_internal_recipient(account_number, exclude_user=None):
    """Resolve a recipient by either their bank account or user account number."""
    variants = _account_number_variants(account_number)
    account = (
        BankAccount.objects.select_related("user")
        .filter(account_number__in=variants, status="active")
        .exclude(user=exclude_user)
        .first()
    )
    if account:
        return account

    user_query = CustomUser.objects.filter(account_number__in=variants)
    if exclude_user:
        user_query = user_query.exclude(id=exclude_user.id)
    user = user_query.first()
    if user:
        return (
            BankAccount.objects.select_related("user")
            .filter(user=user, status="active")
            .first()
        )
    return None


def login_view(request):
    """Login with TOTP for enrolled users and email OTP during migration."""
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            user = authenticate(
                request,
                username=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
            )
            if user:
                logger.info("Customer login credentials accepted; user_id=%s", user.pk)
                # Check email verification
                if not user.email_verified:
                    logger.warning("Customer login blocked because email is unverified; user_id=%s", user.pk)
                    messages.warning(request, "⚠️ Please verify your email before logging in.")
                    return render(request, "banking/login.html", {"form": form})

                # Enrolled customers use an authenticator app instead of email OTP.
                if user.totp_enabled:
                    request.session.pop("login_otp_admin", None)
                    request.session["login_otp_user_id"] = user.id
                    request.session["login_otp_id"] = None
                    request.session["login_otp_mode"] = "totp"
                    request.session["login_otp_expires_at"] = (timezone.now() + timedelta(minutes=5)).timestamp()
                    return redirect("login_verify_otp")

                request.session.pop("login_otp_admin", None)
                request.session.pop("login_otp_mode", None)
                request.session.pop("login_otp_expires_at", None)

                # Serialize OTP issuance by locking the user row. Repeated form
                # submissions during the cooldown reuse the active OTP instead
                # of sending a second message or invalidating the first code.
                now = timezone.now()
                otp_cooldown = timedelta(seconds=90)
                with db_transaction.atomic():
                    locked_user = CustomUser.objects.select_for_update().get(pk=user.pk)
                    recent_otp = (
                        LoginOTP.objects.filter(
                            user=locked_user,
                            is_used=False,
                            expires_at__gt=now,
                            created_at__gte=now - otp_cooldown,
                        )
                        .order_by("-created_at")
                        .first()
                    )
                    if recent_otp:
                        # Re-send the same still-valid code. Previously we skipped
                        # delivery during the cooldown, which stranded users if the
                        # first accepted email never reached their inbox.
                        otp = recent_otp
                        otp_code = recent_otp.otp
                        otp_was_sent = True
                    else:
                        LoginOTP.objects.filter(user=locked_user, is_used=False).update(is_used=True)
                        otp_code = "".join(random.choices(string.digits, k=6))
                        otp = LoginOTP.objects.create(
                            user=locked_user,
                            otp=otp_code,
                            expires_at=now + timedelta(minutes=10),
                            ip_address=_get_client_ip(request),
                        )
                        otp_was_sent = True

                # Only send after the database transaction has committed.
                if otp_was_sent:
                    from .email_utils import send_login_otp_email

                    try:
                        email_sent = send_login_otp_email(
                            locked_user, otp_code, _get_client_ip(request)
                        )
                    except Exception:
                        logger.exception("Login OTP email send failed for %s", locked_user.email)
                        email_sent = False

                    if not email_sent:
                        otp.is_used = True
                        otp.save(update_fields=["is_used"])
                        form.add_error(
                            None,
                            "We couldn't send your verification code. Please try again later.",
                        )
                        return render(request, "banking/login.html", {"form": form})

                # Store user ID in session for OTP verification
                request.session["login_otp_user_id"] = locked_user.id
                request.session["login_otp_id"] = otp.id

                messages.info(request, f"A verification code is ready for {locked_user.email}. If you just requested one, use the most recent email.")
                return redirect("login_verify_otp")
            else:
                logger.warning("Customer login authentication rejected; form_valid=true")
                form.add_error(None, "Invalid email or password.")
        else:
            logger.warning("Customer login form validation failed; fields=%s", sorted(form.errors.keys()))
    else:
        form = LoginForm()
    return render(request, "banking/login.html", {"form": form})


def login_verify_otp_view(request):
    """Verify an authenticator code or transitional email OTP."""
    user_id = request.session.get("login_otp_user_id")
    otp_id = request.session.get("login_otp_id")
    otp_mode = request.session.get("login_otp_mode", "email")

    if not user_id or (not otp_id and otp_mode != "totp"):
        messages.error(request, "Session expired. Please login again.")
        return redirect("login")

    try:
        user = CustomUser.objects.get(id=user_id)
        otp_record = None if otp_mode == "totp" else LoginOTP.objects.get(id=otp_id, user=user)
    except (CustomUser.DoesNotExist, LoginOTP.DoesNotExist):
        messages.error(request, "Invalid session. Please login again.")
        return redirect("login")

    if otp_mode == "totp" and timezone.now().timestamp() > request.session.get("login_otp_expires_at", 0):
        request.session.pop("login_otp_user_id", None)
        request.session.pop("login_otp_id", None)
        request.session.pop("login_otp_mode", None)
        request.session.pop("login_otp_admin", None)
        request.session.pop("login_otp_expires_at", None)
        messages.error(request, "Authenticator challenge expired. Please sign in again.")
        return redirect("login")

    if otp_mode == "totp" and not user.totp_enabled:
        request.session.pop("login_otp_user_id", None)
        request.session.pop("login_otp_id", None)
        request.session.pop("login_otp_mode", None)
        request.session.pop("login_otp_admin", None)
        request.session.pop("login_otp_expires_at", None)
        messages.error(request, "Authenticator verification is no longer available. Please sign in again.")
        return redirect("login")

    if request.method == "POST":
        otp_input = request.POST.get("otp", "").strip()

        if otp_mode == "totp":
            secret = decrypt_secret(user.totp_secret_encrypted)
            matched = matching_counter(secret, otp_input, last_counter=user.totp_last_counter) if secret else None
            if matched is not None:
                with db_transaction.atomic():
                    locked_user = CustomUser.objects.select_for_update().get(pk=user.pk)
                    locked_secret = decrypt_secret(locked_user.totp_secret_encrypted)
                    matched = matching_counter(locked_secret, otp_input, last_counter=locked_user.totp_last_counter) if locked_secret else None
                    if matched is not None:
                        locked_user.totp_last_counter = matched
                        locked_user.save(update_fields=["totp_last_counter"])
                        user = locked_user
                    else:
                        matched = None
            if matched is None:
                with db_transaction.atomic():
                    locked_user = CustomUser.objects.select_for_update().get(pk=user.pk)
                    recovery_codes = list(locked_user.totp_recovery_codes or [])
                    recovery_index = next(
                        (i for i, hashed in enumerate(recovery_codes) if check_password(otp_input, hashed)),
                        None,
                    )
                    if recovery_index is not None:
                        recovery_codes.pop(recovery_index)
                        locked_user.totp_recovery_codes = recovery_codes
                        locked_user.save(update_fields=["totp_recovery_codes"])
                        user = locked_user
                if recovery_index is None:
                    messages.error(request, "Invalid or already-used authenticator code.")
                    return render(request, "banking/login_otp.html", {"email": user.email, "totp_required": True})
            request.session.pop("login_otp_user_id", None)
            request.session.pop("login_otp_id", None)
            request.session.pop("login_otp_mode", None)
            request.session.pop("login_otp_expires_at", None)
            is_admin_login = bool(request.session.pop("login_otp_admin", False))
            login(request, user, backend="banking.authentication.EmailBackend")
            device, browser = _get_user_agent_info(request)
            LoginActivity.objects.create(
                user=user, ip_address=_get_client_ip(request), device=device, browser=browser,
                location="Authenticator Verified", status="success"
            )
            messages.success(request, f"Welcome back, {user.first_name or user.email}!")
            return redirect("admin_panel" if is_admin_login else "dashboard")

        if not otp_record.is_valid:
            messages.error(request, "Verification code has expired. Please login again.")
            return redirect("login")

        if otp_record.otp == otp_input:
            # OTP verified - log in the user
            otp_record.is_used = True
            otp_record.save()

            # Clear session data
            del request.session["login_otp_user_id"]
            del request.session["login_otp_id"]

            # Log in
            login(request, user, backend="banking.authentication.EmailBackend")
            device, browser = _get_user_agent_info(request)
            ip = _get_client_ip(request)
            LoginActivity.objects.create(
                user=user, ip_address=ip, device=device, browser=browser, location="OTP Verified", status="success"
            )

            messages.success(request, f"Welcome back, {user.first_name or user.email}!")
            return redirect("dashboard")
        else:
            messages.error(request, "❌ Invalid verification code. Please try again.")

    return render(
        request,
        "banking/login_otp.html",
        {
            "email": user.email,
            "otp_expires": otp_record.expires_at if otp_record else None,
            "totp_required": otp_mode == "totp",
        },
    )


def passkey_login_begin_view(request):
    """Create a WebAuthn assertion challenge for a user's passkey login."""
    if request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "You are already signed in."}, status=400)
    if request.method != "GET":
        return JsonResponse({"success": False, "error": "Method not allowed."}, status=405)

    email = (request.GET.get("email") or "").strip().lower()
    
    # Email is now optional - allows discovery-based login
    user = None
    passkeys = []
    
    if email:
        # Traditional flow: email provided, look up user's passkeys
        user = CustomUser.objects.filter(
            username=email,
            email_verified=True,
            is_active=True,
            is_blocked=False,
        ).first()
        if not user:
            return JsonResponse(
                {"success": False, "error": "Enter your email address and register a passkey first."},
                status=400,
            )
        passkeys = list(Passkey.objects.filter(user=user).order_by("created_at"))
        if not passkeys:
            return JsonResponse(
                {"success": False, "error": "No passkey is registered for this account."},
                status=400,
            )
    else:
        # Discovery flow: no email provided, allow any valid passkey (user will be identified after assertion)
        # Get all passkeys from active users (this is safe because we verify the assertion signature)
        passkeys = list(Passkey.objects.filter(user__is_active=True, user__is_blocked=False, user__email_verified=True).order_by("created_at"))
        if not passkeys:
            return JsonResponse(
                {"success": False, "error": "No passkeys are registered. Please sign in with email and password first."},
                status=400,
            )

    challenge = secrets.token_bytes(32)
    request.session["webauthn_login_challenge"] = bytes_to_base64url(challenge)
    request.session["webauthn_login_challenge_expires_at"] = (timezone.now() + timedelta(minutes=2)).timestamp()
    request.session.pop("webauthn_login_user_id", None)
    if user:
        request.session["webauthn_login_user_id"] = user.id
    allow_credentials = [
        PublicKeyCredentialDescriptor(
            id=_decode_passkey_value(passkey.credential_id),
            type=PublicKeyCredentialType.PUBLIC_KEY,
        )
        for passkey in passkeys
    ]
    options = generate_authentication_options(
        rp_id=_webauthn_rp_id(request),
        challenge=challenge,
        allow_credentials=allow_credentials,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    return JsonResponse({"success": True, "options": json.loads(options_to_json(options))})


def passkey_login_complete_view(request):
    """Verify a WebAuthn assertion and sign the user in."""
    if request.user.is_authenticated:
        return JsonResponse({"success": False, "error": "You are already signed in."}, status=400)
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "Method not allowed."}, status=405)

    challenge = request.session.get("webauthn_login_challenge")
    user_id = request.session.pop("webauthn_login_user_id", None)
    expires_at = request.session.get("webauthn_login_challenge_expires_at", 0)
    request.session.pop("webauthn_login_challenge", None)
    request.session.pop("webauthn_login_challenge_expires_at", None)
    if not challenge or timezone.now().timestamp() > expires_at:
        request.session.pop("webauthn_login_user_id", None)
        return JsonResponse({"success": False, "error": "Passkey login challenge expired. Please try again."}, status=400)
    payload = _load_json_body(request)
    if not isinstance(payload, dict):
        request.session.pop("webauthn_login_user_id", None)
        return JsonResponse({"success": False, "error": "Invalid passkey response. Please try again."}, status=400)

    credential_id = payload.get("id")
    if not isinstance(credential_id, str) or not credential_id:
        return JsonResponse({"success": False, "error": "No credential identifier supplied."}, status=400)

    # Try to find the passkey by credential_id
    try:
        credential_id_bytes = credential_id.encode("ascii")
    except UnicodeEncodeError:
        return JsonResponse({"success": False, "error": "Invalid credential identifier."}, status=400)
    passkey = Passkey.objects.select_related("user").filter(
        credential_id=credential_id_bytes
    ).first()
    if not passkey:
        return JsonResponse({"success": False, "error": "That passkey is not registered. Please register a passkey first."}, status=400)
    
    user = passkey.user
    
    # If user_id was set in session (email-based flow), verify it matches
    if user_id and user.id != user_id:
        return JsonResponse({"success": False, "error": "Passkey does not match the email provided."}, status=400)
    
    # Verify user is still active
    if not (user.is_active and not user.is_blocked and user.email_verified):
        return JsonResponse({"success": False, "error": "This account is not eligible for passkey login."}, status=400)

    try:
        verified = verify_authentication_response(
            credential=payload,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=_webauthn_rp_id(request),
            expected_origin=_webauthn_expected_origins(request),
            credential_public_key=_decode_passkey_value(passkey.public_key),
            credential_current_sign_count=passkey.sign_count,
            require_user_verification=True,
        )
    except (ValueError, TypeError, KeyError) as exc:
        logger.warning("Passkey login failed for %s: %s", user.email, exc)
        return JsonResponse({"success": False, "error": "Passkey verification failed. Please try again."}, status=400)
    except Exception:
        logger.exception("Unexpected passkey login verification error for %s", user.email)
        return JsonResponse({"success": False, "error": "Passkey verification could not be completed. Please try again."}, status=400)

    passkey.sign_count = verified.new_sign_count
    passkey.last_used_at = timezone.now()
    passkey.save(update_fields=["sign_count", "last_used_at"])
    request.session.pop("webauthn_login_user_id", None)
    request.session.pop("webauthn_login_challenge_expires_at", None)

    login(request, user, backend="banking.authentication.EmailBackend")
    device, browser = _get_user_agent_info(request)
    LoginActivity.objects.create(
        user=user,
        ip_address=_get_client_ip(request),
        device=device,
        browser=browser,
        location="Passkey Verified",
        status="success",
    )
    return JsonResponse({"success": True, "redirect_url": reverse("dashboard")})



def _get_offshore_admin_account():
    """Resolve only the designated Offshore Bank administrator account."""
    user = CustomUser.objects.filter(email__iexact=settings.ADMIN_EMAIL, is_active=True).first()
    if user and (user.is_staff or user.is_superuser or user.role == "admin"):
        return user
    return None


def admin_password_setup_view(request):
    """Admin-only email-code flow to establish or reset the designated admin password."""
    session_key = "offshore_admin_password_setup"
    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "send_code":
            admin_user = _get_offshore_admin_account()
            if admin_user is None:
                messages.error(request, "The administrator account is unavailable. Contact support.")
                return redirect("admin_password_setup")
            from .email_utils import send_admin_password_setup_code
            code = f"{secrets.randbelow(1000000):06d}"
            request.session[session_key] = {
                "user_id": admin_user.pk,
                "code_hash": make_password(code),
                "expires_at": (timezone.now() + timedelta(minutes=10)).timestamp(),
                "attempts": 0,
                "verified": False,
            }
            if not send_admin_password_setup_code(admin_user.email, code):
                request.session.pop(session_key, None)
                messages.error(request, "We couldn't send the code. Please try again later.")
            else:
                messages.success(request, f"A six-digit security code has been sent to {admin_user.email}. It expires in 10 minutes.")
            return redirect("admin_password_setup")

        state = request.session.get(session_key)
        admin_user = _get_offshore_admin_account()
        if not state or not admin_user or state.get("user_id") != admin_user.pk:
            request.session.pop(session_key, None)
            messages.error(request, "Your setup session expired. Request a new code.")
            return redirect("admin_password_setup")

        if action == "verify_code":
            if timezone.now().timestamp() > state.get("expires_at", 0) or state.get("attempts", 0) >= 5:
                request.session.pop(session_key, None)
                messages.error(request, "That code has expired. Request a new one.")
                return redirect("admin_password_setup")
            code = (request.POST.get("code") or "").strip()
            if len(code) != 6 or not code.isdigit() or not check_password(code, state.get("code_hash", "")):
                state["attempts"] = state.get("attempts", 0) + 1
                request.session[session_key] = state
                messages.error(request, "Invalid code. Please check the email and try again.")
                return redirect("admin_password_setup")
            state["verified"] = True
            state["verified_at"] = timezone.now().timestamp()
            request.session[session_key] = state
            messages.success(request, "Email verified. You can now create your administrator password.")
            return redirect("admin_password_setup")

        if action == "set_password":
            if not state.get("verified") or timezone.now().timestamp() - state.get("verified_at", 0) > 600:
                request.session.pop(session_key, None)
                messages.error(request, "Verification expired. Request a new code.")
                return redirect("admin_password_setup")
            password = request.POST.get("password", "")
            confirmation = request.POST.get("confirm_password", "")
            if password != confirmation:
                messages.error(request, "The passwords do not match.")
                return redirect("admin_password_setup")
            try:
                validate_password(password, user=admin_user)
            except ValidationError as exc:
                for error in exc.messages:
                    messages.error(request, error)
                return redirect("admin_password_setup")
            admin_user.set_password(password)
            admin_user.save(update_fields=["password"])
            request.session.pop(session_key, None)
            messages.success(request, "Administrator password created. You can now sign in.")
            return redirect("admin_app_login")

    state = request.session.get(session_key, {})
    if state and timezone.now().timestamp() > state.get("expires_at", 0):
        request.session.pop(session_key, None)
        state = {}
    return render(request, "banking/admin_password_setup.html", {
        "code_sent": bool(state),
        "verified": bool(state.get("verified")),
        "admin_email": getattr(_get_offshore_admin_account(), "email", settings.ADMIN_EMAIL),
    })


def admin_login_view(request):
    """Separate login page for administrators only."""
    if request.user.is_authenticated:
        if request.user.is_staff or request.user.is_superuser or request.user.role == "admin":
            return redirect("admin_panel")
        # Do not reuse a customer-dashboard session for the administrator portal.
        logout(request)

    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            user = authenticate(
                request,
                username=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
            )
            if user:
                if not (user.is_staff or user.is_superuser or user.role == "admin"):
                    form.add_error(None, "Access denied. This login is for administrators only.")
                else:
                    if not user.totp_enabled:
                        form.add_error(
                            None,
                            "Set up an authenticator app first. Sign in through the customer login, open Security Center, and enable Authenticator App before using the administrator portal.",
                        )
                    else:
                        request.session["login_otp_user_id"] = user.id
                        request.session["login_otp_id"] = None
                        request.session["login_otp_mode"] = "totp"
                        request.session["login_otp_expires_at"] = (timezone.now() + timedelta(minutes=5)).timestamp()
                        request.session["login_otp_admin"] = True
                        return redirect("login_verify_otp")
            else:
                form.add_error(None, "Invalid credentials.")
    else:
        form = LoginForm()
    return render(request, "banking/admin_login.html", {"form": form})


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.username = form.cleaned_data["email"]
            user.set_password(form.cleaned_data["password1"])
            account_number = generate_unique_account_number()
            user.account_number = account_number
            # Do not activate or provision a banking account until ownership of
            # the submitted email address has been confirmed.
            user.is_active = False
            user.email_verified = False
            user.save()
            Notification.objects.create(
                user=user,
                title="Welcome to Offshore FinTech!",
                message="Your account has been created. Please verify your email to get started.",
                notification_type="system",
            )
            # Create email verification token
            import secrets

            token = secrets.token_urlsafe(32)
            expires_at = timezone.now() + timedelta(hours=24)
            EmailVerificationToken.objects.create(
                user=user,
                token=token,
                expires_at=expires_at,
            )
            verification_link = request.build_absolute_uri(f"/verify-email/{token}/")

            # Send verification email to user
            from .email_utils import send_verification_email

            try:
                send_verification_email(user, verification_link)
            except Exception as e:
                logger.error(f"Registration verification email failed for {user.email}: {e}")

            messages.success(request, "✅ Account created! Please check your email for a verification link.")
            return render(
                request,
                "banking/register.html",
                {
                    "form": RegisterForm(),
                    "verification_link": True,
                    "registered_email": user.email,
                },
            )
    else:
        form = RegisterForm()
    return render(request, "banking/register.html", {"form": form})


def logout_view(request):
    logout(request)
    return redirect("home")


def _send_transfer_otp_email(request, otp_code, from_account, amount, to_name, to_bank):
    """Send the email fallback only when the user explicitly requests it."""
    from django.conf import settings
    from django.core.mail import send_mail

    try:
        sent = send_mail(
            subject="Offshore FinTech - Transfer Verification Code",
            message=f"""Your transfer verification code is: {otp_code}

Transfer Details:
Amount: {from_account.currency_symbol}{amount:,.2f}
To: {to_name}
{f"Bank: {to_bank}" if to_bank else ""}

This code will expire in 10 minutes.

If you did not initiate this transfer, please contact us immediately.

Offshore FinTech Security Team""",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[request.user.email],
            fail_silently=False,
        )
        if not sent:
            raise RuntimeError("Transfer OTP email was not accepted by the configured email backend.")
    except Exception:
        logger.exception("Transfer OTP email failed for %s", request.user.email)
        messages.error(request, "We could not send the verification code. Please try again shortly.")
        return False

    messages.info(request, "📧 A verification code has been sent to your email.")
    return True


@login_required
def dashboard_view(request):
    accounts = request.user.bank_accounts.filter(status="active")
    total_balance = accounts.aggregate(total=Sum("balance"))["total"] or Decimal("0")
    now = timezone.now()
    recent_transactions = (
        Transaction.objects.filter(account__user=request.user, date__lte=now)
        .select_related("account")
        .order_by("-date")[:5]
    )
    today_income = (
        Transaction.objects.filter(
            account__user=request.user,
            date__date=timezone.localdate(),
            date__lte=now,
            amount__gt=0,
        ).aggregate(total=Sum("amount"))["total"]
        or Decimal("0")
    )

    # Monthly overview - filter by current month
    monthly_txs = Transaction.objects.filter(
        account__user=request.user,
        date__year=now.year,
        date__month=now.month,
        date__lte=now,
    )

    spending = monthly_txs.filter(amount__lt=0).values("category").annotate(total=Sum("amount")).order_by("total")

    income = monthly_txs.filter(amount__gt=0).aggregate(total=Sum("amount"))["total"] or Decimal("0")

    expenses = abs(monthly_txs.filter(amount__lt=0).aggregate(total=Sum("amount"))["total"] or Decimal("0"))

    upcoming_bills = request.user.bills.filter(is_paid=False)[:3]
    active_loans = request.user.loans.filter(status="active")[:2]
    savings_goals = request.user.savings_goals.filter(is_achieved=False)[:3]
    unread_count = request.user.notifications.filter(is_read=False).count()
    recent_notifications = request.user.notifications.all()[:4]

    # Crypto wallets
    crypto_wallets = request.user.crypto_wallets.all()
    usdt_wallet = crypto_wallets.filter(currency="USDT").first()
    btc_wallet = crypto_wallets.filter(currency="BTC").first()

    net_savings = income - expenses
    context = {
        "accounts": accounts,
        "total_balance": total_balance,
        "recent_transactions": recent_transactions,
        "today_income": today_income,
        "spending": spending,
        "income": income,
        "expenses": expenses,
        "net_savings": net_savings,
        "net_savings_abs": abs(net_savings),
        "upcoming_bills": upcoming_bills,
        "active_loans": active_loans,
        "savings_goals": savings_goals,
        "unread_count": unread_count,
        "recent_notifications": recent_notifications,
        "crypto_wallets": crypto_wallets,
        "usdt_wallet": usdt_wallet,
        "btc_wallet": btc_wallet,
    }
    return render(request, "banking/dashboard.html", context)


@login_required
def accounts_view(request):
    accounts = request.user.bank_accounts.all()
    total_balance = accounts.aggregate(total=Sum("balance"))["total"] or Decimal("0")
    recent_activity = Transaction.objects.filter(account__user=request.user).select_related("account")[:6]
    context = {
        "accounts": accounts,
        "total_balance": total_balance,
        "recent_activity": recent_activity,
    }
    return render(request, "banking/accounts.html", context)


@login_required
@block_if_blocked
def transfer_view(request):
    accounts = request.user.bank_accounts.filter(status="active")
    destination = request.GET.get("destination", "user")
    if destination not in {"user", "bank"}:
        destination = "user"
    account_numbers = list(request.user.bank_accounts.values_list("account_number", flat=True))
    outgoing_transfers = list(
        Transfer.objects.filter(from_account__user=request.user).select_related("from_account")
    )
    incoming_transfers = list(
        Transfer.objects.filter(to_account_number__in=account_numbers, to_bank="Offshore FinTech")
        .exclude(from_account__user=request.user)
        .select_related("from_account")
    )
    recent_transfers = []
    for transfer in outgoing_transfers:
        recent_transfers.append(
            {
                "counterparty_name": transfer.to_name,
                "date": transfer.date,
                "amount": transfer.amount,
                "status": transfer.status,
                "is_incoming": False,
            }
        )
    for transfer in incoming_transfers:
        sender_name = transfer.from_account.user.get_full_name() or transfer.from_account.user.email
        recent_transfers.append(
            {
                "counterparty_name": sender_name,
                "date": transfer.date,
                "amount": transfer.amount,
                "status": transfer.status,
                "is_incoming": True,
            }
        )
    recent_transfers = sorted(recent_transfers, key=lambda item: item["date"], reverse=True)[:5]
    beneficiaries = request.user.beneficiaries.all()
    passkeys = request.user.passkeys.all().order_by("-created_at")

    # Check for pending OTP verification
    pending_otp = None
    otp_data = None
    if "pending_otp_id" in request.session:
        try:
            pending_otp = TransferOTP.objects.get(id=request.session["pending_otp_id"], user=request.user)
            if pending_otp.is_valid:
                otp_data = pending_otp.transfer_data
            else:
                del request.session["pending_otp_id"]
                pending_otp = None
        except TransferOTP.DoesNotExist:
            del request.session["pending_otp_id"]

    if request.method == "POST":
        # Only verified accounts can initiate outbound transfers
        if not request.user.is_verified:
            messages.error(
                request,
                "⛔ Your account must be verified before you can send funds. "
                "Please wait for an administrator to verify your account or contact customer support.",
            )
            return redirect("transfer")

        transfer_type = request.POST.get("transfer_type", "other")
        from_acc_id = request.POST.get("from_account")
        amount_str = request.POST.get("amount", "0")
        note = request.POST.get("note", "")

        try:
            amount = Decimal(amount_str)
            from_account = get_object_or_404(BankAccount, id=from_acc_id, user=request.user)

            if amount <= 0:
                messages.error(request, "Amount must be greater than zero.")
            elif amount > from_account.balance:
                messages.error(request, "Insufficient funds.")
            else:
                to_name = ""
                to_bank = ""
                to_acc_num = ""
                to_account_id = None

                if transfer_type == "own":
                    to_acc_id = request.POST.get("to_account")
                    to_account = get_object_or_404(BankAccount, id=to_acc_id, user=request.user)
                    to_name = to_account.name
                    to_account_id = to_account.id
                else:
                    ben_id = request.POST.get("beneficiary_id")
                    if ben_id:
                        ben = get_object_or_404(Beneficiary, id=ben_id, user=request.user)
                        to_name = ben.full_name
                        to_bank = ben.bank_name
                        to_acc_num = ben.account_number
                    else:
                        to_name = request.POST.get("to_name", "").strip()
                        to_bank = request.POST.get("to_bank", "")
                        to_acc_num = request.POST.get("to_account_number", "")
                        recipient = _find_internal_recipient(to_acc_num, exclude_user=request.user)
                        if recipient:
                            to_name = recipient.user.get_full_name() or recipient.user.email
                            to_bank = "Offshore FinTech"
                            to_account_id = recipient.id
                            transfer_type = "internal"

                recipient_is_valid = transfer_type == "own"
                if transfer_type != "own" and not to_acc_num:
                    messages.error(request, "Recipient account number is required.")
                elif transfer_type != "own" and not to_name:
                    messages.error(request, "Recipient name is required.")
                elif transfer_type != "own" and not to_bank:
                    messages.error(request, "Recipient bank is required.")
                else:
                    recipient_is_valid = True
                    # Ensure any match against an internal account number is treated as an internal transfer,
                    # even if the user manually types the name or the form is otherwise ambiguous.
                    if not transfer_type == "own" and to_acc_num:
                        recipient = _find_internal_recipient(to_acc_num, exclude_user=request.user)
                        if recipient and recipient.id != from_account.id:
                            to_name = recipient.user.get_full_name() or recipient.user.email
                            to_bank = "Offshore FinTech"
                            to_account_id = recipient.id
                            transfer_type = "internal"

                if recipient_is_valid:
                    # TOTP-enrolled customers approve transfers in their authenticator app.
                    use_totp = request.user.totp_enabled
                    otp_code = "" if use_totp else "".join(random.choices(string.digits, k=6))
                    expires_at = timezone.now() + timedelta(minutes=10)

                    # Invalidate any existing pending approvals.
                    TransferOTP.objects.filter(user=request.user, is_used=False).update(is_used=True)

                    otp_record = TransferOTP.objects.create(
                        user=request.user,
                        otp=otp_code,
                        transfer_data={
                            "transfer_type": transfer_type,
                            "from_account_id": from_account.id,
                            "to_account_id": to_account_id,
                            "amount": str(amount),
                            "to_name": to_name,
                            "to_bank": to_bank,
                            "to_account_number": to_acc_num,
                            "note": note,
                        },
                        expires_at=expires_at,
                    )

                    email_sent = False
                    if not use_totp:
                        # Accounts not yet enrolled retain the existing email fallback during rollout.
                        email_sent = _send_transfer_otp_email(request, otp_code, from_account, amount, to_name, to_bank)
                    request.session["transfer_use_email_otp"] = (not bool(passkeys)) and not use_totp
                    request.session["transfer_use_totp"] = use_totp
                    if use_totp:
                        messages.info(request, "Open your authenticator app and enter its current six-digit code to approve this transfer.")
                    elif passkeys and email_sent:
                        messages.info(request, "Approve with your passkey, or use the email code already sent if passkey approval fails.")
                    elif passkeys and not email_sent:
                        messages.warning(request, "Passkey approval is available, but email fallback could not be sent. Check your email settings.")

                    request.session["pending_otp_id"] = otp_record.id

                    context = {
                        "accounts": accounts,
                        "recent_transfers": recent_transfers,
                        "beneficiaries": beneficiaries,
                        "passkeys": passkeys,
                        "pending_otp": otp_record,
                        "otp_data": otp_record.transfer_data,
                        "destination": destination,
                        "use_email_otp": request.session.get("transfer_use_email_otp", False),
                        "totp_enabled": request.user.totp_enabled,
                    }
                    response = render(request, "banking/transfer.html", context)
                    return response

        except (ValueError, InvalidOperation):
            messages.error(request, "Transfer failed. Please try again.")

    context = {
        "accounts": accounts,
        "recent_transfers": recent_transfers,
        "beneficiaries": beneficiaries,
        "passkeys": passkeys,
        "pending_otp": pending_otp,
        "otp_data": otp_data,
        "destination": destination,
        "use_email_otp": request.session.get("transfer_use_email_otp", False),
        "totp_enabled": request.user.totp_enabled,
    }
    return render(request, "banking/transfer.html", context)


@login_required
def transfer_success_view(request):
    """Show a dedicated success confirmation page after a completed transfer."""
    data = request.session.pop("transfer_success", None)
    if not data:
        # If no session data (e.g. direct navigation), redirect to transfer page
        return redirect("transfer")
    context = {
        "amount": Decimal(data["amount"]),
        "to_name": data["to_name"],
        "to_bank": data.get("to_bank", ""),
        "to_acc_num": data.get("to_acc_num", ""),
        "from_account": data.get("from_account", ""),
        "transfer_type": data.get("transfer_type", "other"),
        "reference": data.get("reference", ""),
        "completed_at": data.get("completed_at", ""),
    }
    return render(request, "banking/transfer_success.html", context)


@db_transaction.atomic
def _execute_verified_transfer(request, otp_record, verification_method):
    """Complete a pending transfer after a valid passkey or OTP verification."""
    otp_record = TransferOTP.objects.select_for_update().get(pk=otp_record.pk, user=request.user)
    if not otp_record.is_valid:
        messages.error(request, "This transfer verification has expired or was already used.")
        return False
    transfer_data = otp_record.transfer_data

    from_account = get_object_or_404(
        BankAccount, id=transfer_data["from_account_id"], user=request.user, status="active"
    )
    amount = Decimal(transfer_data["amount"])
    if amount <= 0:
        messages.error(request, "Transfer amount must be greater than zero.")
        return False
    to_name = transfer_data["to_name"]
    to_bank = transfer_data.get("to_bank", "")
    to_acc_num = transfer_data.get("to_account_number", "")
    note = transfer_data.get("note", "")
    transfer_type = transfer_data.get("transfer_type", "other")

    # Resolve the destination again at execution time. The account may have
    # been found after the transfer form was submitted, and internal accounts
    # must never fall through to the external debit-only path.
    if transfer_type != "own" and to_acc_num:
        recipient = _find_internal_recipient(to_acc_num, exclude_user=request.user)
        if recipient and recipient.id != from_account.id:
            transfer_type = "internal"
            transfer_data["to_account_id"] = recipient.id
            to_name = recipient.user.get_full_name() or recipient.user.email
            to_bank = "Offshore FinTech"
            to_acc_num = recipient.account_number

    if transfer_type in ("own", "internal"):
        to_account_id = transfer_data.get("to_account_id")
        if not to_account_id and to_acc_num:
            recipient = _find_internal_recipient(to_acc_num, exclude_user=request.user)
            if recipient and recipient.id != from_account.id:
                to_account_id = recipient.id
                transfer_type = "internal"
                to_name = recipient.user.get_full_name() or recipient.user.email
                to_bank = "Offshore FinTech"
                to_acc_num = recipient.account_number

        if not to_account_id:
            messages.error(request, "Invalid destination account.")
            return False

        to_account = get_object_or_404(BankAccount, id=to_account_id, status="active")
        if to_account.id == from_account.id:
            messages.error(request, "You cannot transfer to the same account.")
            return False
        if transfer_type == "own" and to_account.user_id != request.user.id:
            messages.error(request, "Invalid destination account.")
            return False
        if transfer_type == "internal" and to_account.user_id == request.user.id:
            messages.error(request, "Choose another user's account or use an own-account transfer.")
            return False

        locked_accounts = list(
            BankAccount.objects.select_for_update()
            .filter(pk__in=[from_account.pk, to_account.pk])
            .order_by("pk")
        )
        locked_by_id = {account.pk: account for account in locked_accounts}
        from_account = locked_by_id.get(from_account.pk)
        to_account = locked_by_id.get(to_account.pk)
        if not from_account or not to_account or from_account.status != "active" or to_account.status != "active":
            messages.error(request, "One of the accounts is unavailable.")
            return False
        if from_account.balance < amount or from_account.available < amount:
            messages.error(request, "Insufficient available balance for this transfer.")
            return False

        otp_record.is_used = True
        otp_record.save(update_fields=["is_used"])
        recipient_name = to_account.user.get_full_name() or to_account.user.email
        to_name = recipient_name
        from_account.balance -= amount
        from_account.available -= amount
        from_account.save()
        to_account.balance += amount
        to_account.available += amount
        to_account.save()
        Transaction.objects.create(
            account=from_account,
            name=f"Transfer to {to_name}",
            amount=-amount,
            counterparty_name=recipient_name,
            counterparty_account_name=to_account.name,
            counterparty_account_number=to_account.account_number,
            category="transfer",
        )
        Transaction.objects.create(
            account=to_account,
            name=f"Transfer from {from_account.name}",
            amount=amount,
            counterparty_name=from_account.user.get_full_name() or from_account.user.email,
            counterparty_account_name=from_account.name,
            counterparty_account_number=from_account.account_number,
            category="transfer",
        )
        Transfer.objects.create(
            from_account=from_account,
            to_name=to_name,
            to_bank="Offshore FinTech" if transfer_type == "internal" else "",
            to_account_number=to_account.account_number if transfer_type == "internal" else "",
            amount=amount,
            note=note,
            status="completed",
        )
        if transfer_type == "internal":
            Notification.objects.create(
                user=to_account.user,
                title="Funds Received",
                message=f"You received ${amount:,.2f} from {request.user.get_full_name() or request.user.email}.",
                notification_type="transaction",
            )
            from .email_utils import send_transfer_received_email

            if not send_transfer_received_email(
                recipient=to_account.user,
                sender=request.user,
                amount=amount,
                account=to_account,
                note=note,
            ):
                logger.warning(
                    "Payment credited but recipient email notification failed for %s",
                    to_account.user.email,
                )
    else:
        from_account = BankAccount.objects.select_for_update().get(
            pk=from_account.pk, user=request.user, status="active"
        )
        if from_account.balance < amount or from_account.available < amount:
            messages.error(request, "Insufficient available balance for this transfer.")
            return False
        otp_record.is_used = True
        otp_record.save(update_fields=["is_used"])
        from_account.balance -= amount
        from_account.available -= amount
        from_account.save(update_fields=["balance", "available"])
        Transaction.objects.create(
            account=from_account,
            name=f"Transfer to {to_name}",
            amount=-amount,
            counterparty_name=to_name,
            counterparty_account_number=to_acc_num,
            category="transfer",
        )
        Transfer.objects.create(
            from_account=from_account,
            to_name=to_name,
            to_bank=to_bank,
            to_account_number=to_acc_num,
            amount=amount,
            note=note,
            status="completed",
        )

    Notification.objects.create(
        user=request.user,
        title="Transfer Completed",
        message=f"Your transfer of ${amount:,.2f} to {to_name} was verified and completed.",
        notification_type="transaction",
    )

    request.session["transfer_success"] = {
        "amount": str(amount),
        "to_name": to_name,
        "to_bank": to_bank,
        "to_acc_num": to_acc_num,
        "from_account": from_account.name,
        "transfer_type": transfer_type,
        "reference": f"TRX-{timezone.now():%Y%m%d%H%M%S}-{request.user.id}",
        "completed_at": timezone.now().strftime("%B %d, %Y, %I:%M %p"),
    }
    request.session.pop("pending_otp_id", None)
    request.session.pop("webauthn_assertion_challenge", None)
    if verification_method:
        messages.success(request, f"✅ {verification_method} verified! Transfer completed.")
    return True


@json_auth_required
@login_required
def passkey_registration_begin_view(request):
    """Create a short-lived WebAuthn registration challenge for this user."""
    if request.method != "GET":
        return JsonResponse({"success": False, "error": "Method not allowed."}, status=405)
    challenge = secrets.token_bytes(32)
    options = generate_registration_options(
        rp_id=_webauthn_rp_id(request),
        rp_name="Offshore FinTech",
        user_name=request.user.email,
        user_id=str(request.user.id).encode("utf-8"),
        user_display_name=request.user.display_name or request.user.email,
        challenge=challenge,
        timeout=60000,
        authenticator_selection=AuthenticatorSelectionCriteria(
            # Require a discoverable credential so a customer can sign in
            # from the public login page without first entering an email address.
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
    )
    request.session["webauthn_registration_challenge"] = bytes_to_base64url(challenge)
    request.session["webauthn_registration_challenge_expires_at"] = (timezone.now() + timedelta(minutes=2)).timestamp()
    return JsonResponse({"success": True, "options": json.loads(options_to_json(options))})


@json_auth_required
@json_auth_required
def passkey_registration_complete_view(request):
    """Verify a WebAuthn registration response and store the passkey."""
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "Method not allowed."}, status=405)

    challenge = request.session.get("webauthn_registration_challenge")
    expires_at = request.session.get("webauthn_registration_challenge_expires_at", 0)
    request.session.pop("webauthn_registration_challenge", None)
    request.session.pop("webauthn_registration_challenge_expires_at", None)
    if not challenge or timezone.now().timestamp() > expires_at:
        return JsonResponse({"success": False, "error": "Registration challenge expired. Please start again."}, status=400)

    payload = _load_json_body(request)
    if not isinstance(payload, dict):
        return JsonResponse({"success": False, "error": "Invalid request payload."}, status=400)

    try:
        verified = verify_registration_response(
            credential=payload,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=_webauthn_rp_id(request),
            expected_origin=_webauthn_expected_origins(request),
            require_user_presence=True,
            require_user_verification=True,
        )
    except (ValueError, TypeError, KeyError) as exc:
        logger.warning("Passkey registration failed for %s: %s", request.user.email, exc)
        return JsonResponse({"success": False, "error": "Passkey registration failed. Please try again."}, status=400)
    except Exception:
        logger.exception("Unexpected passkey registration verification error for %s", request.user.email)
        return JsonResponse({"success": False, "error": "Passkey registration could not be verified. Please try again."}, status=400)

    credential_id = bytes_to_base64url(verified.credential_id).encode("ascii")
    public_key = bytes_to_base64url(verified.credential_public_key).encode("ascii")
    existing_passkey = Passkey.objects.filter(credential_id=credential_id).first()
    if existing_passkey and existing_passkey.user_id != request.user.id:
        return JsonResponse({"success": False, "error": "This passkey is already registered to another account."}, status=409)
    try:
        passkey, created = Passkey.objects.get_or_create(
            user=request.user,
            credential_id=credential_id,
            defaults={"public_key": public_key, "sign_count": int(verified.sign_count), "name": "Passkey"},
        )
    except Exception:
        logger.exception("Could not save passkey for %s", request.user.email)
        return JsonResponse({"success": False, "error": "This passkey could not be saved. Please try again."}, status=409)
    if not created:
        passkey.public_key = public_key
        passkey.sign_count = int(verified.sign_count)
        passkey.name = passkey.name or "Passkey"
        passkey.last_used_at = timezone.now()
        passkey.save(update_fields=["public_key", "sign_count", "name", "last_used_at"])
    else:
        passkey.last_used_at = timezone.now()
        passkey.save(update_fields=["last_used_at"])

    return JsonResponse({"success": True, "passkey_id": passkey.id, "created": created})


@json_auth_required
def transfer_passkey_assertion_begin_view(request):
    """Create a WebAuthn assertion challenge for the current pending transfer."""
    otp_id = request.session.get("pending_otp_id")
    if not otp_id:
        return JsonResponse({"success": False, "error": "No pending transfer to verify."}, status=400)

    try:
        otp_record = TransferOTP.objects.get(id=otp_id, user=request.user, is_used=False)
    except TransferOTP.DoesNotExist:
        return JsonResponse({"success": False, "error": "No pending transfer to verify."}, status=400)

    passkeys = list(Passkey.objects.filter(user=request.user).order_by("created_at"))
    if not passkeys:
        return JsonResponse({"success": False, "error": "No passkeys are registered for this account."}, status=400)

    challenge = secrets.token_bytes(32)
    request.session["webauthn_assertion_challenge"] = bytes_to_base64url(challenge)
    request.session["webauthn_assertion_challenge_expires_at"] = (timezone.now() + timedelta(minutes=2)).timestamp()
    request.session["webauthn_assertion_otp_id"] = otp_record.id
    allow_credentials = [
        PublicKeyCredentialDescriptor(
            id=_decode_passkey_value(passkey.credential_id),
            type=PublicKeyCredentialType.PUBLIC_KEY,
        )
        for passkey in passkeys
    ]
    options = generate_authentication_options(
        rp_id=_webauthn_rp_id(request),
        challenge=challenge,
        allow_credentials=allow_credentials,
        user_verification=UserVerificationRequirement.REQUIRED,
    )

    otp_record.transfer_data.setdefault("verification_method", "passkey")
    return JsonResponse({"success": True, "options": json.loads(options_to_json(options))})


@json_auth_required
def transfer_passkey_assertion_complete_view(request):
    """Verify a passkey assertion and complete the pending transfer."""
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "Method not allowed."}, status=405)

    otp_id = request.session.get("pending_otp_id")
    challenge = request.session.get("webauthn_assertion_challenge")
    expires_at = request.session.get("webauthn_assertion_challenge_expires_at", 0)
    challenge_otp_id = request.session.get("webauthn_assertion_otp_id")
    request.session.pop("webauthn_assertion_challenge", None)
    request.session.pop("webauthn_assertion_challenge_expires_at", None)
    request.session.pop("webauthn_assertion_otp_id", None)
    if not otp_id or not challenge or str(challenge_otp_id) != str(otp_id) or timezone.now().timestamp() > expires_at:
        return JsonResponse({"success": False, "error": "Transfer verification challenge expired. Start verification again."}, status=400)

    payload = _load_json_body(request)
    if not isinstance(payload, dict):
        return JsonResponse({"success": False, "error": "Invalid request payload."}, status=400)

    try:
        otp_record = TransferOTP.objects.get(id=otp_id, user=request.user, is_used=False)
    except TransferOTP.DoesNotExist:
        return JsonResponse({"success": False, "error": "Transfer verification record not found."}, status=400)

    credential_id = payload.get("id")
    if not credential_id:
        return JsonResponse({"success": False, "error": "No credential identifier supplied."}, status=400)

    if not isinstance(credential_id, str) or not credential_id:
        return JsonResponse({"success": False, "error": "No credential identifier supplied."}, status=400)
    try:
        credential_id_bytes = credential_id.encode("ascii")
    except UnicodeEncodeError:
        return JsonResponse({"success": False, "error": "Invalid credential identifier."}, status=400)
    passkey = Passkey.objects.filter(
        user=request.user,
        credential_id=credential_id_bytes,
    ).first()
    if not passkey:
        return JsonResponse({"success": False, "error": "That passkey is not registered to this account."}, status=400)

    try:
        verified = verify_authentication_response(
            credential=payload,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=_webauthn_rp_id(request),
            expected_origin=_webauthn_expected_origins(request),
            credential_public_key=_decode_passkey_value(passkey.public_key),
            credential_current_sign_count=passkey.sign_count,
            require_user_verification=True,
        )
    except (ValueError, TypeError, KeyError) as exc:
        logger.warning("Passkey assertion failed for user %s: %s", request.user.email, exc)
        return JsonResponse({"success": False, "error": "Passkey verification failed. Please try again."}, status=400)
    except Exception:
        logger.exception("Unexpected passkey assertion error for user %s", request.user.email)
        return JsonResponse({"success": False, "error": "Passkey verification could not be completed. Please try again."}, status=400)

    passkey.sign_count = verified.new_sign_count
    passkey.last_used_at = timezone.now()
    passkey.save(update_fields=["sign_count", "last_used_at"])
    request.session.pop("webauthn_assertion_challenge", None)

    if not _execute_verified_transfer(request, otp_record, "Passkey"):
        return JsonResponse({"success": False, "error": "Transfer could not be completed."}, status=400)

    return JsonResponse({"success": True, "redirect_url": reverse("transfer_success")})


@login_required
@block_if_blocked
def cards_view(request):
    cards = request.user.cards.all()
    if request.method == "POST":
        action = request.POST.get("action")
        card_id = request.POST.get("card_id")
        if action == "freeze" and card_id:
            card = get_object_or_404(Card, id=card_id, user=request.user)
            if card.status == "blocked":
                messages.error(request, "This card is blocked. Contact support for assistance.")
                return redirect("cards")
            card.status = "frozen" if card.status == "active" else "active"
            card.save(update_fields=["status"])
            status_text = "frozen" if card.status == "frozen" else "unfrozen"
            messages.success(request, f"Card {status_text} successfully.")
            Notification.objects.create(
                user=request.user,
                title=f"Card {status_text.title()}",
                message=f"Your {card.name} has been {status_text}.",
                notification_type="card",
            )
            return redirect("cards")
        if action == "fund_virtual_card":
            try:
                amount = Decimal(request.POST.get("amount", "").strip()).quantize(Decimal("0.01"))
            except (InvalidOperation, ValueError, AttributeError):
                amount = Decimal("0.00")
            reference = request.POST.get("funding_reference", "").strip()
            account_id = request.POST.get("account_id", "").strip()
            if not amount.is_finite() or amount <= 0 or amount > Decimal("1000000.00") or not reference or len(reference) > 100:
                messages.error(request, "Enter a valid funding amount and try again.")
                return redirect("cards")
            try:
                with db_transaction.atomic():
                    card = Card.objects.select_for_update().get(id=card_id, user=request.user)
                    if not card.name.lower().startswith("virtual "):
                        raise ValueError("Only virtual cards can be funded here.")
                    if card.status != "active":
                        raise ValueError("Frozen or blocked cards cannot be funded.")
                    account = BankAccount.objects.select_for_update().get(
                        id=account_id, user=request.user, status="active", currency="USD"
                    )
                    description = f"Virtual card funding reference: {reference}"
                    if account.transactions.filter(description=description).exists():
                        raise ValueError("This funding request has already been processed.")
                    if account.available < amount or account.balance < amount:
                        raise ValueError("Your selected account has insufficient available funds.")
                    account.balance -= amount
                    account.available -= amount
                    account.save(update_fields=["balance", "available"])
                    card.credit_limit += amount
                    card.save(update_fields=["credit_limit"])
                    posted_transaction = Transaction.objects.create(
                        account=account,
                        name=f"Funding {card.name} ending {card.number[-4:]}",
                        amount=-amount,
                        category="other",
                        description=description,
                    )
                    Notification.objects.create(
                        user=request.user,
                        title="Virtual card funded",
                        message=f"{amount:,.2f} USD was added to your {card.name} ending {card.number[-4:]}.",
                        notification_type="card",
                    )
                messages.success(request, f"{amount:,.2f} USD added to your virtual card successfully.")
            except (Card.DoesNotExist, BankAccount.DoesNotExist):
                messages.error(request, "The selected card or eligible USD account could not be found.")
            except ValueError as exc:
                messages.error(request, str(exc))
            return redirect("cards")
        if action in {"request_card", "generate_virtual_card"}:
            is_virtual = action == "generate_virtual_card"
            card_number = "".join(random.choices(string.digits, k=16))
            while Card.objects.filter(number=card_number).exists():
                card_number = "".join(random.choices(string.digits, k=16))
            expiry = (date.today().replace(year=date.today().year + 4)).strftime("%m/%y")
            requested_type = request.POST.get("card_type", "visa").lower()
            requested_color = request.POST.get("card_color", "blue").lower()
            if requested_type not in {"visa", "mastercard"}:
                requested_type = "visa"
            if requested_color not in {"blue", "gold", "black", "green"}:
                requested_color = "blue"
            if is_virtual:
                requested_type, requested_color = "visa", "purple"
            card_name = ("Virtual " if is_virtual else "") + requested_color.title() + " " + requested_type.title()
            card = Card.objects.create(
                user=request.user,
                name=card_name,
                number=card_number,
                expiry=expiry,
                card_type=requested_type,
                credit_limit=Decimal("0.00"),
                color=requested_color,
            )
            action_label = "virtual card generated" if is_virtual else "card request created"
            Notification.objects.create(
                user=request.user,
                title="Card Created",
                message=f"Your {card_name} was created successfully.",
                notification_type="card",
            )
            messages.success(request, f"{action_label.title()}. Your new card ends in {card.number[-4:]}.")
            return redirect("cards")
    eligible_funding_accounts = request.user.bank_accounts.filter(status="active", currency="USD").order_by("name")
    for card in cards:
        card.is_virtual = card.name.lower().startswith("virtual ")
        card.funding_reference = secrets.token_urlsafe(24) if card.is_virtual else ""
    context = {
        "cards": cards,
        "eligible_funding_accounts": eligible_funding_accounts,
    }
    return render(request, "banking/cards.html", context)


@login_required
@block_if_blocked
def bills_view(request):
    upcoming_bills = request.user.bills.filter(is_paid=False)
    paid_bills = request.user.bills.filter(is_paid=True)[:5]
    total_upcoming = upcoming_bills.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    auto_pay_count = upcoming_bills.filter(auto_pay=True).count()

    if request.method == "POST":
        action = request.POST.get("action")
        bill_id = request.POST.get("bill_id")

        if action == "pay" and bill_id:
            bill = get_object_or_404(Bill, id=bill_id, user=request.user)
            from_acc_id = request.POST.get("from_account")
            from_account = get_object_or_404(BankAccount, id=from_acc_id, user=request.user)
            if from_account.balance >= bill.amount:
                from_account.balance -= bill.amount
                from_account.available -= bill.amount
                from_account.save()
                bill.is_paid = True
                bill.save()
                Transaction.objects.create(
                    account=from_account, name=f"Bill Payment: {bill.name}", amount=-bill.amount, category="bills"
                )
                Notification.objects.create(
                    user=request.user,
                    title="Bill Paid",
                    message=f"${bill.amount} payment for {bill.name} was successful.",
                    notification_type="transaction",
                )
                messages.success(request, f"Payment of ${bill.amount} for {bill.name} successful!")
            else:
                messages.error(request, "Insufficient funds.")
            return redirect("bills")

        elif action == "add":
            name = request.POST.get("name", "")
            amount = request.POST.get("amount", "0")
            due_date = request.POST.get("due_date", "")
            category = request.POST.get("category", "other")
            auto_pay = request.POST.get("auto_pay") == "on"
            try:
                Bill.objects.create(
                    user=request.user,
                    name=name,
                    amount=Decimal(amount),
                    due_date=due_date,
                    category=category,
                    auto_pay=auto_pay,
                )
                messages.success(request, "Biller added successfully!")
            except (ValueError, InvalidOperation) as e:
                logger.warning(f"Invalid bill data from user {request.user.id}: {e}")
                messages.error(request, "Invalid amount or date format.")
            except Exception as e:
                logger.error(f"Failed to add biller for user {request.user.id}: {e}")
                messages.error(request, "Failed to add biller.")
            return redirect("bills")

    accounts = request.user.bank_accounts.filter(status="active")
    context = {
        "upcoming_bills": upcoming_bills,
        "paid_bills": paid_bills,
        "total_upcoming": total_upcoming,
        "auto_pay_count": auto_pay_count,
        "accounts": accounts,
    }
    return render(request, "banking/bills.html", context)


@login_required
def transaction_receipt_view(request, transaction_id):
    """Render a transaction receipt; the browser creates the downloadable PNG."""
    transaction = get_object_or_404(Transaction, id=transaction_id, account__user=request.user)
    return render(request, "banking/transaction_receipt.html", {"transaction": transaction})


@login_required
def history_view(request):
    all_transactions = Transaction.objects.filter(account__user=request.user).select_related("account")

    category_filter = request.GET.get("category", "")
    account_filter = request.GET.get("account", "")
    date_from = request.GET.get("date_from", "")
    date_to = request.GET.get("date_to", "")

    if category_filter:
        all_transactions = all_transactions.filter(category=category_filter)
    if account_filter:
        all_transactions = all_transactions.filter(account_id=account_filter)
    if date_from:
        all_transactions = all_transactions.filter(date__date__gte=date_from)
    if date_to:
        all_transactions = all_transactions.filter(date__date__lte=date_to)

    # CSV export
    if request.GET.get("export") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="transactions.csv"'
        writer = csv.writer(response)
        writer.writerow(["Date", "Description", "Category", "Account", "Amount"])
        for tx in all_transactions:
            writer.writerow(
                [
                    tx.date.strftime("%Y-%m-%d"),
                    tx.name,
                    tx.get_category_display(),
                    tx.account.name,
                    tx.amount,
                ]
            )
        return response

    accounts = request.user.bank_accounts.all()
    paginator = Paginator(all_transactions, 50)
    page_obj = paginator.get_page(request.GET.get("page"))
    incoming_total = all_transactions.filter(amount__gt=0).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    outgoing_total = abs(
        all_transactions.filter(amount__lt=0).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    )
    context = {
        "transactions": page_obj,
        "page_obj": page_obj,
        "categories": Transaction.CATEGORY_CHOICES,
        "category_filter": category_filter,
        "account_filter": account_filter,
        "date_from": date_from,
        "date_to": date_to,
        "accounts": accounts,
        "total_count": all_transactions.count(),
        "incoming_total": incoming_total,
        "outgoing_total": outgoing_total,
        "history_month": timezone.localtime().strftime("%b"),
    }
    return render(request, "banking/history.html", context)


@login_required
def settings_view(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "update_profile":
            user = request.user
            user.first_name = request.POST.get("first_name", "").strip()[:150]
            user.last_name = request.POST.get("last_name", "").strip()[:150]
            user.phone = request.POST.get("phone", "").strip()[:20]
            user.address = request.POST.get("address", "").strip()
            dob_text = request.POST.get("date_of_birth", "").strip()
            if dob_text:
                try:
                    parsed_dob = date.fromisoformat(dob_text)
                    if parsed_dob > date.today() or parsed_dob < date(1900, 1, 1):
                        raise ValueError("Date out of range")
                    user.date_of_birth = parsed_dob
                except ValueError:
                    messages.error(request, "Please enter a valid date of birth.")
                    return redirect("settings")
            else:
                user.date_of_birth = None
            if "profile_picture" in request.FILES:
                profile_pic = request.FILES["profile_picture"]
                if profile_pic.size > 5 * 1024 * 1024:
                    messages.error(request, "Profile photo must be 5 MB or smaller.")
                    return redirect("settings")
                if profile_pic.content_type not in {"image/jpeg", "image/png", "image/webp"}:
                    messages.error(request, "Upload a JPEG, PNG, or WebP photo.")
                    return redirect("settings")
                try:
                    from PIL import Image
                    img = Image.open(profile_pic)
                    img.verify()
                    profile_pic.seek(0)
                except Exception:
                    messages.error(request, "That file is not a valid image.")
                    return redirect("settings")
                if user.profile_picture:
                    user.profile_picture.delete(save=False)
                user.profile_picture = profile_pic
            user.save()
            messages.success(request, "Your profile changes have been saved.")
        elif action == "delete_profile_picture":
            if request.user.profile_picture:
                request.user.profile_picture.delete(save=True)
                messages.success(request, "Profile photo removed.")
            else:
                messages.info(request, "You do not have a profile photo.")
        elif action == "change_password":
            old_password = request.POST.get("old_password", "")
            new_password = request.POST.get("new_password", "")
            if not request.user.check_password(old_password):
                messages.error(request, "Current password is incorrect.")
            elif len(new_password) < 12:
                messages.error(request, "Use a new password of at least 12 characters.")
            else:
                request.user.set_password(new_password)
                request.user.save()
                Notification.objects.create(user=request.user, title="Password Changed",
                    message="Your account password was changed successfully.", notification_type="security")
                messages.success(request, "Password changed. Please sign in again.")
                return redirect("login")
        return redirect("settings")
    return render(request, "banking/settings.html", {"user": request.user})


@login_required
def admin_root_service_worker_view(request):
    """Serve a network-only worker scoped to the Django admin app."""
    script = """// Django Admin PWA worker: never cache private admin pages.
self.addEventListener('install', event => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET' || new URL(event.request.url).origin !== self.location.origin) return;
});
"""
    response = HttpResponse(script, content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/admin/"
    response["Cache-Control"] = "no-cache"
    return response


def admin_panel_service_worker_view(request):
    """Serve the admin-only PWA worker with its required root-level scope header."""
    script = """// Admin PWA worker: network-only, never cache private admin pages.
self.addEventListener('install', event => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));
self.addEventListener('fetch', event => {
  if (event.request.method !== 'GET' || new URL(event.request.url).origin !== self.location.origin) return;
});
"""
    response = HttpResponse(script, content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/admin/"
    response["Cache-Control"] = "no-cache"
    return response


def admin_panel_view(request):
    if not request.user.is_authenticated or not (request.user.is_staff or request.user.is_superuser or getattr(request.user, "role", "") == "admin"):
        messages.error(request, "Access denied. Please use the admin login.")
        return redirect("admin_app_login")

    # Handle FakeAccount CRUD actions inline in the admin panel
    if request.method == "POST":
        action = request.POST.get("action")

        if action == "admin_create_user":
            email = request.POST.get("email", "").strip().lower()
            first_name = request.POST.get("first_name", "").strip()[:150]
            last_name = request.POST.get("last_name", "").strip()[:150]
            phone = request.POST.get("phone", "").strip()[:20]
            initial_password = request.POST.get("initial_password", "")
            if not email or not first_name or not last_name or len(initial_password) < 12:
                messages.error(request, "Enter email, full name, and an initial password of at least 12 characters.")
                return redirect("admin_panel")
            if CustomUser.objects.filter(email__iexact=email).exists():
                messages.error(request, "That email already belongs to an account.")
                return redirect("admin_panel")
            with db_transaction.atomic():
                account_number = generate_unique_account_number()
                user = CustomUser.objects.create_user(
                    username=email, email=email, first_name=first_name, last_name=last_name,
                    phone=phone, account_number=account_number, password=initial_password,
                    is_active=False, email_verified=False, is_verified=False, role="user",
                )
                token = secrets.token_urlsafe(32)
                EmailVerificationToken.objects.create(
                    user=user, token=token, expires_at=timezone.now() + timedelta(hours=24)
                )
            verify_link = request.build_absolute_uri(f"/verify-email/{token}/")
            from .email_utils import send_verification_email
            try:
                send_verification_email(user, verify_link)
                messages.success(request, f"User record created for {email}. It stays inactive until email verification; the bank account is provisioned with zero balance after verification.")
            except Exception:
                logger.exception("Admin-created user verification email failed for %s", email)
                messages.warning(request, "User record created but verification email failed to send. It remains inactive until email verification.")
            return redirect("admin_panel")

        if action in {"add_fake_account", "generate_fake_accounts"}:
            messages.error(request, "Fake account creation is disabled. Recipient accounts must belong to real registered users.")
            return redirect("admin_panel")

        elif action == "delete_fake_account":
            fa_id = request.POST.get("fa_id")
            fa = get_object_or_404(FakeAccount, id=fa_id)
            name = str(fa)
            fa.delete()
            messages.success(request, f'"{name}" removed from directory.')
            return redirect("admin_panel")

        elif action == "toggle_fake_account":
            fa_id = request.POST.get("fa_id")
            fa = get_object_or_404(FakeAccount, id=fa_id)
            fa.is_active = not fa.is_active
            fa.save()
            state = "activated" if fa.is_active else "deactivated"
            messages.success(request, f"Account {fa.account_number} {state}.")
            return redirect("admin_panel")

        elif action == "edit_fake_account":
            fa_id = request.POST.get("fa_id")
            fa = get_object_or_404(FakeAccount, id=fa_id)
            new_account_number = request.POST.get("account_number", "").strip()
            new_account_name = request.POST.get("account_name", "").strip()
            new_bank_name = request.POST.get("bank_name", "").strip()
            if new_account_number and new_account_name:
                # Check for duplicate account number (excluding current)
                if FakeAccount.objects.filter(account_number=new_account_number).exclude(id=fa_id).exists():
                    messages.error(request, f"Account number {new_account_number} already exists.")
                else:
                    fa.account_number = new_account_number
                    fa.account_name = new_account_name
                    fa.bank_name = new_bank_name or fa.bank_name
                    fa.save()
                    messages.success(request, f'Account "{new_account_name}" updated successfully.')
            else:
                messages.error(request, "Account number and name are required.")
            return redirect("admin_panel")

        # User Management Actions
        elif action == "toggle_user_status":
            user_id = request.POST.get("user_id")
            user = get_object_or_404(CustomUser, id=user_id)
            user.is_active = not user.is_active
            user.save()
            state = "activated" if user.is_active else "deactivated"
            messages.success(request, f"User {user.email} {state}.")
            return redirect("admin_panel")

        elif action == "toggle_block_status":
            user_id = request.POST.get("user_id")
            user = get_object_or_404(CustomUser, id=user_id)
            user.is_blocked = not user.is_blocked
            user.save()
            state = "blocked" if user.is_blocked else "unblocked"
            messages.success(request, f"User {user.email} has been {state}.")
            return redirect("admin_panel")

        elif action == "edit_user":
            user_id = request.POST.get("user_id")
            user = get_object_or_404(CustomUser, id=user_id)
            previous_account_number = user.account_number
            user.first_name = request.POST.get("first_name", user.first_name)
            user.last_name = request.POST.get("last_name", user.last_name)
            user.phone = request.POST.get("phone", user.phone)
            user.address = request.POST.get("address", user.address)
            new_account_number = request.POST.get("account_number", "").strip()
            if new_account_number:
                account_conflict = (
                    CustomUser.objects.filter(account_number=new_account_number)
                    .exclude(id=user.id)
                    .exists()
                    or BankAccount.objects.filter(account_number=new_account_number)
                    .exclude(user=user)
                    .exists()
                )
                if account_conflict:
                    messages.error(request, f"Account number {new_account_number} is already assigned.")
                    return redirect("admin_panel")
                user.account_number = new_account_number
            # Validate credit score (must be 300-850)
            try:
                credit_score = int(request.POST.get("credit_score", user.credit_score))
                if credit_score < 300:
                    credit_score = 300
                elif credit_score > 850:
                    credit_score = 850
                user.credit_score = credit_score
            except (ValueError, TypeError):
                messages.warning(request, "Invalid credit score provided, keeping existing value.")
            requested_verified = request.POST.get("is_verified") == "on"
            verification_changed = requested_verified != user.is_verified
            if requested_verified and not user.is_verified:
                submitted_types = set(user.kyc_documents.values_list("document_type", flat=True))
                missing_types = set(REQUIRED_KYC_DOCUMENT_TYPES) - submitted_types
                if missing_types:
                    messages.error(request, "Verification requires all five KYC documents. Review the user's KYC first.")
                    return redirect("admin_panel")
                reviewed_at = timezone.now()
                user.is_verified = True
                user.kyc_status = "verified"
                user.kyc_verified_at = reviewed_at
                user.kyc_documents.update(status="approved", reviewed_at=reviewed_at, reviewed_by=request.user, rejection_reason="")
            elif not requested_verified and user.is_verified:
                user.is_verified = False
                user.kyc_status = "under_review" if user.kyc_documents.exists() else "not_started"
                user.kyc_verified_at = None
                user.kyc_documents.update(status="pending", reviewed_at=None, reviewed_by=None, rejection_reason="")
            user.save()
            if new_account_number:
                user.bank_accounts.filter(account_number=previous_account_number).update(
                    account_number=new_account_number
                )
            if verification_changed:
                notice_title = "Identity Verification Approved" if requested_verified else "Verification Status Updated"
                notice_message = "Your identity verification has been approved by an administrator." if requested_verified else "Your verification status has been changed. Contact support if you need help."
                Notification.objects.create(user=user, title=notice_title, message=notice_message, notification_type="system")
            messages.success(request, f"User {user.email} updated successfully.")
            return redirect("admin_panel")

        elif action == "adjust_balance":
            account_id = request.POST.get("account_id")
            new_balance_str = request.POST.get("new_balance", "0")
            try:
                new_balance = Decimal(new_balance_str)
                if not new_balance.is_finite() or new_balance < 0:
                    messages.error(request, "Enter a valid non-negative balance.")
                    return redirect("admin_panel")
                with db_transaction.atomic():
                    account = get_object_or_404(
                        BankAccount.objects.select_for_update(), id=account_id
                    )
                    old_balance = account.balance
                    delta = new_balance - old_balance
                    new_available = account.available + delta
                    if new_available < 0:
                        messages.error(
                            request,
                            "The new balance cannot be lower than funds currently on hold.",
                        )
                        return redirect("admin_panel")
                    account.balance = new_balance
                    account.available = new_available
                    account.save(update_fields=["balance", "available"])
                    Transaction.objects.create(
                        account=account,
                        name="Admin Balance Adjustment",
                        amount=delta,
                        category="admin",
                        description=f"Balance adjusted by admin from {old_balance} to {new_balance}",
                    )
                messages.success(request, f"Balance updated for account {account.account_number}.")
            except (TypeError, ValueError, InvalidOperation):
                messages.error(request, "Invalid balance amount provided.")
            return redirect("admin_panel")

        elif action == "send_admin_funds":
            account_number = request.POST.get("recipient_account_number", "").strip()
            amount_str = request.POST.get("amount", "0")
            note = request.POST.get("note", "").strip()
            sender_name = request.POST.get("sender_name", "").strip()[:120] or request.user.display_name
            try:
                amount = Decimal(amount_str)
                if not amount.is_finite() or amount <= 0:
                    messages.error(request, "Amount must be greater than zero.")
                    return redirect("admin_panel")
                matched_account = _find_internal_recipient(account_number)
                if not matched_account:
                    messages.error(request, "No active user account matches that account number.")
                    return redirect("admin_panel")

                with db_transaction.atomic():
                    recipient_account = (
                        BankAccount.objects.select_for_update()
                        .select_related("user")
                        .get(pk=matched_account.pk)
                    )
                    recipient_account.balance += amount
                    recipient_account.available += amount
                    recipient_account.save(update_fields=["balance", "available"])
                    Transaction.objects.create(
                        account=recipient_account,
                        name=f"Credit from {sender_name}",
                        amount=amount,
                        category="admin",
                        description=note or f"Virtual credit issued by administrator {request.user.display_name}.",
                    )
                    Notification.objects.create(
                        user=recipient_account.user,
                        title="Funds Added by Administrator",
                        message=(
                            f"{recipient_account.currency_symbol}{amount:,.2f} was added to your "
                            f"{recipient_account.name} account. Sender: {sender_name}."
                        ),
                        notification_type="transaction",
                    )
                messages.success(
                    request,
                    f"{recipient_account.currency_symbol}{amount:,.2f} sent to "
                    f"{recipient_account.user.display_name} ({recipient_account.account_number}).",
                )
            except (TypeError, ValueError, InvalidOperation):
                messages.error(request, "Enter a valid amount.")
            except BankAccount.DoesNotExist:
                messages.error(request, "The recipient account is no longer available.")
            return redirect("admin_panel")

        elif action == "add_transaction":
            account_id = request.POST.get("account_id")
            tx_name = request.POST.get("tx_name", "").strip()
            tx_amount_str = request.POST.get("tx_amount", "0")
            tx_type = request.POST.get("tx_type", "credit")
            tx_category = request.POST.get("tx_category", "admin")
            tx_description = request.POST.get("tx_description", "").strip()
            try:
                amount = Decimal(tx_amount_str)
                if not amount.is_finite() or amount <= 0:
                    messages.error(request, "Enter an amount greater than zero.")
                    return redirect("admin_panel")
                if tx_type not in {"credit", "debit"}:
                    messages.error(request, "Select a valid transaction type.")
                    return redirect("admin_panel")

                with db_transaction.atomic():
                    account = get_object_or_404(
                        BankAccount.objects.select_for_update(), id=account_id
                    )
                    signed_amount = amount if tx_type == "credit" else -amount
                    if signed_amount < 0 and amount > account.available:
                        messages.error(request, "Debit exceeds the account's available balance.")
                        return redirect("admin_panel")
                    posted_transactions.append(posted_transaction)
                    account.balance += signed_amount
                    account.available += signed_amount
                    account.save(update_fields=["balance", "available"])
                    Transaction.objects.create(
                        account=account,
                        name=tx_name or ("Admin Credit" if tx_type == "credit" else "Admin Debit"),
                        amount=signed_amount,
                        category=tx_category,
                        description=tx_description,
                    )
                sign = "+" if signed_amount > 0 else "-"
                messages.success(
                    request,
                    f"Transaction {sign}${amount:,.2f} added to {account.name}.",
                )
            except (TypeError, ValueError, InvalidOperation):
                messages.error(request, "Enter a valid transaction amount.")
            return redirect("admin_panel")

        elif action == "toggle_verify_status":
            user_id = request.POST.get("user_id")
            user = get_object_or_404(CustomUser, id=user_id)
            if user.is_verified:
                user.is_verified = False
                if user.kyc_status == "verified":
                    user.kyc_status = "rejected"
                user.save(update_fields=["is_verified", "kyc_status"])
                messages.success(request, f"User {user.email} has been unverified.")
            else:
                submitted_types = set(user.kyc_documents.values_list("document_type", flat=True))
                missing_types = set(REQUIRED_KYC_DOCUMENT_TYPES) - submitted_types
                if missing_types:
                    messages.error(
                        request,
                        "KYC cannot be approved until all required documents have been submitted.",
                    )
                    return redirect("admin_panel")
                reviewed_at = timezone.now()
                user.kyc_status = "verified"
                user.kyc_verified_at = reviewed_at
                user.is_verified = True
                user.save(update_fields=["kyc_status", "kyc_verified_at", "is_verified"])
                user.kyc_documents.update(
                    status="approved",
                    reviewed_at=reviewed_at,
                    reviewed_by=request.user,
                    rejection_reason="",
                )
                messages.success(request, f"User {user.email} has been verified.")
            return redirect("admin_panel")

        elif action == "generate_fake_accounts":
            messages.error(request, "Fake account generation is disabled.")
            return redirect("admin_panel")

        elif action == "provision_verified_crypto_wallets":
            service_url = os.environ.get("TATUM_WALLET_SERVICE_URL", "").rstrip("/")
            service_token = os.environ.get("TATUM_WALLET_SERVICE_TOKEN", "")
            if not service_url or not service_token:
                messages.error(request, "Tatum wallet service URL/token is not configured.")
                return redirect("admin_panel")
            payload = json.dumps({"limit": 3}).encode("utf-8")
            wallet_request = urllib.request.Request(
                f"{service_url}/internal/wallets/provision-verified",
                data=payload,
                headers={"Content-Type": "application/json", "x-internal-token": service_token},
                method="POST",
            )
            try:
                with urllib.request.urlopen(wallet_request, timeout=180) as response:
                    result = json.loads(response.read().decode("utf-8"))
                messages.success(
                    request,
                    f"Wallet batch finished: {result.get('ready', 0)} ready, "
                    f"{result.get('failed', 0)} failed, {result.get('remaining', 0)} still awaiting provisioning. "
                    "Use the button again until none remain.",
                )
                for item in result.get("results", []):
                    if item.get("status") == "failed":
                        logger.error("Tatum wallet provisioning failed for user_id=%s: %s", item.get("userId"), item.get("error"))
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as exc:
                logger.exception("Tatum verified-wallet batch request failed")
                messages.error(request, f"Wallet batch could not be completed. Check the Tatum service logs. ({type(exc).__name__})")
            return redirect("admin_panel")

        elif action == "add_crypto":
            user_id = request.POST.get("user_id", "").strip()
            currency = request.POST.get("crypto_currency", "").upper()
            amount_text = request.POST.get("crypto_amount", "").strip()
            reference = request.POST.get("crypto_reference", "").strip()
            note = request.POST.get("crypto_note", "").strip()
            try:
                amount = Decimal(amount_text)
                if not amount.is_finite() or amount <= 0 or amount != amount.quantize(Decimal("0.00000001")):
                    raise InvalidOperation
                if currency not in {"USDT", "BTC"}:
                    raise ValueError("Choose USDT or BTC.")
                if not reference or len(reference) < 8 or len(reference) > 100:
                    raise ValueError("Enter the genuine deposit/settlement reference (8-100 characters).")
                with db_transaction.atomic():
                    if CryptoTransaction.objects.filter(tx_hash=reference).exists():
                        raise ValueError("That crypto transaction reference has already been used.")
                    customer = CustomUser.objects.filter(
                        id=user_id, role="user", is_staff=False, is_superuser=False, is_active=True
                    ).first()
                    if customer is None:
                        raise ValueError("Select an active customer account.")
                    wallet, _ = CryptoWallet.objects.get_or_create(
                        user=customer, currency=currency, defaults={"balance": Decimal("0")}
                    )
                    wallet = CryptoWallet.objects.select_for_update().get(pk=wallet.pk)
                    wallet.balance += amount
                    wallet.save(update_fields=["balance", "updated_at"])
                    CryptoTransaction.objects.create(
                        wallet=wallet, transaction_type="deposit", amount=amount,
                        tx_hash=reference,
                        note=(f"Admin-recorded confirmed deposit by {request.user.email}. "
                              f"{note}".strip()),
                    )
                    Notification.objects.create(
                        user=customer, title=f"{currency} deposit credited",
                        message=f"{amount} {currency} was credited after deposit confirmation. Reference: {reference}.",
                        notification_type="transaction",
                    )
                messages.success(request, f"{amount} {currency} credited to {customer.email}.")
            except (TypeError, ValueError, InvalidOperation) as exc:
                logger.warning("Admin crypto credit rejected for user_id=%s currency=%s: %s", user_id, currency, exc)
                messages.error(request, f"Crypto credit not posted: {exc}")
            except Exception:
                logger.exception("Unexpected admin crypto credit failure for user_id=%s currency=%s", user_id, currency)
                messages.error(request, "Crypto credit failed because of a server error. Check the application logs.")
            return redirect("/admin/?tab=crypto")

        elif action == "adjust_crypto":
            messages.error(
                request,
                "Direct balance replacement is disabled. Use Add Crypto with a verified, unique deposit reference so the ledger stays auditable.",
            )
            return redirect("admin_panel")

    users = (
        CustomUser.objects.filter(role="user", is_staff=False, is_superuser=False)
        .prefetch_related("bank_accounts", "crypto_wallets", "kyc_documents")
        .order_by("-date_joined", "-id")
    )
    kyc_ready_user_ids = set(
        users.filter(kyc_documents__isnull=False).values_list("id", flat=True).distinct()
    )
    total_users = users.count()
    total_accounts = BankAccount.objects.count()
    total_transactions = Transaction.objects.count()
    total_deposits = (
        DepositRequest.objects.filter(status="approved").aggregate(total=Sum("amount"))["total"]
        or Decimal("0")
    )
    total_loans = Loan.objects.filter(status="active").count()
    total_loan_amount = Loan.objects.filter(status="active").aggregate(total=Sum("outstanding_balance"))["total"] or 0
    fake_accounts = FakeAccount.objects.select_related("created_by").order_by("account_name")
    all_accounts = BankAccount.objects.select_related("user").order_by("user__first_name", "name")
    recent_transactions = Transaction.objects.select_related("account__user").order_by("-date")[:20]

    # Crypto totals
    total_usdt = CryptoWallet.objects.filter(currency="USDT").aggregate(total=Sum("balance"))["total"] or 0
    total_btc = CryptoWallet.objects.filter(currency="BTC").aggregate(total=Sum("balance"))["total"] or 0
    crypto_wallets = CryptoWallet.objects.select_related("user").order_by("-balance")

    # User status counts for quick overview
    unverified_count = users.filter(is_verified=False).count()
    verified_count = users.filter(is_verified=True).count()
    blocked_count = users.filter(is_blocked=True).count()
    inactive_count = users.filter(is_active=False).count()

    context = {
        "users": users,
        "total_users": total_users,
        "total_accounts": total_accounts,
        "total_transactions": total_transactions,
        "total_deposits": total_deposits,
        "total_loans": total_loans,
        "total_loan_amount": total_loan_amount,
        "fake_accounts": fake_accounts,
        "fake_accounts_count": fake_accounts.count(),
        "all_accounts": all_accounts,
        "recent_transactions": recent_transactions,
        "transaction_categories": Transaction.CATEGORY_CHOICES,
        "unverified_count": unverified_count,
        "verified_count": verified_count,
        "blocked_count": blocked_count,
        "inactive_count": inactive_count,
        "total_usdt": total_usdt,
        "total_btc": total_btc,
        "crypto_wallets": crypto_wallets,
        "kyc_ready_user_ids": kyc_ready_user_ids,
    }
    return render(request, "banking/admin_panel.html", context)


@login_required
def admin_bulk_transactions_view(request):
    """Post new transactions or import dated historical statement records."""
    if not (request.user.is_staff or request.user.is_superuser or getattr(request.user, "role", "") == "admin"):
        messages.error(request, "Administrator access required.")
        return redirect("admin_app_login")

    accounts = BankAccount.objects.select_related("user").filter(
        status="active", user__role="user", user__is_staff=False, user__is_superuser=False
    ).order_by("user__email", "name")

    if request.method == "POST":
        action = request.POST.get("action", "post_new")
        if action == "historical_preview":
            account_id = request.POST.get("historical_account_id", "").strip()
            pasted_csv = request.POST.get("history_csv", "").strip()
            if not account_id or not pasted_csv:
                messages.error(request, "Select a customer account and paste genuine statement rows into the text box.")
                return redirect("admin_bulk_transactions")
            if len(pasted_csv) > 1_000_000:
                messages.error(request, "The pasted statement is too large. Split it into smaller batches.")
                return redirect("admin_bulk_transactions")
            try:
                reader = csv.DictReader(pasted_csv.splitlines())
                source_rows = list(reader)

                aliases = {
                    "date": ("date", "transaction_date", "posted_date"),
                    "amount": ("amount", "value"),
                    "direction": ("direction", "type", "debit_credit"),
                    "category": ("category",),
                    "description": ("description", "name", "narration"),
                    "reference": ("reference", "transaction_reference", "payment_reference", "ref"),
                    "counterparty": ("counterparty", "counterparty_name", "merchant", "recipient", "sender"),
                }
                def get_value(row, field):
                    for alias in aliases[field]:
                        if alias in row and row[alias] not in (None, ""):
                            return row[alias]
                    return ""

                if not source_rows or len(source_rows) not in {200, 350}:
                    raise ValueError("Historical imports must contain exactly 200 or 350 data rows (excluding the header).")
                parsed, seen_refs = [], set()
                allowed_categories = dict(Transaction.CATEGORY_CHOICES)
                today = timezone.localdate()
                age_limit = timedelta(days=731 if len(source_rows) == 200 else 1826)
                for number, raw in enumerate(source_rows, 1):
                    row = {str(key or "").strip().lower(): value for key, value in raw.items()}
                    date_value = get_value(row, "date")
                    if isinstance(date_value, datetime):
                        transaction_date = date_value
                    elif isinstance(date_value, date):
                        transaction_date = datetime.combine(date_value, datetime.min.time())
                    else:
                        transaction_date = datetime.fromisoformat(str(date_value).strip().replace("Z", "+00:00"))
                    if timezone.is_naive(transaction_date):
                        transaction_date = timezone.make_aware(transaction_date, timezone.get_current_timezone())
                    if transaction_date.date() > today or transaction_date.date() < today - age_limit:
                        raise ValueError(f"Row {number}: date is outside the allowed historical window for this batch.")
                    amount = Decimal(str(get_value(row, "amount"))).copy_abs()
                    direction = str(get_value(row, "direction")).strip().lower()
                    if direction in {"dr", "withdrawal", "debit"}:
                        direction = "debit"
                    elif direction in {"cr", "deposit", "credit"}:
                        direction = "credit"
                    category = str(get_value(row, "category")).strip().lower()
                    description = str(get_value(row, "description")).strip()[:200]
                    reference = str(get_value(row, "reference")).strip()
                    counterparty = str(get_value(row, "counterparty")).strip()[:200]
                    if amount <= 0 or direction not in {"debit", "credit"}:
                        raise ValueError(f"Row {number}: amount must be positive and direction must be debit or credit.")
                    if category not in allowed_categories or not description or len(reference) < 4:
                        raise ValueError(f"Row {number}: valid category, description and genuine reference are required.")
                    if reference.casefold() in seen_refs:
                        raise ValueError(f"Row {number}: duplicate reference inside the uploaded file.")
                    seen_refs.add(reference.casefold())
                    parsed.append({
                        "date": transaction_date.isoformat(),
                        "amount": str(amount),
                        "direction": direction,
                        "category": category,
                        "description": description,
                        "reference": reference,
                        "counterparty": counterparty,
                    })

                account = get_object_or_404(accounts, pk=account_id)
                # Keep only the validated import in the session until the admin confirms the preview.
                request.session["historical_import_preview"] = {
                    "account_id": account.id,
                    "account_label": f"{account.user.email} — {account.name}",
                    "rows": parsed,
                }
                return render(request, "banking/admin_bulk_transactions.html", {
                    "accounts": accounts,
                    "transactions": Transaction.objects.select_related("account", "account__user").order_by("-date")[:100],
                    "categories": Transaction.CATEGORY_CHOICES,
                    "historical_preview": parsed[:10],
                    "historical_count": len(parsed),
                    "historical_account_label": f"{account.user.email} — {account.name}",
                    "start_date": "",
                    "end_date": "",
                })
            except (ValueError, InvalidOperation, UnicodeDecodeError, StopIteration, KeyError) as exc:
                messages.error(request, f"Historical import rejected: {exc}")
                return redirect("admin_bulk_transactions")
            except Exception as exc:
                logger.exception("Historical transaction file import failed")
                messages.error(request, f"Could not read the pasted statement data: {exc}")
                return redirect("admin_bulk_transactions")

        if action == "confirm_historical":
            preview = request.session.get("historical_import_preview")
            if not preview or not preview.get("rows"):
                messages.error(request, "The historical import preview expired. Upload the file again.")
                return redirect("admin_bulk_transactions")
            try:
                imported_count = 0
                with db_transaction.atomic():
                    account = BankAccount.objects.select_for_update().select_related("user").get(
                        pk=preview["account_id"], status="active",
                        user__role="user", user__is_staff=False, user__is_superuser=False,
                    )
                    rows = preview["rows"]
                    if len(rows) not in {200, 350}:
                        raise ValueError("The historical import batch size is invalid.")
                    seen = set()
                    for index, row in enumerate(rows, 1):
                        reference = row["reference"].strip()
                        ref_key = reference.casefold()
                        if ref_key in seen or Transaction.objects.filter(
                            account=account,
                            description__icontains=f"Source reference: {reference}.",
                        ).exists():
                            raise ValueError(f"Duplicate or previously imported reference on row {index}.")
                        seen.add(ref_key)
                    for row in rows:
                        original_date = datetime.fromisoformat(row["date"])
                        amount = Decimal(row["amount"])
                        signed_amount = amount if row["direction"] == "credit" else -amount
                        Transaction.objects.create(
                            account=account,
                            name=row["description"],
                            amount=signed_amount,
                            category=row["category"],
                            date=original_date,
                            counterparty_name=row.get("counterparty", ""),
                            description=(
                                f"{row['description']}. HISTORICAL STATEMENT IMPORT — "
                                f"original source date retained; current account balance not changed. "
                                f"Source reference: {row['reference']}."
                            ),
                        )
                        imported_count += 1
                    Notification.objects.create(
                        user=account.user,
                        title="Historical statement imported",
                        message=f"{imported_count} historical statement entries were added to your transaction history. Your current account balance was not changed.",
                        notification_type="transaction",
                    )
                request.session.pop("historical_import_preview", None)
                messages.success(request, f"Imported {imported_count} dated historical statement entries. Current account balance was not changed.")
            except (BankAccount.DoesNotExist, ValueError, InvalidOperation) as exc:
                messages.error(request, f"Historical import was not completed: {exc}")
            return redirect("admin_bulk_transactions")

        account_id = request.POST.get("account_id", "").strip()
        try:
            batch_size = int(request.POST.get("batch_size", "100"))
        except (TypeError, ValueError):
            batch_size = 0
        if batch_size not in {100, 200}:
            messages.error(request, "Choose a batch size of 100 or 200.")
            return redirect("admin_bulk_transactions")

        amounts = request.POST.getlist("amount[]")
        directions = request.POST.getlist("direction[]")
        categories = request.POST.getlist("category[]")
        descriptions = request.POST.getlist("description[]")
        references = request.POST.getlist("reference[]")
        if not account_id or not all(len(values) == batch_size for values in
                                     [amounts, directions, categories, descriptions, references]):
            messages.error(request, "Select one customer account and provide all rows in the chosen batch.")
            return redirect("admin_bulk_transactions")

        rows, errors = [], []
        for index in range(batch_size):
            amount_raw, direction, category, description, reference = [
                values[index].strip() for values in
                [amounts, directions, categories, descriptions, references]
            ]
            try:
                amount = Decimal(amount_raw)
            except (InvalidOperation, ValueError):
                errors.append(f"Row {index + 1}: enter a valid amount.")
                continue
            if amount <= 0 or direction not in {"debit", "credit"}:
                errors.append(f"Row {index + 1}: amount must be positive and direction valid.")
                continue
            if category not in dict(Transaction.CATEGORY_CHOICES):
                errors.append(f"Row {index + 1}: choose a valid category.")
                continue
            if not description or len(description) > 200 or len(reference) < 4:
                errors.append(f"Row {index + 1}: description and genuine payment reference are required.")
                continue
            rows.append((amount, direction, category, description, reference))

        if errors:
            for error in errors[:10]:
                messages.error(request, error)
            if len(errors) > 10:
                messages.error(request, f"Plus {len(errors) - 10} other row error(s).")
            return redirect("admin_bulk_transactions")

        try:
            posted_transactions = []
            with db_transaction.atomic():
                account = BankAccount.objects.select_for_update().select_related("user").get(
                    pk=account_id, status="active",
                    user__role="user", user__is_staff=False, user__is_superuser=False,
                )
                seen_references = set()
                seen_fingerprints = set()
                normalized_rows = []
                for index, (amount, direction, category, description, reference) in enumerate(rows, 1):
                    normalized_reference = reference.casefold()
                    fingerprint = (amount, direction, category, description.casefold())
                    if normalized_reference in seen_references or fingerprint in seen_fingerprints:
                        raise ValueError(f"Duplicate payment reference or transaction details within this batch (row {index}).")
                    seen_references.add(normalized_reference)
                    seen_fingerprints.add(fingerprint)
                    if Transaction.objects.filter(account=account, description__icontains=f"Reference: {reference}.").exists():
                        raise ValueError(f"Payment reference on row {index} already exists for this account.")
                    normalized_rows.append((amount, direction, category, description, reference))

                total_debits = sum((row[0] for row in normalized_rows if row[1] == "debit"), Decimal("0.00"))
                total_credits = sum((row[0] for row in normalized_rows if row[1] == "credit"), Decimal("0.00"))
                if total_debits > account.available + total_credits:
                    raise ValueError("This batch would exceed the account's available funds.")

                posted_at = timezone.now()
                for amount, direction, category, description, reference in normalized_rows:
                    signed_amount = amount if direction == "credit" else -amount
                    if Transaction.objects.filter(account=account, amount=signed_amount, category=category,
                                                   name=description, date__date=posted_at.date()).exists():
                        raise ValueError(f"Possible duplicate on today's posting date: {description} / {amount}.")
                    posted_transaction = Transaction.objects.create(
                        account=account, name=description, amount=signed_amount, category=category, date=posted_at,
                        description=f"{description}. Manual admin posting by {request.user.email}. Posted at: {posted_at.isoformat()}. Reference: {reference}.",
                        counterparty_name="Manual transaction",
                    )
                    posted_transactions.append(posted_transaction)
                    account.balance += signed_amount
                    account.available += signed_amount
                if account.balance < 0 or account.available < 0:
                    raise ValueError("This batch would create a negative account balance.")
                account.save(update_fields=["balance", "available"])
                Notification.objects.create(
                    user=account.user, title="Bulk transaction receipt",
                    message=f"{len(posted_transactions)} transactions were posted to your {account.name} account. New available balance: {account.currency} {account.available:,.2f}.",
                    notification_type="transaction",
                )
            from .email_utils import send_bulk_transaction_receipt
            email_sent = send_bulk_transaction_receipt(account=account, transactions=posted_transactions,
                                                       posted_at=posted_at, admin_email=request.user.email)
            if email_sent:
                messages.success(request, f"{len(rows)} transactions posted and a receipt email sent to {account.user.email}.")
            else:
                messages.warning(request, f"{len(rows)} transactions posted. The in-app receipt is available, but the email could not be sent to {account.user.email}.")
        except (BankAccount.DoesNotExist, ValueError, InvalidOperation) as exc:
            messages.error(request, str(exc) or "The selected account is unavailable.")
        return redirect("admin_bulk_transactions")

    start_date = request.GET.get("start_date", "")
    end_date = request.GET.get("end_date", "")
    transactions = Transaction.objects.select_related("account", "account__user").order_by("-date")
    try:
        if start_date:
            transactions = transactions.filter(date__date__gte=date.fromisoformat(start_date))
        if end_date:
            transactions = transactions.filter(date__date__lte=date.fromisoformat(end_date))
    except ValueError:
        messages.error(request, "Use valid dates for the transaction filter.")
        transactions = Transaction.objects.none()
    return render(request, "banking/admin_bulk_transactions.html", {
        "accounts": accounts, "transactions": transactions[:100],
        "start_date": start_date, "end_date": end_date,
        "categories": Transaction.CATEGORY_CHOICES,
    })


def admin_records_view(request, record_type):
    """Paginated admin directories for real users, accounts and transactions."""
    if not (request.user.is_staff or request.user.is_superuser or getattr(request.user, "role", "") == "admin"):
        messages.error(request, "Administrator access required.")
        return redirect("admin_app_login")
    if record_type not in {"users", "accounts", "transactions", "unverified", "verified", "recent"}:
        return redirect("admin_panel")
    query = request.GET.get("q", "").strip()
    if record_type in {"users", "unverified", "verified", "recent"}:
        records = CustomUser.objects.filter(role="user", is_staff=False, is_superuser=False)
        if record_type == "unverified":
            records = records.filter(is_verified=False)
        elif record_type == "verified":
            records = records.filter(is_verified=True)
        if query:
            records = records.filter(Q(email__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(account_number__icontains=query))
        records = records.order_by("-date_joined", "-id")
    elif record_type == "accounts":
        records = BankAccount.objects.select_related("user")
        if query:
            records = records.filter(Q(user__email__icontains=query) | Q(account_number__icontains=query) | Q(user__first_name__icontains=query))
        records = records.order_by("-id")
    else:
        records = Transaction.objects.select_related("account__user")
        if query:
            records = records.filter(Q(account__user__email__icontains=query) | Q(name__icontains=query) | Q(account__account_number__icontains=query))
        records = records.order_by("-date")
    page_obj = Paginator(records, 30).get_page(request.GET.get("page"))
    return render(request, "banking/admin_records.html", {
        "record_type": record_type, "page_obj": page_obj, "query": query,
    })


@login_required
def admin_user_detail_view(request, user_id):
    """View and safely edit a customer's profile; KYC approval remains a separate review."""
    if not (request.user.is_staff or request.user.is_superuser or getattr(request.user, "role", "") == "admin"):
        messages.error(request, "Administrator access required.")
        return redirect("admin_app_login")
    user = get_object_or_404(CustomUser, id=user_id, role="user", is_staff=False, is_superuser=False)
    if request.method == "POST":
        user.first_name = request.POST.get("first_name", "").strip()[:150]
        user.last_name = request.POST.get("last_name", "").strip()[:150]
        user.phone = request.POST.get("phone", "").strip()[:20]
        user.address = request.POST.get("address", "").strip()
        user.save(update_fields=["first_name", "last_name", "phone", "address"])
        messages.success(request, "Customer profile updated.")
        return redirect("admin_user_detail", user_id=user.id)
    return render(request, "banking/admin_user_detail.html", {
        "customer": user,
        "accounts": user.bank_accounts.all(),
        "recent_transactions": Transaction.objects.filter(account__user=user).select_related("account").order_by("-date")[:20],
        "documents": user.kyc_documents.all(),
    })



# ─── NEW VIEWS ─────────────────────────────────────────────────────────────────


@login_required
@block_if_blocked
def loans_view(request):
    loans = request.user.loans.all()
    accounts = request.user.bank_accounts.filter(status="active")

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "apply":
            loan_type = request.POST.get("loan_type", "personal")
            amount_str = request.POST.get("amount", "0")
            term = int(request.POST.get("term_months", 36))
            purpose = request.POST.get("purpose", "")
            account_id = request.POST.get("account_id")
            try:
                amount = Decimal(amount_str)
                rate = Decimal("8.5")
                # Monthly payment calculation (simple amortization)
                monthly_rate = rate / 100 / 12
                n = term
                if monthly_rate > 0:
                    monthly = amount * monthly_rate * (1 + monthly_rate) ** n / ((1 + monthly_rate) ** n - 1)
                else:
                    monthly = amount / n
                account = get_object_or_404(BankAccount, id=account_id, user=request.user) if account_id else None
                loan = Loan.objects.create(
                    user=request.user,
                    loan_type=loan_type,
                    amount=amount,
                    outstanding_balance=amount,
                    interest_rate=rate,
                    term_months=term,
                    monthly_payment=monthly.quantize(Decimal("0.01")),
                    purpose=purpose,
                    disbursement_account=account,
                    status="pending",
                    next_payment_date=date.today() + timedelta(days=30),
                )
                Notification.objects.create(
                    user=request.user,
                    title="Loan Application Received",
                    message=f"Your {loan.get_loan_type_display()} application for ${amount:, .2f} is being processed.",
                    notification_type="loan",
                )
                from .email_utils import notify_admin_loan_application, send_loan_application_email

                notify_admin_loan_application(loan)
                send_loan_application_email(loan)
                messages.success(
                    request,
                    f"Loan application submitted for ${amount:,.2f}. "
                    "It will remain pending until an administrator reviews it.",
                )
            except Exception:
                logger.exception("Loan application failed during loan application")
                messages.error(request, "Loan application failed. Please try again.")
            return redirect("loans")

        elif action == "pay":
            loan_id = request.POST.get("loan_id")
            account_id = request.POST.get("from_account")
            pay_amount_str = request.POST.get("pay_amount", "0")
            try:
                loan = get_object_or_404(Loan, id=loan_id, user=request.user)
                from_account = get_object_or_404(BankAccount, id=account_id, user=request.user)
                pay_amount = Decimal(pay_amount_str)
                if loan.status != "active":
                    messages.error(request, "Only active loans can receive payments.")
                elif pay_amount <= 0:
                    messages.error(request, "Payment amount must be greater than zero.")
                elif pay_amount > loan.outstanding_balance:
                    messages.error(
                        request,
                        f"Payment cannot exceed the outstanding balance of ${loan.outstanding_balance:,.2f}.",
                    )
                elif from_account.available < pay_amount:
                    messages.error(request, "Insufficient available funds.")
                else:
                    from_account.balance -= pay_amount
                    from_account.available -= pay_amount
                    from_account.save()
                    loan.outstanding_balance = max(Decimal("0"), loan.outstanding_balance - pay_amount)
                    if loan.outstanding_balance == 0:
                        loan.status = "paid_off"
                    else:
                        loan.next_payment_date = date.today() + timedelta(days=30)
                    loan.save()
                    Transaction.objects.create(
                        account=from_account,
                        name=f"Loan Repayment: {loan.get_loan_type_display()}",
                        amount=-pay_amount,
                        category="bills",
                    )
                    from .email_utils import send_loan_payment_email

                    try:
                        send_loan_payment_email(loan, pay_amount)
                    except Exception:
                        logger.exception("Loan payment email failed for loan %s", loan.id)
                    messages.success(request, f"Loan payment of ${pay_amount:,.2f} processed.")
            except (ValueError, InvalidOperation) as e:
                logger.warning(f"Invalid loan payment amount from user {request.user.id}: {e}")
                messages.error(request, "Invalid payment amount.")
            except Exception as e:
                logger.error(f"Loan payment failed for user {request.user.id}: {e}")
                messages.error(request, "Payment failed.")
            return redirect("loans")

    context = {
        "loans": loans,
        "accounts": accounts,
        "active_loans": loans.filter(status="active"),
        "total_outstanding": loans.filter(status="active").aggregate(total=Sum("outstanding_balance"))["total"] or 0,
    }
    return render(request, "banking/loans.html", context)


@login_required
@block_if_blocked
def beneficiaries_view(request):
    beneficiaries = request.user.beneficiaries.all()

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "add":
            try:
                Beneficiary.objects.create(
                    user=request.user,
                    nickname=request.POST.get("nickname", ""),
                    full_name=request.POST.get("full_name", ""),
                    bank_name=request.POST.get("bank_name", ""),
                    account_number=request.POST.get("account_number", ""),
                    is_favorite=request.POST.get("is_favorite") == "on",
                )
                messages.success(request, "Beneficiary added successfully!")
            except Exception as e:
                logger.error(f"Failed to add beneficiary for user {request.user.id}: {e}")
                messages.error(request, "Failed to add beneficiary.")

        elif action == "delete":
            ben_id = request.POST.get("ben_id")
            ben = get_object_or_404(Beneficiary, id=ben_id, user=request.user)
            ben.delete()
            messages.success(request, "Beneficiary removed.")

        elif action == "toggle_favorite":
            ben_id = request.POST.get("ben_id")
            ben = get_object_or_404(Beneficiary, id=ben_id, user=request.user)
            ben.is_favorite = not ben.is_favorite
            ben.save()

        return redirect("beneficiaries")

    context = {"beneficiaries": beneficiaries}
    return render(request, "banking/beneficiaries.html", context)


@login_required
@block_if_blocked
def savings_goals_view(request):
    goals = request.user.savings_goals.all()
    accounts = request.user.bank_accounts.filter(status="active")

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "create":
            try:
                SavingsGoal.objects.create(
                    user=request.user,
                    name=request.POST.get("name", ""),
                    category=request.POST.get("category", "other"),
                    target_amount=Decimal(request.POST.get("target_amount", "0")),
                    current_amount=Decimal(request.POST.get("initial_amount", "0") or "0"),
                    deadline=request.POST.get("deadline") or None,
                )
                messages.success(request, "Savings goal created!")
            except (ValueError, InvalidOperation) as e:
                logger.warning(f"Invalid savings goal data from user {request.user.id}: {e}")
                messages.error(request, "Invalid amount format.")
            except Exception as e:
                logger.error(f"Failed to create savings goal for user {request.user.id}: {e}")
                messages.error(request, "Failed to create goal.")

        elif action == "add_funds":
            goal_id = request.POST.get("goal_id")
            account_id = request.POST.get("from_account")
            amount_str = request.POST.get("add_amount", "0")
            try:
                goal = get_object_or_404(SavingsGoal, id=goal_id, user=request.user)
                from_account = get_object_or_404(BankAccount, id=account_id, user=request.user)
                amount = Decimal(amount_str)
                if from_account.balance >= amount:
                    from_account.balance -= amount
                    from_account.available -= amount
                    from_account.save()
                    goal.current_amount += amount
                    if goal.current_amount >= goal.target_amount:
                        goal.is_achieved = True
                        messages.success(request, f'🎉 Congratulations! You reached your "{goal.name}" goal!')
                        Notification.objects.create(
                            user=request.user,
                            title="Savings Goal Achieved! 🎉",
                            message=f'You have reached your "{goal.name}" savings goal of ${goal.target_amount:, .2f}!',
                            notification_type="promotion",
                        )
                    else:
                        messages.success(request, f'${amount:, .2f} added to "{goal.name}".')
                    goal.save()
                    Transaction.objects.create(
                        account=from_account,
                        name=f"Savings Goal: {goal.name}",
                        amount=-amount,
                        category="transfer",
                    )
                else:
                    messages.error(request, "Insufficient funds.")
            except (ValueError, InvalidOperation) as e:
                logger.warning(f"Invalid add funds amount from user {request.user.id}: {e}")
                messages.error(request, "Invalid amount.")
            except Exception as e:
                logger.error(f"Failed to add funds to savings goal for user {request.user.id}: {e}")
                messages.error(request, "Failed to add funds.")

        elif action == "delete":
            goal_id = request.POST.get("goal_id")
            goal = get_object_or_404(SavingsGoal, id=goal_id, user=request.user)
            goal.delete()
            messages.success(request, "Savings goal deleted.")

        return redirect("savings_goals")

    total_saved = goals.aggregate(total=Sum("current_amount"))["total"] or Decimal("0")
    total_target = goals.aggregate(total=Sum("target_amount"))["total"] or Decimal("0")
    context = {
        "goals": goals,
        "accounts": accounts,
        "total_saved": total_saved,
        "total_target": total_target,
        "achieved_count": goals.filter(is_achieved=True).count(),
    }
    return render(request, "banking/savings_goals.html", context)


@login_required
def notifications_view(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "mark_read":
            notif_id = request.POST.get("notif_id")
            notif = get_object_or_404(Notification, id=notif_id, user=request.user)
            notif.is_read = True
            notif.save()
        elif action == "mark_all_read":
            request.user.notifications.filter(is_read=False).update(is_read=True)
            messages.success(request, "All notifications marked as read.")
        elif action == "delete":
            notif_id = request.POST.get("notif_id")
            notif = get_object_or_404(Notification, id=notif_id, user=request.user)
            notif.delete()
        return redirect("notifications")

    notifications = request.user.notifications.all()
    unread_count = notifications.filter(is_read=False).count()
    page_obj = Paginator(notifications, 50).get_page(request.GET.get("page"))
    context = {
        "notifications": page_obj,
        "page_obj": page_obj,
        "unread_count": unread_count,
        "notification_filters": [("all", "All"), ("transaction", "Transactions"), ("security", "Security"), ("loan", "Loans"), ("promotion", "Promotions")],
    }
    return render(request, "banking/notifications.html", context)


# ─── PASSWORD RESET ───────────────────────────────────────────────────────────


def forgot_password_view(request):
    """Request password reset - sends reset link via email."""
    if request.user.is_authenticated:
        return redirect("dashboard")

    reset_link = None
    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        try:
            user = CustomUser.objects.get(email=email)
            # Generate token
            import secrets

            token = secrets.token_urlsafe(32)
            expires_at = timezone.now() + timedelta(hours=24)

            # Invalidate old tokens
            PasswordResetToken.objects.filter(user=user).update(is_used=True)

            # Create new token
            PasswordResetToken.objects.create(
                user=user,
                token=token,
                expires_at=expires_at,
            )

            # Build reset link
            reset_link = request.build_absolute_uri(f"/reset-password/{token}/")

            # Send branded HTML email with a plain-text fallback.
            from django.conf import settings
            from django.core.mail import send_mail
            from django.template.loader import render_to_string
            from .email_utils import get_email_base_html

            try:
                plain_message = f"""You requested a password reset for your Offshore FinTech account.

Use this link to reset your password:

{reset_link}

This link will expire in 24 hours. If you did not request this, please ignore this email.

Best regards,
Offshore FinTech Security Team"""
                html_message = get_email_base_html(
                    render_to_string(
                        "emails/password_reset.html",
                        {"user": user, "reset_link": reset_link},
                    ),
                )
                send_mail(
                    subject="Offshore FinTech - Password Reset Request",
                    message=plain_message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                    html_message=html_message,
                    fail_silently=False,
                )
            except Exception as e:
                logger.error(f"Password reset email failed for {user.email}: {e}")
                messages.error(request, "We couldn't send the reset email right now. Please try again later.")
            else:
                messages.success(request, f"✅ Password reset link sent to {email}")
                reset_link = True
        except CustomUser.DoesNotExist:
            messages.error(request, "No account found with that email address.")

    return render(request, "banking/forgot_password.html", {"reset_link": reset_link})


def reset_password_view(request, token):
    """Reset password using token."""
    try:
        reset_token = PasswordResetToken.objects.get(token=token)
        if not reset_token.is_valid:
            messages.error(request, "This reset link has expired or already been used.")
            return redirect("forgot_password")
    except PasswordResetToken.DoesNotExist:
        messages.error(request, "Invalid reset link.")
        return redirect("forgot_password")

    if request.method == "POST":
        password1 = request.POST.get("password1", "")
        password2 = request.POST.get("password2", "")

        if password1 != password2:
            messages.error(request, "Passwords do not match.")
        elif len(password1) < 8:
            messages.error(request, "Password must be at least 8 characters.")
        else:
            user = reset_token.user
            user.set_password(password1)
            user.save()
            reset_token.is_used = True
            reset_token.save()

            Notification.objects.create(
                user=user,
                title="Password Changed",
                message="Your password was successfully reset.",
                notification_type="security",
            )

            messages.success(request, "✅ Password reset successful! You can now log in.")
            return redirect("login")

    return render(request, "banking/reset_password.html", {"token": token})


# ─── EMAIL VERIFICATION ───────────────────────────────────────────────────────


def verify_email_view(request, token):
    """Verify email using token."""
    try:
        verification = EmailVerificationToken.objects.get(token=token)
        if not verification.is_valid:
            messages.error(request, "This verification link has expired or already been used.")
            return redirect("login")

        if request.method != "POST":
            return render(
                request,
                "banking/verify_email_confirm.html",
                {"token": token, "email": verification.user.email},
            )

        user = verification.user
        user.email_verified = True
        user.is_active = True
        user.save()
        verification.is_used = True
        verification.save()

        BankAccount.objects.get_or_create(
            user=user,
            account_number=user.account_number,
            defaults={
                "name": "Main Checking",
                "account_type": "checking",
                "balance": Decimal("0.00"),
                "available": Decimal("0.00"),
                "interest_rate": Decimal("0.01"),
            },
        )

        # Notify administrators only after the email address has been proven.
        from .email_utils import notify_admin_new_registration

        try:
            notify_admin_new_registration(user)
        except Exception as e:
            logger.error(f"Failed to send admin notification for {user.email}: {e}")

        Notification.objects.create(
            user=user,
            title="Email Verified",
            message="Your email address has been successfully verified.",
            notification_type="system",
        )

        messages.success(request, "✅ Email verified successfully! You can now log in.")
    except EmailVerificationToken.DoesNotExist:
        messages.error(request, "Invalid verification link.")

    return redirect("login")


def resend_verification_view(request):
    """Resend email verification link."""
    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        try:
            user = CustomUser.objects.get(email=email)
            if user.email_verified:
                messages.info(request, "This email is already verified.")
            else:
                import secrets

                token = secrets.token_urlsafe(32)
                expires_at = timezone.now() + timedelta(hours=24)

                EmailVerificationToken.objects.filter(user=user).update(is_used=True)
                EmailVerificationToken.objects.create(
                    user=user,
                    token=token,
                    expires_at=expires_at,
                )

                verify_link = request.build_absolute_uri(f"/verify-email/{token}/")

                # Send verification email
                from .email_utils import send_verification_email

                try:
                    send_verification_email(user, verify_link)
                    messages.success(request, "✅ Verification email sent! Please check your inbox.")
                except Exception as e:
                    logger.error(f"Resend verification email failed for {user.email}: {e}")
                    messages.success(request, f"✅ Verification link: {verify_link}")
        except CustomUser.DoesNotExist:
            messages.error(request, "No account found with that email.")

    return render(request, "banking/resend_verification.html")


# ─── CRYPTO DASHBOARD ─────────────────────────────────────────────────────────

@login_required
def crypto_asset_view(request, currency):
    """Show a user's BTC/USDT ledger and support internal transfers only."""
    currency = currency.upper()
    if currency not in {"USDT", "BTC"}:
        messages.error(request, "That digital asset is not supported.")
        return redirect("crypto")

    wallet, _ = CryptoWallet.objects.get_or_create(
        user=request.user, currency=currency, defaults={"balance": Decimal("0")}
    )

    if request.method == "POST":
        recipient_email = request.POST.get("recipient_email", "").strip().lower()
        amount_text = request.POST.get("amount", "").strip()
        try:
            amount = Decimal(amount_text)
            if not amount.is_finite() or amount <= 0:
                raise InvalidOperation
            if amount != amount.quantize(Decimal("0.00000001")):
                raise InvalidOperation
        except (InvalidOperation, TypeError, ValueError):
            messages.error(request, "Enter a valid positive amount with no more than 8 decimal places.")
            return redirect("crypto_asset", currency=currency)

        if not recipient_email:
            messages.error(request, "Enter the recipient's registered email address.")
            return redirect("crypto_asset", currency=currency)
        if recipient_email == (request.user.email or "").lower():
            messages.error(request, "You cannot transfer crypto to your own account.")
            return redirect("crypto_asset", currency=currency)

        try:
            with db_transaction.atomic():
                recipient = CustomUser.objects.get(
                    email__iexact=recipient_email, role="user",
                    is_staff=False, is_superuser=False, is_active=True,
                )
                sender_wallet = CryptoWallet.objects.select_for_update().get(pk=wallet.pk)
                if amount > sender_wallet.balance:
                    raise ValueError(f"Insufficient {currency} balance.")
                recipient_wallet, _ = CryptoWallet.objects.get_or_create(
                    user=recipient, currency=currency,
                    defaults={"balance": Decimal("0")},
                )
                recipient_wallet = CryptoWallet.objects.select_for_update().get(pk=recipient_wallet.pk)
                reference = "INT-" + secrets.token_hex(12).upper()

                sender_wallet.balance -= amount
                recipient_wallet.balance += amount
                sender_wallet.save(update_fields=["balance", "updated_at"])
                recipient_wallet.save(update_fields=["balance", "updated_at"])

                CryptoTransaction.objects.create(
                    wallet=sender_wallet, transaction_type="transfer_out",
                    amount=-amount, tx_hash=reference,
                    note=f"Internal transfer to {recipient.email}",
                )
                CryptoTransaction.objects.create(
                    wallet=recipient_wallet, transaction_type="transfer_in",
                    amount=amount, tx_hash=reference,
                    note=f"Internal transfer from {request.user.email}",
                )
                Notification.objects.create(
                    user=recipient, title=f"{currency} received",
                    message=f"You received {amount} {currency} from another Offshore account. Reference: {reference}.",
                    notification_type="transaction",
                )
                Notification.objects.create(
                    user=request.user, title=f"{currency} transfer sent",
                    message=f"You sent {amount} {currency} to {recipient.email}. Reference: {reference}.",
                    notification_type="transaction",
                )
            messages.success(request, f"{amount} {currency} transferred to {recipient.email}. Reference: {reference}.")
        except CustomUser.DoesNotExist:
            messages.error(request, "No active customer account was found for that email.")
        except ValueError as exc:
            messages.error(request, str(exc))
        return redirect("crypto_asset", currency=currency)

    transactions = wallet.transactions.all()[:50]
    tatum_wallet = _fetch_tatum_wallet(request.user.id) if request.user.kyc_status == "verified" and request.user.is_verified else None
    return render(
        request, "banking/crypto_asset.html",
        {"wallet": wallet, "currency": currency, "transactions": transactions, "tatum_wallet": tatum_wallet},
    )


@login_required
def crypto_view(request):
    """Dashboard for the customer's BTC and USDT ledger wallets."""
    if request.method == "POST":
        currency = request.POST.get("currency", "").upper()
        if currency not in {"USDT", "BTC"}:
            messages.error(request, "Select a supported cryptocurrency.")
            return redirect("crypto")
        CryptoWallet.objects.get_or_create(
            user=request.user, currency=currency, defaults={"balance": Decimal("0")}
        )
        messages.success(request, f"Your {currency} ledger wallet is ready.")
        return redirect("crypto_asset", currency=currency)

    # Provision empty ledger wallets so both asset pages always open.
    usdt_wallet, _ = CryptoWallet.objects.get_or_create(
        user=request.user, currency="USDT", defaults={"balance": Decimal("0")}
    )
    btc_wallet, _ = CryptoWallet.objects.get_or_create(
        user=request.user, currency="BTC", defaults={"balance": Decimal("0")}
    )
    transactions = (
        CryptoTransaction.objects.filter(wallet__user=request.user)
        .select_related("wallet").order_by("-created_at")[:20]
    )
    total_usdt = usdt_wallet.balance
    total_btc = btc_wallet.balance
    tatum_wallet = _fetch_tatum_wallet(request.user.id) if request.user.kyc_status == "verified" and request.user.is_verified else None
    return render(request, "banking/crypto.html", {
        "wallets": request.user.crypto_wallets.all(),
        "usdt_wallet": usdt_wallet,
        "btc_wallet": btc_wallet,
        "transactions": transactions,
        "total_usdt": total_usdt,
        "total_btc": total_btc,
        "tatum_wallet": tatum_wallet,
    })


# ─── TRANSFER OTP ─────────────────────────────────────────────────────────────


@login_required
@block_if_blocked
def verify_transfer_otp_view(request):
    """Verify an email OTP for a pending transfer."""
    if request.method == "POST":
        if request.POST.get("send_email") == "1":
            if request.user.totp_enabled:
                messages.error(request, "Email codes are disabled for this account. Use your authenticator app or registered passkey.")
                return redirect("transfer")
            otp_id = request.POST.get("otp_id")
            try:
                otp_record = TransferOTP.objects.get(id=otp_id, user=request.user, is_used=False)
            except TransferOTP.DoesNotExist:
                messages.error(request, "OTP session not found. Please try the transfer again.")
                return redirect("transfer")
            if not otp_record.is_valid:
                messages.error(request, "OTP has expired. Please try the transfer again.")
                return redirect("transfer")
            data = otp_record.transfer_data
            from_account = get_object_or_404(BankAccount, id=data["from_account_id"], user=request.user)
            email_sent = _send_transfer_otp_email(
                request,
                otp_record.otp,
                from_account,
                Decimal(data["amount"]),
                data["to_name"],
                data.get("to_bank", ""),
            )
            request.session["transfer_use_email_otp"] = True
            if email_sent:
                messages.success(request, "Email verification selected. Enter the code sent to your email to approve this transfer.")
            return redirect("transfer")

        otp_input = request.POST.get("otp", "").strip()
        otp_id = request.POST.get("otp_id")

        if otp_id and otp_input:
            try:
                otp_record = TransferOTP.objects.get(id=otp_id, user=request.user)
            except TransferOTP.DoesNotExist:
                messages.error(request, "OTP session not found. Please try the transfer again.")
                return redirect("transfer")

            if not otp_record.is_valid:
                messages.error(request, "OTP has expired. Please try the transfer again.")
                return redirect("transfer")

            if request.user.totp_enabled:
                secret = decrypt_secret(request.user.totp_secret_encrypted)
                matched = matching_counter(secret, otp_input, last_counter=request.user.totp_last_counter) if secret else None
                if matched is not None:
                    with db_transaction.atomic():
                        locked_user = CustomUser.objects.select_for_update().get(pk=request.user.pk)
                        locked_secret = decrypt_secret(locked_user.totp_secret_encrypted)
                        matched = matching_counter(locked_secret, otp_input, last_counter=locked_user.totp_last_counter) if locked_secret else None
                        if matched is not None:
                            locked_user.totp_last_counter = matched
                            locked_user.save(update_fields=["totp_last_counter"])
                if matched is None:
                    messages.error(request, "Invalid or already-used authenticator code.")
                    return redirect("transfer")
                if not _execute_verified_transfer(request, otp_record, "Authenticator app"):
                    messages.error(request, "Transfer verification failed. Please try again.")
                    return redirect("transfer")
                request.session.pop("transfer_use_totp", None)
                request.session.pop("transfer_use_email_otp", None)
                request.session.pop("webauthn_assertion_challenge", None)
                return redirect("transfer_success")

            if otp_record.otp == otp_input:
                if not _execute_verified_transfer(request, otp_record, "Email OTP"):
                    messages.error(request, "Transfer verification failed. Please try again.")
                    return redirect("transfer")
                request.session.pop("transfer_use_email_otp", None)
                request.session.pop("webauthn_assertion_challenge", None)
                return redirect("transfer_success")

            messages.error(request, "❌ Invalid OTP. Please try again.")

    return redirect("transfer")


@login_required
def passkey_delete_view(request, passkey_id):
    if request.method != "POST":
        return redirect("security")
    passkey = get_object_or_404(Passkey, id=passkey_id, user=request.user)
    passkey.delete()
    messages.success(request, "Passkey removed from this account.")
    return redirect("security")


@login_required
def security_view(request):
    login_history = request.user.login_activities.all()[:20]
    context = {
        "login_history": login_history,
        "passkeys": request.user.passkeys.all().order_by("-created_at"),
        "totp_enabled": request.user.totp_enabled,
    }
    return render(request, "banking/security.html", context)


@login_required
def authenticator_setup_view(request):
    """Enroll or disable a TOTP authenticator after re-authentication."""
    recovery_codes = request.session.pop("totp_recovery_codes_once", None)
    setup_secret = request.session.get("totp_setup_secret")
    setup_expires = request.session.get("totp_setup_expires", 0)
    setup_qr = None
    if setup_secret and timezone.now().timestamp() <= setup_expires:
        uri = provisioning_uri(setup_secret, request.user.email or request.user.username)
        setup_qr = qr_data_uri(uri)

    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "start":
            if request.user.totp_enabled:
                messages.info(request, "Authenticator is already enabled.")
                return redirect("authenticator_setup")
            if not request.user.check_password(request.POST.get("password", "")):
                messages.error(request, "Your current password was not accepted.")
                return redirect("authenticator_setup")
            secret = generate_secret()
            request.session["totp_setup_secret"] = secret
            request.session["totp_setup_expires"] = (timezone.now() + timedelta(minutes=10)).timestamp()
            return redirect("authenticator_setup")

        if action == "confirm":
            secret = request.session.get("totp_setup_secret")
            expires = request.session.get("totp_setup_expires", 0)
            matched = matching_counter(secret, request.POST.get("code", "")) if secret and timezone.now().timestamp() <= expires else None
            if matched is None:
                messages.error(request, "The code is invalid or setup has expired. Try again.")
                return redirect("authenticator_setup")
            codes = [secrets.token_hex(5).upper() for _ in range(10)]
            request.user.totp_secret_encrypted = encrypt_secret(secret)
            request.user.totp_enabled = True
            request.user.totp_last_counter = matched
            request.user.totp_recovery_codes = [make_password(code) for code in codes]
            request.user.save(update_fields=[
                "totp_secret_encrypted", "totp_enabled", "totp_last_counter", "totp_recovery_codes"
            ])
            request.session.pop("totp_setup_secret", None)
            request.session.pop("totp_setup_expires", None)
            request.session["totp_recovery_codes_once"] = codes
            messages.success(request, "Authenticator app enabled successfully.")
            return redirect("authenticator_setup")

        if action == "disable":
            supplied_code = (request.POST.get("code") or "").strip()
            secret = decrypt_secret(request.user.totp_secret_encrypted)
            matched = matching_counter(
                secret, supplied_code, last_counter=request.user.totp_last_counter
            ) if secret else None
            if matched is not None:
                request.user.totp_last_counter = matched
            else:
                # A one-time recovery code also permits secure authenticator replacement.
                with db_transaction.atomic():
                    locked_user = CustomUser.objects.select_for_update().get(pk=request.user.pk)
                    recovery_codes = list(locked_user.totp_recovery_codes or [])
                    recovery_index = next(
                        (i for i, hashed in enumerate(recovery_codes) if check_password(supplied_code, hashed)),
                        None,
                    )
                    if recovery_index is None:
                        messages.error(request, "Invalid authenticator or recovery code.")
                        return redirect("authenticator_setup")
                    recovery_codes.pop(recovery_index)
                    locked_user.totp_recovery_codes = recovery_codes
                    locked_user.save(update_fields=["totp_recovery_codes"])
                    request.user.totp_recovery_codes = recovery_codes
            request.user.totp_enabled = False
            request.user.totp_secret_encrypted = ""
            request.user.totp_last_counter = -1
            request.user.totp_recovery_codes = []
            request.user.save(update_fields=[
                "totp_enabled", "totp_secret_encrypted", "totp_last_counter", "totp_recovery_codes"
            ])
            messages.success(request, "Authenticator app disabled. You can now enroll a replacement authenticator.")
            return redirect("security")

    if setup_secret and timezone.now().timestamp() > setup_expires:
        request.session.pop("totp_setup_secret", None)
        request.session.pop("totp_setup_expires", None)
        setup_secret = None
        setup_qr = None
    return render(request, "banking/authenticator_setup.html", {
        "setup_secret": setup_secret,
        "setup_qr": setup_qr,
        "recovery_codes": recovery_codes,
    })


@login_required
def statement_view(request):
    accounts = request.user.bank_accounts.all()
    account_id = request.GET.get("account")
    month = request.GET.get("month", timezone.now().strftime("%Y-%m"))

    selected_account = None
    transactions = Transaction.objects.none()

    try:
        year, mon = map(int, month.split("-"))
        if account_id:
            selected_account = get_object_or_404(BankAccount, id=account_id, user=request.user)
            transactions = Transaction.objects.filter(
                account=selected_account,
                date__year=year,
                date__month=mon,
            ).order_by("date")
        elif accounts.exists():
            selected_account = accounts.first()
            transactions = Transaction.objects.filter(
                account=selected_account,
                date__year=year,
                date__month=mon,
            ).order_by("date")
    except (ValueError, AttributeError) as e:
        # Invalid date/account params - use defaults (already set above)
        logger.debug(f"Statement view using defaults due to: {e}")

    credits = transactions.filter(amount__gt=0).aggregate(total=Sum("amount"))["total"] or Decimal("0")
    debits = abs(transactions.filter(amount__lt=0).aggregate(total=Sum("amount"))["total"] or Decimal("0"))

    # Generate months list for selector
    months = []
    now = timezone.now()
    for i in range(12):
        d = now - timedelta(days=30 * i)
        months.append(d.strftime("%Y-%m"))

    context = {
        "accounts": accounts,
        "selected_account": selected_account,
        "transactions": transactions,
        "month": month,
        "months": months,
        "credits": credits,
        "debits": debits,
        "net": credits - debits,
    }
    return render(request, "banking/statement.html", context)


@login_required
@block_if_blocked
def chequebook_view(request):

    if request.method == "POST":
        account_id = request.POST.get("account")
        leaves = int(request.POST.get("leaves", 25))
        address = request.POST.get("delivery_address", "")
        try:
            account = get_object_or_404(BankAccount, id=account_id, user=request.user)
            tracking = f"GB{random.randint(100000, 999999)}"
            ChequeBookRequest.objects.create(
                user=request.user,
                account=account,
                leaves=leaves,
                delivery_address=address,
                tracking_number=tracking,
                status="processing",
            )
            messages.success(request, f"Cheque book request submitted. Tracking: {tracking}")
        except ValueError as e:
            logger.warning(f"Invalid chequebook request data from user {request.user.id}: {e}")
            messages.error(request, "Invalid request data.")
        except Exception as e:
            logger.error(f"Chequebook request failed for user {request.user.id}: {e}")
            messages.error(request, "Request failed. Please try again.")
        return redirect("chequebook")


@login_required
@block_if_blocked
def deposit_request_view(request):
    """Show the user's receiving details for adding funds."""
    accounts = request.user.bank_accounts.filter(status="active").order_by("created_at")
    return render(request, "banking/deposit_request.html", {"accounts": accounts})

@login_required
def deposit_history_view(request):
    """View user's deposit history."""
    from .models import DepositRequest

    deposits = DepositRequest.objects.filter(user=request.user).order_by("-created_at")
    return render(request, "banking/deposit_history.html", {"deposits": deposits})


@login_required
@block_if_blocked
def reapply_deposit_view(request, deposit_id):
    """Re-notify admins about a still-pending deposit request."""
    if request.method != "POST":
        return redirect("deposit_history")

    deposit = get_object_or_404(DepositRequest, id=deposit_id, user=request.user)
    if deposit.status != "pending":
        messages.error(request, "Only deposits pending verification can be reapplied.")
        return redirect("deposit_history")

    from .email_utils import notify_admin_deposit_request

    if notify_admin_deposit_request(deposit):
        messages.success(request, "Your pending deposit was sent to the verification team again.")
    else:
        messages.error(request, "We could not notify the verification team. Please try again.")
    return redirect("deposit_history")


@db_transaction.atomic
def email_verify_deposit_view(request, token):
    """Show a signed deposit decision page reached from an admin email."""
    signer = TimestampSigner(salt="deposit-email-verification")
    try:
        value = signer.unsign(token, max_age=60 * 60 * 24 * 3)
        deposit_id, action = value.split(":", 1)
        if action not in {"approve", "reject"}:
            raise BadSignature("Invalid deposit action")
        deposit = get_object_or_404(DepositRequest.objects.select_for_update(), id=int(deposit_id))
    except (BadSignature, SignatureExpired, ValueError):
        return render(
            request,
            "banking/email_deposit_verification.html",
            {"invalid_token": True},
            status=400,
        )

    if request.method == "POST":
        if deposit.status != "pending":
            return render(
                request,
                "banking/email_deposit_verification.html",
                {"deposit": deposit, "already_processed": True},
            )

        admin_notes = request.POST.get("admin_notes", "").strip()
        deposit.status = "approved" if action == "approve" else "rejected"
        deposit.verified_at = timezone.now()
        deposit.admin_notes = admin_notes
        deposit.save(update_fields=["status", "verified_at", "admin_notes", "updated_at"])

        if action == "approve" and deposit.account:
            account = BankAccount.objects.select_for_update().get(pk=deposit.account_id)
            account.balance += deposit.amount
            account.available += deposit.amount
            account.save(update_fields=["balance", "available"])
            deposit.account = account
            Transaction.objects.create(
                user=deposit.user,
                account=deposit.account,
                transaction_type="deposit",
                amount=deposit.amount,
                description=f"Deposit verified from email - Ref: {deposit.reference_number}",
                balance_after=account.balance,
            )

        Notification.objects.create(
            user=deposit.user,
            title=f"Deposit {'Approved ✅' if action == 'approve' else 'Rejected ❌'}",
            message=(
                f"Your deposit of {deposit.currency} {deposit.amount:,.2f} was "
                f"{'verified and credited' if action == 'approve' else 'rejected'}."
            ),
            notification_type="transaction",
        )
        from .email_utils import send_deposit_status_email

        send_deposit_status_email(deposit, approved=action == "approve")
        return render(
            request,
            "banking/email_deposit_verification.html",
            {"deposit": deposit, "completed": True, "approved": action == "approve"},
        )

    return render(
        request,
        "banking/email_deposit_verification.html",
        {"deposit": deposit, "action": action},
    )


@login_required
@block_if_blocked
def withdrawal_request_view(request):
    if request.method == "POST":
        try:
            account = get_object_or_404(
                BankAccount, id=request.POST.get("account_id"), user=request.user, status="active"
            )
            amount = Decimal(request.POST.get("amount", "0"))
            destination = request.POST.get("destination", "").strip()
            notes = request.POST.get("notes", "").strip()
            pending = WithdrawalRequest.objects.filter(
                account=account, status="pending"
            ).aggregate(total=Sum("amount"))["total"] or Decimal("0")

            if amount <= 0:
                raise ValueError("Amount must be greater than zero.")
            if not destination:
                raise ValueError("A withdrawal destination is required.")
            if pending + amount > account.available:
                raise ValueError("Insufficient available funds.")

            withdrawal = WithdrawalRequest.objects.create(
                user=request.user,
                account=account,
                amount=amount,
                currency=account.currency,
                destination=destination,
                notes=notes,
            )
            from .email_utils import notify_admin_withdrawal_request, send_withdrawal_submitted_email

            notify_admin_withdrawal_request(request.user, account.currency, amount, destination)
            send_withdrawal_submitted_email(withdrawal)
            Notification.objects.create(
                user=request.user,
                title="Withdrawal Request Submitted",
                message=f"Your request to withdraw {account.currency} {amount:,.2f} is awaiting review.",
                notification_type="transaction",
            )
            messages.success(request, "Withdrawal request submitted and sent for review.")
            return redirect("withdrawal_history")
        except (TypeError, ValueError, InvalidOperation) as e:
            messages.error(request, str(e))

    accounts = request.user.bank_accounts.filter(status="active")
    withdrawals = request.user.withdrawal_requests.select_related("account")[:10]
    return render(request, "banking/withdrawal_request.html", {"accounts": accounts, "withdrawals": withdrawals})


@login_required
def withdrawal_history_view(request):
    withdrawals = request.user.withdrawal_requests.select_related("account").all()
    return render(request, "banking/withdrawal_history.html", {"withdrawals": withdrawals})


@login_required
@block_if_blocked
def support_ticket_view(request):
    """User can submit a support ticket with screenshot."""
    from .models import SupportTicket

    if request.method == "POST":
        try:
            subject = request.POST.get("subject", "").strip()
            message = request.POST.get("message", "").strip()
            priority = request.POST.get("priority", "medium")
            screenshot = request.FILES.get("screenshot")

            if not subject or not message:
                messages.error(request, "❌ Subject and message are required.")
                return redirect("support")

            # Create support ticket
            ticket = SupportTicket.objects.create(
                user=request.user,
                subject=subject,
                message=message,
                screenshot=screenshot,
                priority=priority,
                status="open",
            )

            # Send notification to admin
            from .email_utils import notify_admin_support_message

            try:
                notify_admin_support_message(ticket)
            except Exception as e:
                logger.error(f"Failed to send support ticket notification: {e}")

            # Notify user
            Notification.objects.create(
                user=request.user,
                title="Support Ticket Created",
                message=f"Your support ticket #{ticket.id} has been submitted. We will respond shortly.",
                notification_type="system",
            )

            messages.success(
                request, f"✅ Support ticket #{ticket.id} submitted successfully! We will get back to you soon."
            )
            return redirect("support_tickets")

        except Exception as e:
            logger.error(f"Support ticket creation failed: {e}")
            messages.error(request, "❌ Failed to submit ticket. Please try again.")
        return redirect("support")

    # GET request - show form
    return render(request, "banking/support.html")


@login_required
def support_tickets_view(request):
    """View user's support tickets."""
    from .models import SupportTicket

    tickets = SupportTicket.objects.filter(user=request.user).order_by("-created_at")
    return render(request, "banking/support_tickets.html", {"tickets": tickets})


def admin_required(view_func):
    """Decorator to check if user is admin."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("login")
        if not (request.user.is_staff or request.user.is_superuser or request.user.role == "admin"):
            messages.error(request, "⛔ Access denied. Admin privileges required.")
            return redirect("dashboard")
        return view_func(request, *args, **kwargs)

    return wrapper


@db_transaction.atomic
@admin_required
def admin_verify_deposit_view(request, deposit_id):
    """Admin can verify and approve/reject deposits."""
    from .models import DepositRequest

    deposit = get_object_or_404(DepositRequest.objects.select_for_update(), id=deposit_id)

    if request.method == "POST":
        action = request.POST.get("action")
        admin_notes = request.POST.get("admin_notes", "")

        if deposit.status != "pending":
            messages.warning(request, "This deposit has already been reviewed.")
            return redirect("admin_deposits")

        if action == "approve":
            # Approve deposit and credit account
            deposit.status = "approved"
            deposit.verified_by = request.user
            deposit.verified_at = timezone.now()
            deposit.admin_notes = admin_notes
            deposit.save()

            # Credit the account
            if deposit.account:
                account = BankAccount.objects.select_for_update().get(pk=deposit.account_id)
                account.balance += deposit.amount
                account.available += deposit.amount
                account.save(update_fields=["balance", "available"])
                deposit.account = account

                # Create transaction record
                Transaction.objects.create(
                    user=deposit.user,
                    account=account,
                    transaction_type="deposit",
                    amount=deposit.amount,
                    description=f"Deposit verified by admin - Ref: {deposit.reference_number}",
                    balance_after=deposit.account.balance,
                )

            # Notify user
            Notification.objects.create(
                user=deposit.user,
                title="Deposit Approved ✅",
                message=(
                    f"Your deposit of {deposit.currency} {deposit.amount:,.2f} has been verified "
                    "and credited to your account."
                ),
                notification_type="transaction",
            )
            from .email_utils import send_deposit_status_email

            send_deposit_status_email(deposit, approved=True)

            messages.success(
                request,
                (
                    f"✅ Deposit approved and {deposit.currency} {deposit.amount:,.2f} "
                    "credited to user account."
                ),
            )

        elif action == "reject":

            deposit.status = "rejected"
            deposit.verified_by = request.user
            deposit.verified_at = timezone.now()
            deposit.admin_notes = admin_notes
            deposit.save()

            # Notify user
            Notification.objects.create(
                user=deposit.user,
                title="Deposit Rejected ❌",
                message=(
                    f"Your deposit request for {deposit.currency} {deposit.amount:,.2f} was rejected. "
                    "Please contact support for details."
                ),
                notification_type="transaction",
            )
            from .email_utils import send_deposit_status_email

            send_deposit_status_email(deposit, approved=False)

            messages.warning(request, "Deposit rejected.")

        return redirect("admin_deposits")

    return render(request, "banking/admin_verify_deposit.html", {"deposit": deposit})


@admin_required
def admin_deposits_view(request):
    """Admin view for all deposit requests."""
    from .models import DepositRequest

    status_filter = request.GET.get("status", "pending")
    if status_filter == "all":
        deposits = DepositRequest.objects.all().order_by("-created_at")
    else:
        deposits = DepositRequest.objects.filter(status=status_filter).order_by("-created_at")

    return render(
        request,
        "banking/admin_deposits.html",
        {
            "deposits": deposits,
            "status_filter": status_filter,
        },
    )


@admin_required
def admin_withdrawals_view(request):
    withdrawals = WithdrawalRequest.objects.select_related("user", "account").all()
    return render(request, "banking/admin_withdrawals.html", {"withdrawals": withdrawals})


@admin_required
def admin_verify_withdrawal_view(request, withdrawal_id):
    withdrawal = get_object_or_404(
        WithdrawalRequest.objects.select_related("user", "account"), id=withdrawal_id
    )
    if request.method == "POST":
        action = request.POST.get("action")
        admin_notes = request.POST.get("admin_notes", "").strip()
        if action not in {"approve", "reject"}:
            messages.error(request, "Invalid withdrawal action.")
            return redirect("admin_withdrawals")

        with db_transaction.atomic():
            withdrawal = WithdrawalRequest.objects.select_for_update().select_related("account", "user").get(
                id=withdrawal_id
            )
            if not withdrawal.is_pending:
                messages.warning(request, "This withdrawal has already been reviewed.")
                return redirect("admin_withdrawals")

            if action == "approve":
                account = (
                    BankAccount.objects.select_for_update().get(pk=withdrawal.account_id)
                    if withdrawal.account_id else None
                )
                if not account or account.status != "active" or account.available < withdrawal.amount:
                    withdrawal.status = "rejected"
                    admin_notes = "Rejected because available funds were insufficient."
                    approved = False
                else:
                    account.balance -= withdrawal.amount
                    account.available -= withdrawal.amount
                    account.save(update_fields=["balance", "available"])
                    Transaction.objects.create(
                        account=account,
                        name="Withdrawal",
                        amount=-withdrawal.amount,
                        category="transfer",
                        description=f"Withdrawal request #{withdrawal.id}",
                    )
                    withdrawal.status = "approved"
                    approved = True
            else:
                approved = False

            withdrawal.reviewed_by = request.user
            withdrawal.reviewed_at = timezone.now()
            withdrawal.admin_notes = admin_notes
            withdrawal.save(update_fields=["status", "reviewed_by", "reviewed_at", "admin_notes", "updated_at"])

        from .email_utils import send_withdrawal_status_email

        send_withdrawal_status_email(withdrawal)
        Notification.objects.create(
            user=withdrawal.user,
            title=f"Withdrawal {'Approved' if approved else 'Rejected'}",
            message=f"Your withdrawal request for {withdrawal.currency} {withdrawal.amount:,.2f} was "
            f"{'approved' if approved else 'rejected'}.",
            notification_type="transaction",
        )
        messages.success(request, f"Withdrawal {'approved' if approved else 'rejected'}.")
        return redirect("admin_withdrawals")

    return render(request, "banking/admin_verify_withdrawal.html", {"withdrawal": withdrawal})


@admin_required
def admin_support_view(request, ticket_id):
    """Admin can view and respond to support tickets."""
    from .models import SupportTicket

    ticket = get_object_or_404(SupportTicket, id=ticket_id)

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "respond":
            response = request.POST.get("response", "").strip()
            new_status = request.POST.get("status", ticket.status)

            if response:
                ticket.admin_response = response
                ticket.responded_by = request.user
                ticket.responded_at = timezone.now()
                ticket.status = new_status
                ticket.save()

                # Notify user
                Notification.objects.create(
                    user=ticket.user,
                    title=f"Support Ticket #{ticket.id} Updated",
                    message=f"Your support ticket has been updated. Status: {ticket.get_status_display()}",
                    notification_type="system",
                )

                messages.success(request, "Response sent successfully.")
            else:
                messages.error(request, "Response cannot be empty.")

        elif action == "close":
            ticket.status = "closed"
            ticket.save()
            messages.success(request, "Ticket closed.")

        return redirect("admin_support_tickets")

    return render(request, "banking/admin_support_ticket.html", {"ticket": ticket})


@admin_required
def admin_support_tickets_view(request):
    """Admin view for all support tickets."""
    from .models import SupportTicket

    status_filter = request.GET.get("status", "open")
    if status_filter == "all":
        tickets = SupportTicket.objects.all().order_by("-created_at")
    else:
        tickets = SupportTicket.objects.filter(status=status_filter).order_by("-created_at")

    return render(
        request,
        "banking/admin_support_tickets.html",
        {
            "tickets": tickets,
            "status_filter": status_filter,
        },
    )


# ─── FAKE ACCOUNT LOOKUP API ─────────────────────────────────────────────────


@login_required
def lookup_account_api(request):
    """Resolve recipients only from real, active registered users."""
    account_number = request.GET.get("account_number", "").strip()
    if not account_number:
        return JsonResponse({"found": False})
    account = _find_internal_recipient(account_number, exclude_user=request.user)
    if account:
        return JsonResponse({
            "found": True,
            "account_name": account.user.get_full_name() or account.user.email,
            "bank_name": "Offshore FinTech",
        })
    return JsonResponse({"found": False})


# ─── KYC VIEWS ────────────────────────────────────────────────────────────────


@login_required
def kyc_view(request):
    """KYC document management page."""
    documents = request.user.kyc_documents.all()

    # Define required documents
    required_docs = [
        ("passport", "Valid Passport", "Government-issued passport with at least 6 months validity"),
        ("proof_of_address", "Proof of Address", "Utility bill or bank statement (less than 3 months old)"),
        ("selfie", "Selfie Verification", "Clear photo of yourself holding your ID"),
        ("income_proof", "Proof of Income", "Recent payslip, tax return, or bank statement"),
        ("signature", "Specimen Signature", "Your signature on a white background"),
    ]

    # Check which documents have been uploaded and their status
    doc_status = {}
    for doc_type, name, desc in required_docs:
        doc = documents.filter(document_type=doc_type).first()
        doc_status[doc_type] = {
            "name": name,
            "description": desc,
            "document": doc,
            "status": doc.status if doc else "not_uploaded",
        }

    # Calculate overall progress
    required_types = {doc_type for doc_type, _, _ in required_docs}
    approved_count = documents.filter(
        document_type__in=required_types, status="approved"
    ).count()
    total_required = len(required_docs)
    progress = int((approved_count / total_required) * 100) if total_required > 0 else 0
    uploaded_types = set(documents.values_list("document_type", flat=True))

    context = {
        "documents": documents,
        "doc_status": doc_status,
        "required_docs": required_docs,
        "progress": progress,
        "approved_count": approved_count,
        "total_required": total_required,
        "uploaded_count": len(uploaded_types & required_types),
        "all_required_uploaded": required_types.issubset(uploaded_types),
    }
    return render(request, "banking/kyc.html", context)


@login_required
def kyc_upload_view(request):
    """Handle KYC document upload."""
    if request.method == "POST":
        doc_type = request.POST.get("document_type")
        uploaded_file = request.FILES.get("document")
        allowed_doc_types = {value for value, _ in KYCDocument.DOCUMENT_TYPES}

        if doc_type not in allowed_doc_types or not uploaded_file:
            messages.error(request, "Please select a document type and file.")
            return redirect("kyc")

        # Check file size (max 10MB)
        if uploaded_file.size > 10 * 1024 * 1024:
            messages.error(request, "File size must be less than 10MB.")
            return redirect("kyc")

        # Mobile browsers may use vendor-specific image MIME types or omit them.
        allowed_types = {"application/pdf"}
        allowed_extensions = {
            ".jpg",
            ".jpeg",
            ".jpe",
            ".jfif",
            ".png",
            ".webp",
            ".gif",
            ".bmp",
            ".tif",
            ".tiff",
            ".heic",
            ".heif",
            ".avif",
            ".pdf",
        }
        extension = os.path.splitext(uploaded_file.name or "")[1].lower()
        is_image = (uploaded_file.content_type or "").lower().startswith("image/")
        if not (is_image or uploaded_file.content_type in allowed_types or extension in allowed_extensions):
            messages.error(request, "Please upload an image (JPG, PNG, GIF, WebP, HEIC, or similar) or PDF file.")
            return redirect("kyc")

        # Delete existing document of same type if exists
        KYCDocument.objects.filter(user=request.user, document_type=doc_type).delete()

        # Create new document
        KYCDocument.objects.create(
            user=request.user,
            document_type=doc_type,
            file=uploaded_file,
            file_name=uploaded_file.name,
        )

        # Update user KYC status if first upload
        if request.user.kyc_status == "not_started":
            request.user.kyc_status = "pending"
            request.user.kyc_submitted_at = timezone.now()
            request.user.save()

        from .email_utils import notify_admin_kyc_submission

        notify_admin_kyc_submission(request.user)
        messages.success(request, "Document uploaded successfully. It will be reviewed shortly.")

        Notification.objects.create(
            user=request.user,
            title="Document Uploaded",
            message=f'Your {doc_type.replace("_", " ")} has been submitted for verification.',
            notification_type="system",
        )

    return redirect("kyc")


@login_required
def kyc_submit_view(request):
    """Submit a complete KYC document set for administrator review."""
    if request.method != "POST":
        return redirect("kyc")

    required_types = set(REQUIRED_KYC_DOCUMENT_TYPES)
    documents = request.user.kyc_documents.all()
    uploaded_types = set(documents.values_list("document_type", flat=True))
    if not required_types.issubset(uploaded_types):
        messages.error(request, "Please upload all required documents before submitting your verification.")
        return redirect("kyc")

    request.user.kyc_status = "under_review"
    request.user.kyc_submitted_at = timezone.now()
    request.user.save(update_fields=["kyc_status", "kyc_submitted_at"])

    from .email_utils import notify_admin_kyc_submission

    if notify_admin_kyc_submission(request.user):
        messages.success(request, "Your KYC verification has been submitted for administrator review.")
    else:
        messages.error(request, "Your KYC was saved, but the administrator notification could not be sent.")
    return redirect("kyc")


@admin_required
@login_required
def admin_verify_kyc_view(request, user_id):
    """Review and approve or reject a customer's KYC submission."""
    if not (request.user.is_staff or request.user.is_superuser or getattr(request.user, "role", "") == "admin"):
        messages.error(request, "Administrator access required.")
        return redirect("admin_app_login")
    user = get_object_or_404(CustomUser, id=user_id, role="user", is_staff=False, is_superuser=False)
    documents = user.kyc_documents.all()
    required_types = set(REQUIRED_KYC_DOCUMENT_TYPES)
    submitted_types = set(documents.values_list("document_type", flat=True))
    has_all_required_documents = required_types.issubset(submitted_types)
    has_any_uploaded_document = documents.exists()
    missing_required_documents = [
        label
        for value, label in KYCDocument.DOCUMENT_TYPES
        if value in required_types and value not in submitted_types
    ]

    if request.method == "POST":
        action = request.POST.get("action")
        admin_notes = request.POST.get("admin_notes", "").strip()

        if action == "approve":
            reviewed_at = timezone.now()
            # Admins may explicitly override missing KYC documents. Only documents
            # that actually exist are updated; no placeholder documents are created.
            documents.update(
                status="approved",
                reviewed_at=reviewed_at,
                reviewed_by=request.user,
                rejection_reason="",
            )
            user.kyc_status = "verified"
            user.kyc_verified_at = reviewed_at
            user.is_verified = True
            user.save(update_fields=["kyc_status", "kyc_verified_at", "is_verified"])
            if has_all_required_documents:
                notification_message = "Your identity verification has been approved."
                messages.success(request, f"KYC verification approved for {user.email}.")
                logger.warning(
                    "Admin %s approved KYC for %s with all required documents.",
                    request.user.email, user.email,
                )
            else:
                missing_summary = ", ".join(missing_required_documents) or "required documents"
                notification_message = (
                    "An administrator manually marked your account as verified. "
                    "This was an administrative override; required KYC documents were not all submitted."
                )
                messages.warning(
                    request,
                    f"{user.email} was manually marked Verified. Missing documents: {missing_summary}.",
                )
                logger.warning(
                    "ADMIN KYC OVERRIDE: admin=%s user=%s missing_documents=%s notes=%s",
                    request.user.email, user.email, missing_summary, admin_notes,
                )
            Notification.objects.create(
                user=user,
                title="KYC Verification Approved",
                message=notification_message,
                notification_type="system",
            )
        elif action == "reject":
            documents.update(
                status="rejected",
                reviewed_at=timezone.now(),
                reviewed_by=request.user,
                rejection_reason=admin_notes or "Please review and resubmit your documents.",
            )
            user.kyc_status = "rejected"
            user.save(update_fields=["kyc_status"])
            Notification.objects.create(
                user=user,
                title="KYC Verification Requires Changes",
                message=admin_notes or "Please review and resubmit your KYC documents.",
                notification_type="system",
            )
            messages.warning(request, f"KYC verification rejected for {user.email}.")
        else:
            messages.error(request, "Invalid KYC review action.")
        return redirect("admin_verify_kyc", user_id=user.id)

    return render(
        request,
        "banking/admin_verify_kyc.html",
        {
            "kyc_user": user,
            "documents": documents,
            "has_all_required_documents": has_all_required_documents,
            "has_any_uploaded_document": has_any_uploaded_document,
            "missing_required_documents": missing_required_documents,
        },
    )


def email_verify_kyc_view(request, token):
    """Approve or reject KYC from a signed administrator email link."""
    signer = TimestampSigner(salt="kyc-email-verification")
    try:
        value = signer.unsign(token, max_age=60 * 60 * 24 * 3)
        user_id, action = value.split(":", 1)
        if action not in {"approve", "reject"}:
            raise BadSignature("Invalid KYC action")
        user = get_object_or_404(CustomUser, id=int(user_id))
    except (BadSignature, SignatureExpired, ValueError):
        return render(request, "banking/email_kyc_verification.html", {"invalid_token": True}, status=400)

    if request.method == "POST":
        if user.kyc_status == "verified" or (
            user.kyc_status == "rejected" and action == "reject"
        ):
            return render(
                request,
                "banking/email_kyc_verification.html",
                {"kyc_user": user, "already_processed": True},
            )

        admin_notes = request.POST.get("admin_notes", "").strip()
        reviewed_at = timezone.now()
        documents = user.kyc_documents.all()
        if action == "approve":
            documents.update(
                status="approved",
                reviewed_at=reviewed_at,
                rejection_reason="",
            )
            user.kyc_status = "verified"
            user.kyc_verified_at = reviewed_at
            user.is_verified = True
            user.save(update_fields=["kyc_status", "kyc_verified_at", "is_verified"])
            title = "KYC Verification Approved"
            message = "Your identity verification has been approved."
        else:
            documents.update(
                status="rejected",
                reviewed_at=reviewed_at,
                rejection_reason=admin_notes or "Please review and resubmit your documents.",
            )
            user.kyc_status = "rejected"
            user.save(update_fields=["kyc_status"])
            title = "KYC Verification Requires Changes"
            message = admin_notes or "Please review and resubmit your KYC documents."

        Notification.objects.create(
            user=user,
            title=title,
            message=message,
            notification_type="system",
        )
        return render(
            request,
            "banking/email_kyc_verification.html",
            {"kyc_user": user, "completed": True, "approved": action == "approve"},
        )

    return render(
        request,
        "banking/email_kyc_verification.html",
        {"kyc_user": user, "action": action, "documents": user.kyc_documents.all()},
    )


# ─── ACCOUNT OPENING ──────────────────────────────────────────────────────────


@login_required
def open_account_view(request):
    """Open a new bank account - choose tier and currency."""
    tiers = AccountTier.objects.filter(is_active=True)

    if request.method == "POST":
        tier_id = request.POST.get("tier")
        currency = request.POST.get("currency", "USD")
        account_type = request.POST.get("account_type", "checking")

        try:
            tier = AccountTier.objects.get(id=tier_id, is_active=True)
        except AccountTier.DoesNotExist:
            messages.error(request, "Invalid account tier selected.")
            return redirect("open_account")

        # Check if currency is supported
        if currency not in tier.currency_list:
            messages.error(request, f"{currency} is not supported for {tier.name}.")
            return redirect("open_account")

        # Generate account details
        account_num = f"{random.randint(1000, 9999)}-{random.randint(1000, 9999)}-{random.randint(1000, 9999)}"
        iban = f"GB{random.randint(10, 99)}OBSB{random.randint(10000000, 99999999)}{random.randint(10000000, 99999999)}"
        swift = "OBSBGB2L"
        sort_code = f"{random.randint(10, 99)}-{random.randint(10, 99)}-{random.randint(10, 99)}"

        # Create account
        account = BankAccount.objects.create(
            user=request.user,
            tier=tier,
            name=f"{tier.name} ({currency})",
            account_number=account_num,
            account_type=account_type,
            currency=currency,
            balance=Decimal("0.00"),
            available=Decimal("0.00"),
            interest_rate=Decimal("0.50"),
            iban=iban,
            swift_bic=swift,
            sort_code=sort_code,
        )

        Notification.objects.create(
            user=request.user,
            title="New Account Opened",
            message=f"Your {tier.name} in {currency} has been created. Minimum deposit: {tier.min_opening_deposit}",
            notification_type="system",
        )

        messages.success(
            request, (f"Account opened successfully! Please fund with minimum {currency} "
                      f"{tier.min_opening_deposit:,.2f}"))
        return redirect("account_detail", account_id=account.id)

    context = {
        "tiers": tiers,
        "currencies": BankAccount.CURRENCY_CHOICES,
    }
    return render(request, "banking/open_account.html", context)


@login_required
def account_detail_view(request, account_id):
    """View detailed account information including IBAN/SWIFT."""
    account = get_object_or_404(BankAccount, id=account_id, user=request.user)
    transactions = Transaction.objects.filter(account=account).order_by("-date")[:20]

    context = {
        "account": account,
        "transactions": transactions,
    }
    return render(request, "banking/account_detail.html", context)
