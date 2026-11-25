# Email Setup — Offshore Bank (Titan Mail only)

## Official mailbox
Use **support@offshorebank.us** for sending and receiving company email.

## Titan SMTP settings
Set these on the Render service:

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.titan.email
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
EMAIL_HOST_USER=support@offshorebank.us
EMAIL_HOST_PASSWORD=<Titan Mail mailbox/app password>
DEFAULT_FROM_EMAIL=Offshore Bank <support@offshorebank.us>
ADMIN_EMAIL=support@offshorebank.us
SITE_URL=https://offshorebank.us
```

Generate or use the Titan mailbox password in Titan Mail. Add it only to Render's secret environment variable field. Do not send it in chat or commit it to GitHub.

## DNS authentication
- MX: `mx1.titan.email` priority 10 and `mx2.titan.email` priority 20.
- SPF: one TXT record at the root: `v=spf1 include:spf.titan.email ~all`.
- DKIM: generate the record in Titan's domain/email authentication panel and publish the exact selector and TXT value Titan provides. Do not guess the selector or key.
- DMARC: currently monitoring policy (`p=none`). Keep monitoring until Titan DKIM and message authentication are confirmed, then consider tightening policy.

## Test after setup
1. Send a test from the support mailbox in Titan's webmail.
2. Test a registration verification email.
3. Test a login OTP.
4. Test deposit, withdrawal, KYC, loan and support notifications.
5. Inspect the receiving mailbox's message headers and confirm SPF, DKIM and DMARC pass.

Only Titan Mail is supported for this domain's app mail.