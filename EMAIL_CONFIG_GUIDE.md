# Email Setup — Offshore Bank (Fastmail)

## Official mailbox
Use **support@offshorebank.us** for sending and receiving company email.

## Fastmail SMTP settings
Set these on the Render service:

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.fastmail.com
EMAIL_PORT=465
EMAIL_USE_TLS=False
EMAIL_USE_SSL=True
EMAIL_HOST_USER=<primary Fastmail login username; may differ from support@ alias>
EMAIL_HOST_PASSWORD=<Fastmail mailbox/app password>
DEFAULT_FROM_EMAIL=Offshore Bank <support@offshorebank.us>
ADMIN_EMAIL=support@offshorebank.us
SITE_URL=https://offshorebank.us
```

Generate or use the Fastmail app password for the SMTP login account in Fastmail. Add it only to Render's secret environment variable field. Do not send it in chat or commit it to GitHub.

## DNS authentication
- MX: `Fastmail's published MX host` priority 10 and `Fastmail's published MX host` priority 20.
- SPF: one TXT record at the root: `v=spf1 Fastmail's published SPF include ~all`.
- DKIM: generate the record in Fastmail's domain/email authentication panel and publish the exact selector and TXT value Titan provides. Do not guess the selector or key.
- DMARC: currently monitoring policy (`p=none`). Keep monitoring until Titan DKIM and message authentication are confirmed, then consider tightening policy.

## Test after setup
1. Send a test from the support mailbox in Fastmail's webmail.
2. Test a registration verification email.
3. Test a login OTP.
4. Test deposit, withdrawal, KYC, loan and support notifications.
5. Inspect the receiving mailbox's message headers and confirm SPF, DKIM and DMARC pass.

Fastmail SMTP is configured in the application. Use the primary Fastmail login username for authentication; keep support@offshorebank.us as the visible sender if it is a verified sending alias.