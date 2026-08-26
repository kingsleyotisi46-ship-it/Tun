"""Email notification utilities for admin and user notifications."""

from django.core.mail import send_mail, EmailMultiAlternatives
from django.conf import settings
from django.template.loader import render_to_string
import logging
import os

logger = logging.getLogger(__name__)

# Admin email - update this to your actual domain email
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "support@offshorefintech.com")


def get_email_base_html(content, title="Offshore FinTech"):
    """Get base HTML template for emails with branding."""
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
                    <a href="https://offshorefintech.com">Visit Website</a> |
                    <a href="https://offshorefintech.com/dashboard/support/">Contact Support</a>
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

Thank you for registering with Offshore FinTech. Please verify your email address by clicking the link below:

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


def send_admin_notification(subject, message, html_message=None, attachments=None):
    """Send email notification to admin."""
    try:
        if html_message:
            email = EmailMultiAlternatives(
                subject=f"[ADMIN ALERT] {subject}",
                body=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[ADMIN_EMAIL],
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
                recipient_list=[ADMIN_EMAIL],
                fail_silently=False,
            )
        logger.info(f"Admin notification sent: {subject}")
        return True
    except Exception as e:
        logger.error(f"Failed to send admin notification: {e}")
        return False


def notify_admin_new_registration(user, plain_password):
    """Notify admin about new user registration with credentials."""
    subject = f"New User Registration: {user.email}"

    message = f"""
New User Account Created
========================

User Details:
- Name: {user.get_full_name()}
- Email: {user.email}
- Account Number: {user.account_number}
- Registration Date: {user.date_joined.strftime('%Y-%m-%d %H:%M:%S')}

Login Credentials (for recovery):
- Email: {user.email}
- Password: {plain_password}

⚠️ IMPORTANT: Store these credentials securely. The user may request password recovery.

Dashboard Link: {settings.ALLOWED_HOSTS[0] if settings.ALLOWED_HOSTS else 'localhost'}/admin/
    """

    context = {"user": user, "plain_password": plain_password}
    html_message = render_to_string("emails/admin_new_registration.html", context)
    return send_admin_notification(subject, message, html_message)


def notify_admin_deposit_request(deposit):
    """Notify admin about new deposit request."""
    subject = f"New Deposit Request: ${deposit.amount} from {deposit.user.email}"

    verification_url = (
        f"{settings.ALLOWED_HOSTS[0] if settings.ALLOWED_HOSTS else 'localhost'}/admin-verify-deposit/{deposit.id}/"
    )

    message = f"""
New Deposit Request
===================

User: {deposit.user.get_full_name()} ({deposit.user.email})
Amount: {deposit.currency} {deposit.amount:, .2f}
Account: {deposit.account.account_number if deposit.account else 'N/A'}
Payment Method: {deposit.payment_method}
Status: {deposit.get_status_display()}
Date: {deposit.created_at.strftime('%Y-%m-%d %H:%M:%S')}

Reference: {deposit.reference_number}

Notes: {deposit.notes or 'No notes provided'}

Verification Link: {verification_url}
    """

    html_message = render_to_string(
        "emails/deposit_request.html", {"deposit": deposit, "verification_url": verification_url}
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
