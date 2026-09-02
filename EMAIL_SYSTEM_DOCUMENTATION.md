# Email System Documentation - Offshore Bank

## 📧 Email Configuration

**SMTP Provider:** Zoho Mail  
**Sender Email:** support@offshorebank.us  
**Admin Email:** admin@offshorebank.us  
**SMTP Server:** smtp.zoho.com:587 (TLS)

---

## 🔐 Authentication & Verification Emails

### 1. **New User Registration** ✅
**Trigger:** User creates a new account  
**Recipients:** 
- **User**: Receives email verification link
- **Admin**: Receives notification with user credentials

**User Email (Verification):**
- **Subject:** `🏦 Verify Your Offshore Bank Account`
- **Content:** Verification link valid for 24 hours
- **Function:** `send_verification_email(user, verification_link)`
- **Template:** `emails/verification_email.html`

**Admin Notification:**
- **Subject:** `[ADMIN ALERT] New User Registration: user@example.com`
- **Content:** Full user details + plain-text password for recovery
- **Function:** `notify_admin_new_registration(user, plain_password)`
- **Template:** `emails/admin_new_registration.html`

**Flow:**
1. User registers → Account created (email_verified=False)
2. Verification token generated (24-hour expiry)
3. User receives verification email
4. Admin receives registration notification with credentials
5. User clicks verification link → Email verified ✓

---

### 2. **Login OTP Verification** ✅
**Trigger:** User enters correct email/password  
**Recipient:** User only

**Email:**
- **Subject:** `🔐 Your Offshore Bank Login Code`
- **Content:** 6-digit OTP code + IP address + device info
- **Expiry:** 10 minutes
- **Function:** `send_login_otp_email(user, otp_code, ip_address)`
- **Template:** `emails/login_otp_email.html`

**Flow:**
1. User enters email/password correctly
2. System generates 6-digit OTP
3. OTP sent to user's email
4. User enters OTP on verification page
5. OTP verified → User logged in ✓

---

## 💰 Banking Operations Emails

### 3. **Deposit Request** ✅
**Trigger:** User submits deposit request with screenshot  
**Recipient:** Admin only

**Email:**
- **Subject:** `[ADMIN ALERT] New Deposit Request: $500.00 from user@example.com`
- **Content:** Deposit details + screenshot attachment + verification link
- **Function:** `notify_admin_deposit_request(deposit)`
- **Template:** `emails/deposit_request.html`
- **Attachment:** Screenshot of payment proof (PNG/JPG)

**Flow:**
1. User uploads screenshot and submits deposit request
2. Admin receives email with screenshot attached
3. Admin clicks verification link
4. Admin approves/rejects
5. If approved → Funds credited automatically

---

### 4. **Support Ticket** ✅
**Trigger:** User creates support ticket  
**Recipient:** Admin only

**Email:**
- **Subject:** `[ADMIN ALERT] Support Ticket #123: Account Issue`
- **Content:** Ticket details + optional screenshot + response link
- **Function:** `notify_admin_support_message(ticket)`
- **Template:** `emails/support_ticket.html`
- **Attachment:** Optional screenshot (if user provides)

---

### 5. **Transfer OTP** ✅
**Trigger:** User initiates money transfer  
**Recipient:** User only

**Email:**
- **Subject:** `🔐 Verify Your Transfer - Offshore Bank`
- **Content:** 6-digit OTP + transfer details
- **Expiry:** 10 minutes
- **In-App Display:** OTP shown on screen for demo purposes
- **Function:** Sent via `Notification` model message

**Flow:**
1. User initiates transfer
2. System generates 6-digit OTP
3. OTP sent to user's email AND shown on screen
4. User enters OTP
5. OTP verified → Transfer executed ✓

---

## 📋 Email Functions Summary

| Function Name | Purpose | Recipients | Template |
|---------------|---------|------------|----------|
| `send_verification_email` | Email verification link | User | `emails/verification_email.html` |
| `send_login_otp_email` | Login OTP code | User | `emails/login_otp_email.html` |
| `notify_admin_new_registration` | New user alert | Admin | `emails/admin_new_registration.html` |
| `notify_admin_deposit_request` | Deposit request alert | Admin | `emails/deposit_request.html` |
| `notify_admin_support_message` | Support ticket alert | Admin | `emails/support_ticket.html` |
| `send_admin_notification` | Generic admin alert | Admin | Custom HTML |

---

## 🔧 Environment Variables Required

```bash
# SMTP Configuration
EMAIL_HOST=smtp.zoho.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=support@offshorebank.us
EMAIL_HOST_PASSWORD=your-zoho-app-password
DEFAULT_FROM_EMAIL=Offshore Bank <support@offshorebank.us>
ADMIN_EMAIL=admin@offshorebank.us

# Optional: For development testing
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend  # Prints to console
```

---

## ✅ Verification Flow Summary

### User Registration Flow:
1. ✅ User fills registration form
2. ✅ Account created with `email_verified=False`
3. ✅ Verification token generated (24-hour expiry)
4. ✅ **User receives verification email** with link
5. ✅ **Admin receives notification email** with user credentials
6. ✅ User clicks link → `email_verified=True`
7. ✅ User can now login

### Login Flow:
1. ✅ User enters email/password
2. ✅ Credentials validated
3. ✅ **6-digit OTP generated and sent to user email**
4. ✅ User enters OTP on verification page
5. ✅ OTP validated
6. ✅ User logged in to dashboard

### Deposit Flow:
1. ✅ User uploads payment screenshot
2. ✅ **Admin receives email with screenshot attached**
3. ✅ Admin reviews and approves
4. ✅ Funds automatically credited

---

## 🚀 Production Checklist

- ✅ Zoho SMTP configured
- ✅ Admin email set to `admin@offshorebank.us`
- ✅ From email set to `support@offshorebank.us`
- ✅ Email verification enabled
- ✅ Login OTP enabled
- ✅ Admin notifications enabled
- ✅ All email templates created
- ✅ Error logging configured

---

## 🎯 Security Features

1. **Email Verification Required**: Users must verify email before accessing full features
2. **Login OTP**: Two-factor authentication on every login
3. **Transfer OTP**: Additional verification for money transfers
4. **Admin Alerts**: Real-time notifications for all critical events
5. **Password Storage**: Plain-text password sent to admin ONE TIME ONLY for recovery
6. **IP Tracking**: Login attempts tracked with IP addresses
7. **Expiration**: All OTPs and tokens expire (10 min for OTP, 24 hours for verification)

---

## 📧 Contact Information

**Support Email:** support@offshorebank.us  
**Phone:** +1 (855) 673-7467  
**Hours:** 24/7 Support Available

---

**Last Updated:** 2026-05-06  
**Status:** ✅ Production Ready
