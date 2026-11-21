"""Email notification utilities for admin and user notifications."""

from django.core.mail import send_mail, EmailMultiAlternatives
from django.core.signing import TimestampSigner
from django.conf import settings
from django.urls import reverse
from django.template.loader import render_to_string
import logging

logger = logging.getLogger(__name__)

def get_email_base_html(content, title="Offshore FinTech"):
    """Get base HTML template for emails with branding."""
    site_url = getattr(settings, "SITE_URL", "https://offshorebank.us").rstrip("/")
    logo_url = f"{site_url}/static/icons/icon-192.png"
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
                line-height: 1.6;
                color: #333;
                margin: 0;
                padding: 0;
                background-color: #f4f4f4;
            }}
            .container {{
                max-width: 600px;
                margin: 20px auto;
                background: white;
                border-radius: 10px;
                overflow: hidden;
                box-shadow: 0 2px 10px rgba(0, 0, 0, 0.1);
            }}
            .header {{
                background: linear-gradient(135deg, #10b981 0%, #059669 100%);
                padding: 30px;
                text-align: center;
                color: white;
            }}
            .header h1 {{
                margin: 0;
                font-size: 28px;
                font-weight: 600;
            }}
            .brand-logo {{
                display: block;
                width: 72px;
                height: 72px;
                margin: 0 auto 16px;
                border-radius: 16px;
            }}
            .content {{
                padding: 40px 30px;
            }}
            .button {{
                display: inline-block;
                padding: 15px 35px;
                background: linear-gradient(135deg, #10b981 0%, #059669 100%);
                color: white !important;
                text-decoration: none;
                border-radius: 8px;
                font-weight: 600;
                margin: 20px 0;
                text-align: center;
            }}
            .otp-code {{
                font-size: 36px;
                font-weight: bold;
                color: #10b981;
                letter-spacing: 8px;
                text-align: center;
                padding: 20px;
                background: #f0fdf4;
                border-radius: 8px;
                margin: 20px 0;
                border: 2px dashed #10b981;
            }}
            .footer {{
                background: #f9fafb;
                padding: 30px;
                text-align: center;
                color: #6b7280;
                font-size: 14px;
                border-top: 1px solid #e5e7eb;
            }}
            .footer a {{
                color: #10b981;
                text-decoration: none;
            }}
            .info-box {{
                background: #f0fdf4;
                border-left: 4px solid #10b981;
                padding: 15px;
                margin: 20px 0;
                border-radius: 4px;
            }}
            .warning-box {{
                background: #fef3c7;
                border-left: 4px solid #f59e0b;
                padding: 15px;
                margin: 20px 0;
                border-radius: 4px;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <img class="brand-logo" src="{logo_url}" alt="Offshore FinTech logo">
                <h1>💎 Offshore FinTech</h1>
                <p style="margin: 5px 0 0 0; opacity: 0.9;">Secure Financial Services</p>
            </div>
            <div class="content">
                {content}
            </div>
            <div class="footer">
                <p><strong>Offshore FinTech</strong></p>
                <p>Your trusted partner in secure financial services</p>
                <p>
                    <a href="https://offshorebank.us">Visit Website</a> |
                    <a href="https://offshorebank.us/dashboard/support/">Contact Support</a>
                </p>
                <p style="margin-top: 20px; color: #9ca3af; font-size: 12px;">
                    This email was sent by Offshore FinTech. If you did not request this, please ignore this message.
                </p>
                <p style="color: #9ca3af; font-size: 12px;">
                    © 2026 Offshore FinTech. All rights reserved.
                </p>
            </div>
        </div>
    </body>
    </html>
    """


def send_verification_email(user, verification_link):
    """Send HTML email verification to user."""
    # Render HTML content from template
    context = {"user": user, "verification_link": verification_link}
    content = render_to_string("emails/verification_email.html", context)
    html_message = get_email_base_html(content)

    plain_message = f"""Welcome to Offshore FinTech!

Hello {user.get_full_name() or user.email},

Thank you for registering with Offshore FinTech. Open the link below, then confirm on the page to verify your email address:

{verification_link}

This link will expire in 24 hours.

If you did not create an account, please ignore this email.

Best regards,
Offshore FinTech Team
"""

    try:
        email = EmailMultiAlternatives(
            subject="💎 Verify Your Offshore FinTech Account",
            body=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[user.email],
        )
        email.attach_alternative(html_message, "text/html")
        email.send(fail_silently=False)
        logger.info(f"Verification email sent to {user.email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send verification email to {user.email}: {e}")
        return False


def send_login_otp_email(user, otp_code, ip_address):
    """Send HTML login OTP to user."""
    context = {"user": user, "otp_code": otp_code, "ip_address": ip_address}
    content = render_to_string("emails/login_otp_email.html", context)
    html_message = get_email_base_html(content)

    plain_message = f"""Offshore FinTech - Login Verification Code

Hello {user.get_full_name() or user.email},

Your login verification code is: {otp_code}

This code will expire in 10 minutes.

Login Details:
- Email: {user.email}
- IP Address: {ip_address}
- Time: Just now

If you did not attempt to log in, please change your password immediately and contact support.

Never share this code with anyone.

Best regards,
Offshore FinTech Security Team
"""

    try:
        email = EmailMultiAlternatives(
            subject="🔐 Your Offshore FinTech Login Code",
            body=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[user.email],
        )
        email.attach_alternative(html_message, "text/html")
        email.send(fail_silently=False)
        logger.info(f"Login OTP sent to {user.email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send login OTP to {user.email}: {e}")
        return False


def send_user_notification(user, subject, template_name, context, plain_message):
    """Send a branded HTML and plain-text notification to a user."""
    content = render_to_string(template_name, context)
    html_message = get_email_base_html(content, subject)
    try:
        email = EmailMultiAlternatives(
            subject=subject,
            body=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[user.email],
        )
        email.attach_alternative(html_message, "text/html")
        email.send(fail_silently=False)
        logger.info("User notification sent to %s: %s", user.email, subject)
        return True
    except Exception as e:
        logger.error("Failed to send user notification to %s: %s", user.email, e)
        return False


def send_deposit_submitted_email(deposit):
    """Notify a user that a deposit request is awaiting review."""
    return send_user_notification(
        deposit.user,
        "Deposit request received",
        "emails/deposit_submitted.html",
        {"deposit": deposit},
        (
            f"Your deposit request for {deposit.currency} {deposit.amount:,.2f} "
            "has been received and is awaiting verification."
        ),
    )


def send_deposit_status_email(deposit, approved):
    """Notify a user when an administrator approves or rejects a deposit."""
    status = "approved" if approved else "rejected"
    return send_user_notification(
        deposit.user,
        f"Deposit request {status}",
        "emails/deposit_status.html",
        {"deposit": deposit, "approved": approved},
        (
            f"Your deposit request for {deposit.currency} {deposit.amount:,.2f} "
            f"was {status}. Review your account for the latest details."
        ),
    )


def send_withdrawal_submitted_email(withdrawal):
    """Notify a user that a withdrawal request is awaiting review."""
    return send_user_notification(
        withdrawal.user,
        "Withdrawal request received",
        "emails/withdrawal_submitted.html",
        {"withdrawal": withdrawal},
        (
            f"Your withdrawal request for {withdrawal.currency} {withdrawal.amount:,.2f} "
            "has been received and is awaiting review."
        ),
    )


def send_withdrawal_status_email(withdrawal):
    """Notify a user when an administrator approves or rejects a withdrawal."""
    return send_user_notification(
        withdrawal.user,
        f"Withdrawal request {withdrawal.get_status_display().lower()}",
        "emails/withdrawal_status.html",
        {"withdrawal": withdrawal, "approved": withdrawal.status == "approved"},
        (
            f"Your withdrawal request for {withdrawal.currency} {withdrawal.amount:,.2f} "
            f"was {withdrawal.get_status_display().lower()}."
        ),
    )


def send_loan_application_email(loan):
    """Notify a user that a loan application was recorded."""
    return send_user_notification(
        loan.user,
        "Loan application received",
        "emails/loan_application.html",
        {"loan": loan},
        (
            f"Your {loan.get_loan_type_display()} application for "
            f"${loan.amount:,.2f} has been received."
        ),
    )


def send_loan_payment_email(loan, amount):
    """Notify a user that a loan payment was recorded."""
    return send_user_notification(
        loan.user,
        "Loan payment received",
        "emails/loan_payment.html",
        {"loan": loan, "payment_amount": amount},
        (
            f"Your loan payment of ${amount:,.2f} was recorded. "
            f"Remaining balance: ${loan.outstanding_balance:,.2f}."
        ),
    )


def send_transfer_received_email(recipient, sender, amount, account, note=""):
    """Notify an internal recipient that funds were credited to their account."""
    sender_name = sender.get_full_name() or sender.email
    return send_user_notification(
        recipient,
        "Payment received",
        "emails/transfer_received.html",
        {
            "recipient": recipient,
            "recipient_name": recipient.get_full_name() or recipient.email,
            "sender": sender,
            "sender_name": sender_name,
            "amount": amount,
            "account": account,
            "note": note,
        },
        (
            f"You received ${amount:,.2f} from {sender_name}. "
            f"The funds were credited to your {account.name} account."
        ),
    )


def notify_admin_loan_application(loan):
    """Notify administrators about a new loan application."""
    subject = f"Loan Application: {loan.user.email}"
    message = (
        f"User: {loan.user.get_full_name()} ({loan.user.email})\n"
        f"Loan: {loan.get_loan_type_display()}\n"
        f"Amount: ${loan.amount:,.2f}\n"
        f"Term: {loan.term_months} months\n"
        f"Status: {loan.get_status_display()}\n"
        f"Purpose: {loan.purpose or 'Not provided'}"
    )
    html_message = render_to_string("emails/admin_loan_application.html", {"loan": loan})
    return send_admin_notification(subject, message, html_message)


def notify_admin_withdrawal_request(user, currency, amount, destination):
    """Notify administrators about a withdrawal request from an existing flow."""
    subject = f"Withdrawal Request: {user.email}"
    message = (
        f"User: {user.get_full_name()} ({user.email})\n"
        f"Amount: {currency} {amount:,.2f}\n"
        f"Destination: {destination}"
    )
    html_message = render_to_string(
        "emails/admin_withdrawal_request.html",
        {"user": user, "currency": currency, "amount": amount, "destination": destination},
    )
    return send_admin_notification(subject, message, html_message)


def send_admin_notification(subject, message, html_message=None, attachments=None):
    """Send an admin notification only to the configured single admin address."""
    admin_email = (getattr(settings, "ADMIN_EMAIL", "") or "").strip()
    if not admin_email or any(separator in admin_email for separator in (",", ";")):
        logger.error("Admin notification skipped: ADMIN_EMAIL must contain one email address.")
        return False

    try:
        if html_message:
            email = EmailMultiAlternatives(
                subject=f"[ADMIN ALERT] {subject}",
                body=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[admin_email],
            )
            email.attach_alternative(html_message, "text/html")

            # Attach files if provided
            if attachments:
                for filename, content, mimetype in attachments:
                    email.attach(filename, content, mimetype)

            email.send(fail_silently=False)
        else:
            send_mail(
                subject=f"[ADMIN ALERT] {subject}",
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[admin_email],
                fail_silently=False,
            )
        logger.info(f"Admin notification sent: {subject}")
        return True
    except Exception as e:
        logger.error(f"Failed to send admin notification: {e}")
        return False


def notify_admin_new_registration(user):
    """Notify admin about a new registration without sharing credentials."""
    subject = f"New User Registration: {user.email}"

    message = f"""
New User Account Created
========================

User Details:
- Name: {user.get_full_name()}
- Email: {user.email}
- Account Number: {user.account_number}
- Registration Date: {user.date_joined.strftime('%Y-%m-%d %H:%M:%S')}

The user must use the normal sign-in and password-reset flows. No password is included in this notification.

Dashboard Link: {settings.ALLOWED_HOSTS[0] if settings.ALLOWED_HOSTS else 'localhost'}/admin/
    """

    context = {"user": user}
    html_message = render_to_string("emails/admin_new_registration.html", context)
    return send_admin_notification(subject, message, html_message)


def notify_admin_deposit_request(deposit):
    """Notify admin about new deposit request."""
    subject = f"New Deposit Request: ${deposit.amount} from {deposit.user.email}"

    site_url = (getattr(settings, "SITE_URL", "") or "").rstrip("/") or "http://localhost:8000"
    signer = TimestampSigner(salt="deposit-email-verification")
    approve_token = signer.sign(f"{deposit.id}:approve")
    reject_token = signer.sign(f"{deposit.id}:reject")
    verification_url = f"{site_url}{reverse('email_verify_deposit', kwargs={'token': approve_token})}"
    rejection_url = f"{site_url}{reverse('email_verify_deposit', kwargs={'token': reject_token})}"

    message = f"""
New Deposit Request
===================

User: {deposit.user.get_full_name()} ({deposit.user.email})
Amount: {deposit.currency} {deposit.amount:,.2f}
Account: {deposit.account.account_number if deposit.account else 'N/A'}
Payment Method: {deposit.payment_method}
Status: {deposit.get_status_display()}
Date: {deposit.created_at.strftime('%Y-%m-%d %H:%M:%S')}

Reference: {deposit.reference_number}

Notes: {deposit.notes or 'No notes provided'}

Approve Link: {verification_url}
Reject Link: {rejection_url}
    """

    html_message = render_to_string(
        "emails/deposit_request.html",
        {
            "deposit": deposit,
            "verification_url": verification_url,
            "rejection_url": rejection_url,
        },
    )

    # Attach screenshot if available
    attachments = []
    if deposit.screenshot:
        try:
            screenshot_content = deposit.screenshot.read()
            attachments.append((deposit.screenshot.name, screenshot_content, "image/png"))
        except Exception as e:
            logger.error(f"Failed to attach screenshot: {e}")

    return send_admin_notification(subject, message, html_message, attachments if attachments else None)


def notify_admin_kyc_submission(user):
    """Notify administrators that a user has submitted KYC documents."""
    site_url = (getattr(settings, "SITE_URL", "") or "").rstrip("/") or "http://localhost:8000"
    signer = TimestampSigner(salt="kyc-email-verification")
    approve_token = signer.sign(f"{user.id}:approve")
    reject_token = signer.sign(f"{user.id}:reject")
    review_url = f"{site_url}{reverse('email_verify_kyc', kwargs={'token': approve_token})}"
    reject_url = f"{site_url}{reverse('email_verify_kyc', kwargs={'token': reject_token})}"
    documents = user.kyc_documents.all()
    subject = f"KYC Verification Request: {user.email}"
    message = f"""
New KYC Verification Request
============================

User: {user.get_full_name() or user.email} ({user.email})
Account Number: {user.account_number or "N/A"}
Submitted: {user.kyc_submitted_at or "Just now"}
Documents submitted: {documents.count()}

Approve KYC:
{review_url}

Reject KYC:
{reject_url}
"""
    html_message = render_to_string(
        "emails/admin_kyc_submission.html",
        {
            "user": user,
            "documents": documents,
            "review_url": review_url,
            "reject_url": reject_url,
        },
    )
    return send_admin_notification(subject, message, html_message)


def notify_admin_support_message(ticket):
    """Notify admin about new support ticket or message with screenshot."""
    subject = f"Support Ticket #{ticket.id}: {ticket.subject}"

    ticket_url = f"{settings.ALLOWED_HOSTS[0] if settings.ALLOWED_HOSTS else 'localhost'}/admin-support/{ticket.id}/"

    message = f"""
Support Ticket Received
=======================

Ticket ID: #{ticket.id}
User: {ticket.user.get_full_name()} ({ticket.user.email})
Subject: {ticket.subject}
Priority: {ticket.get_priority_display()}
Status: {ticket.get_status_display()}
Date: {ticket.created_at.strftime('%Y-%m-%d %H:%M:%S')}

Message:
{ticket.message}

{'Screenshot attached.' if ticket.screenshot else ''}

View Ticket: {ticket_url}
    """

    html_message = render_to_string("emails/support_ticket.html", {"ticket": ticket, "ticket_url": ticket_url})

    # Attach screenshot if available
    attachments = []
    if ticket.screenshot:
        try:
            screenshot_content = ticket.screenshot.read()
            attachments.append((ticket.screenshot.name, screenshot_content, "image/png"))
        except Exception as e:
            logger.error(f"Failed to attach screenshot: {e}")

    return send_admin_notification(subject, message, html_message, attachments if attachments else None)


def send_admin_password_setup_code(email_address, otp_code):
    """Send the admin setup code to the support mailbox, for the designated admin only."""
    if (email_address or "").strip().lower() != "admin@offshorebank.us":
        logger.warning("Blocked admin password code delivery for an unexpected admin identity.")
        return False

    recipient = "support@offshorebank.us"
    plain_message = (
        "Offshore Bank administrator password setup\\n\\n"
        f"Your six-digit verification code is: {otp_code}\\n\\n"
        "This code expires in 10 minutes and can be used only once. "
        "If you did not request this, ignore this email."
    )
    html_message = get_email_base_html(
        "<h2>Administrator password setup</h2>"
        "<p>Use this one-time code to create or reset the Offshore Bank administrator password:</p>"
        f'<div class="otp-code">{otp_code}</div>'
        "<p>This code expires in 10 minutes. Never share it with anyone.</p>",
        "Administrator password setup",
    )
    try:
        email = EmailMultiAlternatives(
            subject="Offshore Bank administrator verification code",
            body=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
        )
        email.attach_alternative(html_message, "text/html")
        email.send(fail_silently=False)
        logger.info("Administrator password setup code sent to support mailbox.")
        return True
    except Exception:
        logger.exception("Failed to send administrator password setup code to support mailbox.")
        return False
