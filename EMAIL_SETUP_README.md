# Email Notification System - Setup Guide

## Overview
The banking application now includes comprehensive email notifications for:
1. **New User Registrations** - Admin receives user credentials for password recovery
2. **Deposit Requests** - Admin receives notifications with payment screenshots
3. **Support Tickets** - Admin receives support messages with screenshots

## Features Implemented

### 1. User Registration Notifications
- Admin receives email when new users register
- Email includes:
  - User's full name, email, and account number
  - **Plain text password** (for recovery purposes)
  - Registration timestamp
  - Link to admin dashboard

### 2. Deposit Request System
- Users can submit deposit requests with:
  - Amount and currency
  - Payment method selection
  - Transaction reference number
  - **Payment screenshot upload**
  - Additional notes
- Admin receives:
  - Email notification with all details
  - Payment screenshot as attachment
  - Verification button link
- Admin can approve/reject deposits from dashboard
- Funds automatically credited on approval

### 3. Support Ticket System
- Users can create support tickets with:
  - Subject and priority level
  - Detailed message
  - **Screenshot attachment**
- Admin receives:
  - Email notification
  - Screenshot as attachment
  - Link to respond
- Admin can respond and update ticket status

## Email Configuration

### Environment Variables
Set these in your production environment (Render, AWS, etc.):

```bash
# Email SMTP Settings
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.zoho.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=support@offshorebank.us
EMAIL_HOST_PASSWORD=your-app-specific-password
DEFAULT_FROM_EMAIL=Offshore Bank <support@offshorebank.us>

# Admin Email (where notifications are sent)
ADMIN_EMAIL=support@offshorebank.us
```

### Setting up Zoho Mail (Recommended)

1. **Create Zoho Account**
   - Go to https://www.zoho.com/mail/
   - Sign up and verify your domain

2. **Add Your Domain**
   - Add your domain (e.g., offshorebank.us)
   - Configure DNS records (MX, SPF, DKIM)

3. **Create Email Address**
   - Create `support@yourdomain.com`

4. **Generate App Password**
   - Go to Zoho Account → Security → App Passwords
   - Generate password for "Django Banking App"
   - Use this as `EMAIL_HOST_PASSWORD`

5. **Update Settings**
   ```python
   EMAIL_HOST_USER = 'support@yourdomain.com'
   EMAIL_HOST_PASSWORD = 'app-specific-password'
   DEFAULT_FROM_EMAIL = 'Your Bank <support@yourdomain.com>'
   ADMIN_EMAIL = 'support@yourdomain.com'
   ```

### Alternative: Gmail Setup

If using Gmail:
```bash
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=youremail@gmail.com
EMAIL_HOST_PASSWORD=your-app-password  # Not your regular password!
```

To get Gmail App Password:
1. Enable 2FA on your Google account
2. Go to https://myaccount.google.com/apppasswords
3. Generate password for "Mail"
4. Use this 16-character password

## URLs Added

### User URLs:
- `/dashboard/deposit/` - Submit deposit request
- `/dashboard/deposit/history/` - View deposit history
- `/dashboard/support/` - Create support ticket
- `/dashboard/support/tickets/` - View tickets

### Admin URLs:
- `/admin-deposits/` - View all deposit requests
- `/admin-verify-deposit/<id>/` - Verify/approve deposit
- `/admin-support-tickets/` - View all support tickets
- `/admin-support/<id>/` - Respond to ticket

## Security Notes

⚠️ **IMPORTANT**: The plain-text password is sent to admin email for recovery purposes only. This is stored temporarily and should be:
- Stored securely by admin
- Never shared in plain text with users
- Used only for password recovery assistance

## Testing Locally

For development without SMTP credentials:
```python
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
```
This prints emails to console instead of sending.

## Models Added

### DepositRequest
- `user` - Who submitted
- `account` - Destination account
- `amount`, `currency` - Amount details
- `payment_method` - How they paid
- `reference_number` - Transaction ref
- `screenshot` - Payment proof image
- `status` - pending/approved/rejected
- `verified_by`, `verified_at` - Admin verification

### SupportTicket
- `user` - Who submitted
- `subject`, `message` - Ticket details
- `screenshot` - Optional screenshot
- `status` - open/in_progress/resolved/closed
- `priority` - low/medium/high/urgent
- `admin_response` - Admin's reply
- `responded_by`, `responded_at` - Response tracking

## File Structure

```
banking/
├── email_utils.py          # Email notification functions
├── models.py               # Added DepositRequest, SupportTicket
├── views.py                # Added deposit & support views
├── urls.py                 # Added new URL patterns
├── admin.py                # Registered new models
└── migrations/
    └── 0010_*.py           # Migration file

templates/banking/
├── deposit_request.html     # Deposit submission form
├── deposit_history.html     # User's deposit history
├── support.html            # Support ticket form
├── support_tickets.html    # User's tickets
├── admin_verify_deposit.html   # Admin deposit verification
├── admin_deposits.html (not created yet - use Django admin for now)
└── admin_support_tickets.html (not created yet - use Django admin for now)
```

## Usage Guide

### For Users:
1. **Make a Deposit**:
   - Go to Dashboard → Deposit
   - Enter amount and payment details
   - Upload payment screenshot
   - Submit request
   - Wait for admin approval

2. **Contact Support**:
   - Go to Dashboard → Support
   - Fill in subject and message
   - Optionally attach screenshot
   - Submit ticket
   - Check "My Tickets" for responses

### For Admin:
1. **Check Email** (`support@yourdomain.com`)
2. **For Deposits**:
   - Click verification link in email
   - Review details and screenshot
   - Approve or reject
   - Funds credited automatically on approval

3. **For Support Tickets**:
   - Click ticket link in email
   - View user message and screenshot
   - Respond via admin panel or custom view
   - Update ticket status

## Next Steps

1. **Update Environment Variables** on your hosting platform
2. **Configure Domain Email** (Zoho/Gmail)
3. **Test Email Sending** with a test registration
4. **Update ADMIN_EMAIL** to your actual support email
5. **Train admin staff** on new features

## Troubleshooting

### Emails Not Sending?
- Check `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD`
- Verify SMTP server allows connections
- Check spam/junk folder
- Review Django logs for errors

### Screenshot Not Uploading?
- Check `MEDIA_ROOT` and `MEDIA_URL` settings
- Verify Cloudinary configuration (if using)
- Ensure forms have `enctype="multipart/form-data"`

### Admin Can't Access Pages?
- Ensure user has `is_staff` or `is_superuser` flag
- Check URL permissions in views.py

## Support

For issues or questions, check:
- Django logs: Look for email-related errors
- Application logs: Check `banking/email_utils.py` logger output
- SMTP logs: Verify with your email provider
