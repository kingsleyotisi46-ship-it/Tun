# Email Configuration Guide

## Quick Setup for Production (Render.com)

### Step 1: Configure Email Provider

#### Option A: Zoho Mail (Recommended for business)

1. Go to https://www.zoho.com/mail/
2. Create account or sign in
3. Add your domain (offshorebank.us)
4. Create email: `support@offshorebank.us`
5. Get App Password:
   - Settings → Security → App Passwords
   - Create new app password
   - Copy the password

#### Option B: Gmail (Quick setup)

1. Enable 2-Factor Authentication on Gmail
2. Go to: https://myaccount.google.com/apppasswords
3. Select App: Mail, Device: Other
4. Generate password
5. Copy the 16-character password

### Step 2: Set Environment Variables on Render

Go to your Render dashboard → Your service → Environment

Add these variables:

```bash
# Email SMTP Configuration
EMAIL_HOST=smtp.zoho.com
# OR for Gmail: EMAIL_HOST=smtp.gmail.com

EMAIL_PORT=587
EMAIL_USE_TLS=True

EMAIL_HOST_USER=support@offshorebank.us
# OR your Gmail: youremail@gmail.com

EMAIL_HOST_PASSWORD=your-app-password-here
# Paste the app password you generated. Never commit it to source control.

DEFAULT_FROM_EMAIL=Offshore Bank <support@offshorebank.us>
# OR: Your Bank <youremail@gmail.com>

# Where admin notifications are sent
ADMIN_EMAIL=support@offshorebank.us
# This should be the same email where you want to receive all notifications
```

### Step 3: Deploy

After adding environment variables:
1. Render will automatically redeploy
2. Or manually trigger a deploy

### Step 4: Test

#### Test Email Sending:
1. Register a new user account
2. Check your `ADMIN_EMAIL` inbox
3. You should receive email with:
   - User's credentials
   - Registration details

#### Test Deposit System:
1. Login as user
2. Go to `/dashboard/deposit/`
3. Submit deposit with screenshot
4. Check admin email for notification

#### Test Support System:
1. Go to `/dashboard/support/`
2. Create ticket with screenshot
3. Check admin email for notification

## Environment Variables Reference

| Variable | Description | Example |
|----------|-------------|---------|
| `EMAIL_HOST` | SMTP server | `smtp.zoho.com` or `smtp.gmail.com` |
| `EMAIL_PORT` | SMTP port | `587` (TLS) or `465` (SSL) |
| `EMAIL_USE_TLS` | Use TLS | `True` |
| `EMAIL_HOST_USER` | Your email | `support@offshorebank.us` |
| `EMAIL_HOST_PASSWORD` | App password | Generated app-specific password |
| `DEFAULT_FROM_EMAIL` | From address | `Bank Name <email>` |
| `ADMIN_EMAIL` | Admin recipient | `support@offshorebank.us` |

## Troubleshooting

### Emails not sending?

**Check 1: Console Backend**
If `EMAIL_BACKEND` is set to console in production, emails will print to logs instead of sending.
Remove this line or set to SMTP:
```python
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
```

**Check 2: Credentials**
- Verify `EMAIL_HOST_USER` is correct
- Verify `EMAIL_HOST_PASSWORD` is app password (not regular password)
- Gmail users MUST use app password (16 characters)

**Check 3: SMTP Settings**
- Zoho: `smtp.zoho.com`, port `587`
- Gmail: `smtp.gmail.com`, port `587`
- Both use TLS (`EMAIL_USE_TLS=True`)

**Check 4: Firewall/Security**
- Some email providers block connections from unknown servers
- Whitelist Render IP addresses if needed
- Check email provider's security settings

### Emails going to spam?

**Solution 1: SPF Records**
Add SPF record to your domain DNS:
```
v=spf1 include:zoho.com ~all
```

**Solution 2: DKIM**
Configure DKIM in your email provider settings

**Solution 3: From Address**
Ensure `DEFAULT_FROM_EMAIL` matches `EMAIL_HOST_USER` domain

### Screenshots not uploading?

**Check Cloudinary Configuration:**
```bash
CLOUDINARY_CLOUD_NAME=your-cloud-name
CLOUDINARY_API_KEY=your-api-key
CLOUDINARY_API_SECRET=your-api-secret
USE_CLOUDINARY=True
```

If not using Cloudinary, ensure `MEDIA_ROOT` and `MEDIA_URL` are configured.

## Testing Locally

For local development without real email:

```python
# In settings.py or .env
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
```

This prints emails to console instead of sending them.

## Email Notification Contents

### 1. Registration Email (to admin)
```
Subject: [ADMIN ALERT] New User Registration: user@example.com

Content:
- User full name
- Email address
- Account number
- Registration date/time
- PLAIN PASSWORD (for recovery)
- Link to admin panel
```

### 2. Deposit Notification (to admin)
```
Subject: [ADMIN ALERT] New Deposit Request: $500.00 from user@example.com

Content:
- User details
- Deposit amount and currency
- Payment method
- Reference number
- User notes
- Payment screenshot (attached)
- Verification button link
```

### 3. Support Ticket (to admin)
```
Subject: [ADMIN ALERT] Support Ticket #123: Subject Line

Content:
- Ticket ID
- User details
- Subject and message
- Priority level
- Screenshot (attached if provided)
- Link to respond
```

## Security Notes

⚠️ **Password Security**
- Plain passwords are sent ONCE via email to admin
- Store securely in password manager
- Never share via unencrypted channels
- Use only for user recovery assistance

⚠️ **Email Security**
- Use app-specific passwords, never regular passwords
- Enable 2FA on email accounts
- Rotate passwords regularly
- Monitor unauthorized access

## Support

If issues persist:
1. Check Django logs in Render dashboard
2. Check email provider logs
3. Verify all environment variables are set
4. Test SMTP connection manually

## Success Checklist

- [ ] Email provider configured (Zoho/Gmail)
- [ ] App password generated
- [ ] Environment variables set on Render
- [ ] Service redeployed
- [ ] Test registration sent email to admin
- [ ] Test deposit sent email with screenshot
- [ ] Test support ticket sent email
- [ ] Admin can approve deposits
- [ ] Admin can respond to tickets

Once all checked, your email notification system is fully operational! ✅
