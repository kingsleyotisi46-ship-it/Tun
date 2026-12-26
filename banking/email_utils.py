"""Email notification utilities for admin and user notifications."""

from django.core.mail import send_mail, EmailMultiAlternatives
from django.core.signing import TimestampSigner
from django.conf import settings
from django.urls import reverse
from django.template.loader import render_to_string
import logging

logger = logging.getLogger(__name__)

def get_email_base_html(content, title="Offshore Bank"):
    """Wrap notifications in a simple, email-client-compatible branded layout."""
    site_url = getattr(settings, "SITE_URL", "https://offshorebank.us").rstrip("/")
    return f"""
    <!doctype html>
    <html lang="en">
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width,initial-scale=1">
      <title>{title}</title>
    </head>
    <body style="margin:0;padding:0;background:#f4f6f8;font-family:Arial,Helvetica,sans-serif;color:#202124;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6f8;padding:24px 8px;">
        <tr><td align="center">
          <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:#ffffff;border:1px solid #e5e7eb;border-radius:8px;">
            <tr><td style="padding:24px;text-align:center;border-bottom:1px solid #e5e7eb;">
              <div style="font-size:22px;font-weight:bold;color:#123b2b;">Offshore Bank</div>
              <div style="font-size:13px;color:#6b7280;margin-top:6px;">Account security and notifications</div>
            </td></tr>
            <tr><td style="padding:28px 24px;">{content}</td></tr>
            <tr><td style="padding:18px 24px;background:#f9fafb;border-top:1px solid #e5e7eb;text-align:center;font-size:12px;line-height:1.6;color:#6b7280;">
              <strong>Offshore Bank</strong><br>
              <a href="{site_url}" style="color:#166534;">Visit our website</a> ·
              <a href="mailto:support@offshorebank.us" style="color:#166534;">Contact support</a><br>
              If you did not request this email, you can ignore it.
            </td></tr>
          </table>
        </td></tr>
      </table>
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
    """Send one multipart email with one code in each alternative representation."""
    context = {"user": user, "otp_code": otp_code}
    content = render_to_string("emails/login_otp_email.html", context)
    html_message = get_email_base_html(content, "Your login verification code")

    plain_message = (
        "Offshore Bank login verification\n\n"
        f"Hello {user.get_full_name() or user.email},\n\n"
        f"Your one-time login code is: {otp_code}\n\n"
        "It expires in 10 minutes. Enter it on the login page. "
        "Support staff will never ask you to share this code.\n\n"
        "If you did not attempt to sign in, ignore this email and contact "
        "support@offshorebank.us if you are concerned.\n\n"
        "Offshore Bank\n"
        "https://offshorebank.us"
    )

    try:
        email = EmailMultiAlternatives(
            subject="Offshore Bank login verification code",
            body=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[user.email],
            reply_to=[settings.ADMIN_EMAIL],
        )
        email.attach_alternative(html_message, "text/html")
        email.send(fail_silently=False)
        logger.info("Login verification email accepted by SMTP; user_id=%s", user.pk)
        return True
    except Exception:
        logger.exception("Failed to submit login verification email; user_id=%s", user.pk)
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
    """Send all internal company notifications to the single support mailbox."""
    recipient = settings.ADMIN_EMAIL
    try:
        if html_message:
            email = EmailMultiAlternatives(
                subject=f"[OFFSHORE BANK ALERT] {subject}",
                body=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[recipient],
            )
            email.attach_alternative(html_message, "text/html")
            if attachments:
                for filename, content, mimetype in attachments:
                    email.attach(filename, content, mimetype)
            email.send(fail_silently=False)
        else:
            send_mail(
                subject=f"[OFFSHORE BANK ALERT] {subject}",
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient],
                fail_silently=False,
            )
        logger.info("Company notification sent to support mailbox: %s", subject)
        return True
    except Exception:
        logger.exception("Failed to send company notification: %s", subject)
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
    if (email_address or "").strip().lower() != settings.ADMIN_EMAIL.lower():
        logger.warning("Blocked admin password code delivery for an unexpected admin identity.")
        return False

    recipient = settings.ADMIN_EMAIL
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


def send_bulk_transaction_receipt(account, transactions, posted_at, admin_email=""):
    """Email one consolidated receipt after an admin posts a documented transaction batch."""
    from django.utils.html import escape

    user = account.user
    if not user.email or not transactions:
        logger.warning("Bulk transaction receipt skipped: missing customer email or transactions.")
        return False

    site_url = getattr(settings, "SITE_URL", "https://offshorebank.us").rstrip("/")
    rows_html = []
    rows_text = []
    for item in transactions:
        direction = "Credit" if item.amount > 0 else "Debit"
        amount_text = f"{account.currency} {abs(item.amount):,.2f}"
        reference = ""
        marker = "Reference: "
        if marker in item.description:
            reference = item.description.rsplit(marker, 1)[-1].rstrip(".")
        rows_html.append(
            "<tr>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb'>{escape(item.name)}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb'>{direction}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;text-align:right'>{escape(amount_text)}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb'>{escape(reference)}</td>"
            "</tr>"
        )
        receipt_url = f"{site_url}{reverse('transaction_receipt', args=[item.pk])}"
        rows_text.append(
            f"{direction}: {amount_text} | {item.name} | Reference: {reference}\n"
            f"Receipt: {receipt_url}"
        )

    content = (
        f"<h2 style='margin:0 0 12px;color:#123b2b'>Your transaction batch was posted</h2>"
        f"<p>Hello {escape(user.get_full_name() or user.email)},</p>"
        f"<p>{len(transactions)} documented transactions were posted to your "
        f"{escape(account.name)} account ending {escape(account.account_number[-4:])}.</p>"
        f"<p>Posting time: {escape(posted_at.strftime('%Y-%m-%d %H:%M:%S %Z'))}</p>"
        "<table role='presentation' width='100%' cellpadding='0' cellspacing='0' "
        "style='border-collapse:collapse;font-size:12px'>"
        "<thead><tr><th align='left' style='padding:8px'>Description</th>"
        "<th align='left' style='padding:8px'>Type</th><th align='right' style='padding:8px'>Amount</th>"
        "<th align='left' style='padding:8px'>Reference</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table>"
        f"<p style='margin-top:16px'>Available balance after posting: "
        f"<strong>{escape(account.currency)} {account.available:,.2f}</strong></p>"
        "<p>Each transaction receipt is available from your account transaction history after signing in.</p>"
    )
    plain_message = (
        "Offshore Bank transaction batch receipt\n\n"
        f"Hello {user.get_full_name() or user.email},\n"
        f"{len(transactions)} transactions were posted to {account.name} "
        f"account ending {account.account_number[-4:]}.\n"
        f"Posting time: {posted_at.isoformat()}\n\n"
        + "\n\n".join(rows_text)
        + f"\n\nAvailable balance: {account.currency} {account.available:,.2f}\n"
        "Sign in to Offshore Bank to view individual receipts."
    )
    html_message = get_email_base_html(content, "Your transaction batch receipt")
    try:
        email = EmailMultiAlternatives(
            subject=f"Offshore Bank transaction receipt ({len(transactions)} transactions)",
            body=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[user.email],
            reply_to=[admin_email] if admin_email else [settings.ADMIN_EMAIL],
        )
        email.attach_alternative(html_message, "text/html")
        email.send(fail_silently=False)
        logger.info("Bulk transaction receipt email sent to %s for %s entries", user.email, len(transactions))
        return True
    except Exception:
        logger.exception("Bulk transaction receipt email failed for %s", user.email)
        return False
