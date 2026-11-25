# Email Setup — Offshore Bank

## Zoho mailbox
Use the one company mailbox: **support@offshorebank.us**.

1. Sign in to Zoho Mail Admin.
2. Confirm support@offshorebank.us is active and can send/receive.
3. Create an app password for SMTP and store it only in Render environment variables.

## Render environment
Set these values on the offshorefintech web service:

```
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.zoho.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=support@offshorebank.us
EMAIL_HOST_PASSWORD=<Zoho app password>
SITE_URL=https://offshorebank.us
```

Do not set a different sender, SMTP login, or internal notification address. The code forces the From identity and all internal notification recipients to support@offshorebank.us.

## DNS
Use the current Zoho DNS values from the Zoho Admin Console. SPF must be a single TXT record; the value supplied for this domain is `v=spf1 include:zohomail.com ~all`. Add Zoho DKIM exactly as generated. Never publish more than one SPF record.

## Test after deploy
1. Submit the public Contact form and confirm support receives it.
2. Reply to the contact email and confirm it replies to the visitor's email.
3. Test a new-user verification email.
4. Test a login OTP.
5. Submit a deposit request and confirm the internal notification reaches support.
6. Submit a support ticket and confirm the notification reaches support.

The SMTP app password is a secret. Never commit it to GitHub or share it in chat.
