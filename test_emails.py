"""
Email Test Script for Offshore FinTech
Tests both plain text and HTML email delivery via Titan Mail
"""

import os
import django

# Setup Django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "offshorebank.settings")
django.setup()

from django.core.mail import EmailMultiAlternatives  # noqa: E402
from django.conf import settings  # noqa: E402
from banking.email_utils import (  # noqa: E402
    send_verification_email,
    send_login_otp_email,
    get_email_base_html,
)
from banking.models import CustomUser  # noqa: E402


def plain_email_ok():
    """Send plain text email; return True/False."""
    print("\n📧 Testing Plain Text Email...")
    print(f"From: {settings.DEFAULT_FROM_EMAIL}")
    print(f"To: {settings.ADMIN_EMAIL}")
    print(f"SMTP: {settings.EMAIL_HOST}:{settings.EMAIL_PORT}")

    try:
        from django.core.mail import send_mail

        send_mail(
            subject="🧪 Test Email - Plain Text",
            message="This is a test email from Offshore FinTech.\n\nIf you receive this, email configuration is working!",
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[settings.ADMIN_EMAIL],
            fail_silently=False,
        )
        print("✅ Plain text email sent successfully!")
        return True
    except Exception as e:
        print(f"❌ Failed to send plain text email: {e}")
        return False


def test_plain_email():
    """Pytest wrapper for plain text email check."""
    assert plain_email_ok()


def html_email_ok():
    """Send HTML email; return True/False."""
    print("\n📧 Testing HTML Email...")

    content = """
        <h2>HTML Email Test 🎨</h2>
        <p>This is a <strong>beautifully formatted</strong> HTML email from Offshore FinTech.</p>

        <div style="background: #f0fdf4; border-left: 4px solid #10b981; padding: 15px; margin: 20px 0; border-radius: 4px;">  # noqa: E501
            <p style="margin: 0;"><strong>✅ If you can see this formatted box:</strong></p>
            <p style="margin: 5px 0 0 0;">Your email client supports HTML and the styling is working correctly!</p>  # noqa: E501
        </div>

        <div style="text-align: center; margin: 30px 0;">
            <a href="https://offshorefintech.com" style="display: inline-block; padding: 15px 35px; background: linear-gradient(135deg, #10b981 0%, #059669 100%); color: white; text-decoration: none; border-radius: 8px; font-weight: 600;">  # noqa: E501
                Visit Website
            </a>
        </div>

        <p>Best regards,<br><strong>Offshore FinTech Team</strong></p>
    """

    html_message = get_email_base_html(content)
    plain_message = "This is a test HTML email from Offshore FinTech. If you receive this, HTML email is working!"

    try:
        email = EmailMultiAlternatives(
            subject="🎨 Test Email - HTML Format",
            body=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[settings.ADMIN_EMAIL],
        )
        email.attach_alternative(html_message, "text/html")
        email.send(fail_silently=False)
        print("✅ HTML email sent successfully!")
        return True
    except Exception as e:
        print(f"❌ Failed to send HTML email: {e}")
        return False


def test_html_email():
    """Pytest wrapper for HTML email check."""
    assert html_email_ok()


def verification_email_ok():
    """Send verification email template; return True/False."""
    print("\n📧 Testing Verification Email Template...")

    try:
        user = CustomUser.objects.filter(is_superuser=True).first()
        if not user:
            print("⚠️ No admin user found. Using placeholder data.")

            class TestUser:
                email = settings.ADMIN_EMAIL

                def get_full_name(self):
                    return "Test User"

            user = TestUser()

        verification_link = "https://offshorefintech.com/verify-email/test-token-12345/"

        success = send_verification_email(user, verification_link)
        if success:
            print("✅ Verification email template sent successfully!")
        else:
            print("❌ Failed to send verification email template")
        return success
    except Exception as e:
        print(f"❌ Error testing verification email: {e}")
        return False


def test_verification_email_template():
    """Pytest wrapper for verification email template."""
    assert verification_email_ok()


def otp_email_ok():
    """Send OTP email template; return True/False."""
    print("\n📧 Testing OTP Email Template...")

    try:
        user = CustomUser.objects.filter(is_superuser=True).first()
        if not user:
            print("⚠️ No admin user found. Using placeholder data.")

            class TestUser:
                email = settings.ADMIN_EMAIL

                def get_full_name(self):
                    return "Test User"

            user = TestUser()

        otp_code = "123456"
        ip_address = "192.168.1.1"

        success = send_login_otp_email(user, otp_code, ip_address)
        if success:
            print("✅ OTP email template sent successfully!")
        else:
            print("❌ Failed to send OTP email template")
        return success
    except Exception as e:
        print(f"❌ Error testing OTP email: {e}")
        return False


def test_otp_email_template():
    """Pytest wrapper for OTP email template."""
    assert otp_email_ok()


def check_email_configuration():
    """Check email configuration."""
    print("\n🔧 Checking Email Configuration...")
    print(f"EMAIL_BACKEND: {settings.EMAIL_BACKEND}")
    print(f"EMAIL_HOST: {settings.EMAIL_HOST}")
    print(f"EMAIL_PORT: {settings.EMAIL_PORT}")
    print(f"EMAIL_USE_TLS: {settings.EMAIL_USE_TLS}")
    print(f"EMAIL_HOST_USER: {settings.EMAIL_HOST_USER}")
    print(f"DEFAULT_FROM_EMAIL: {settings.DEFAULT_FROM_EMAIL}")
    print(f"ADMIN_EMAIL: {settings.ADMIN_EMAIL if hasattr(settings, 'ADMIN_EMAIL') else 'Not set'}")

    if not settings.EMAIL_HOST_USER:
        print("\n⚠️ WARNING: EMAIL_HOST_USER is not set!")
        print("Email will use console backend (emails printed to console)")
        return False

    if settings.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":
        print("\n⚠️ WARNING: Using console email backend!")
        print("Emails will be printed to console instead of sent")
        return False

    print("\n✅ Email configuration looks good!")
    return True


if __name__ == "__main__":
    print("=" * 60)
    print("🏦 Offshore FinTech - EMAIL SYSTEM TEST")
    print("=" * 60)

    # Check configuration
    config_ok = check_email_configuration()

    if not config_ok:
        print("\n⚠️ Email configuration issues detected.")
        print("Set EMAIL_HOST_USER and EMAIL_HOST_PASSWORD to test real email sending.")
        print("\nFor now, emails will be printed to console.")

    print("\n" + "=" * 60)
    print("STARTING EMAIL TESTS...")
    print("=" * 60)

    # Run tests
    results = {
        "Plain Text": test_plain_email(),
        "HTML Format": test_html_email(),
        "Verification Template": test_verification_email_template(),
        "OTP Template": test_otp_email_template(),
    }

    # Summary
    print("\n" + "=" * 60)
    print("TEST RESULTS SUMMARY")
    print("=" * 60)

    for test_name, result in results.items():
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{test_name}: {status}")

    all_passed = all(results.values())

    print("\n" + "=" * 60)
    if all_passed:
        print("🎉 ALL TESTS PASSED!")
        print("Email system is configured and working correctly.")
        print(f"\nCheck inbox: {settings.ADMIN_EMAIL or settings.EMAIL_HOST_USER}")
    else:
        print("⚠️ SOME TESTS FAILED")
        print("Check the error messages above for details.")
    print("=" * 60)
